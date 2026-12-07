#!/usr/bin/env python3
"""Üretici sitelerinden sıfır araç fiyatlarını çeker ve data/prices.json dosyasını günceller.

Kullanım:
  python scraper/scrape.py                      # tüm markalar
  python scraper/scrape.py --brand Renault      # tek marka (birden fazla kez verilebilir)
  python scraper/scrape.py --brand Renault --debug   # HTML'i .debug/ klasörüne de kaydeder
  python scraper/scrape.py --fixture sayfa.html --brand Renault   # yerel HTML'i ayrıştırıp ekrana yazar
  python scraper/scrape.py --dry-run            # dosyayı yazmadan sonucu gösterir
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
from brands import BRANDS, PARSERS  # noqa: E402
from segments import segment_for  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "prices.json"
DISCOVERED_FILE = ROOT / "data" / "discovered_urls.json"
UNMAPPED_FILE = ROOT / "data" / "unmapped.json"
DEBUG_DIR = ROOT / ".debug"

USER_AGENT = "Mozilla/5.0 (compatible; SifirFiyatBot/1.0)"
MIN_PRICE, MAX_PRICE = 250_000, 40_000_000
DROP_RATIO = 0.4  # yeni sonuç eskisinin %40'ından azsa şüpheli say, eskisini koru
NOISE = ("taksit", "aylık", "/ay", "kredi tutarı", "peşinat", "faiz", "vade")

PRICE_RE = re.compile(
    r"(?:₺\s*(?P<a>\d{1,3}(?:\.\d{3}){1,3}))"
    r"|(?:(?<![\d.,])(?P<b>\d{1,3}(?:\.\d{3}){1,3})(?:,\d{1,2})?\s*(?:TL\b|TRY\b|₺))",
    re.I,
)


# ----------------------------------------------------------------------------- yardımcılar
def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_prices(text: str) -> list[int]:
    out = []
    for m in PRICE_RE.finditer(text or ""):
        raw = m.group("a") or m.group("b")
        val = int(raw.replace(".", ""))
        if MIN_PRICE <= val <= MAX_PRICE:
            out.append(val)
    return out


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip(" -–|:• ")


def infer_fuel(text: str) -> str | None:
    t = text.lower()
    if re.search(r"plug[- ]?in|phev", t):
        return "Plug-in Hibrit"
    if re.search(r"hibrit|hybrid|\bhev\b|mhev|e-tech full", t):
        return "Hibrit"
    if re.search(r"elektrik|electric|\bev\b|\bkwh\b|e-tech electric|\bbev\b", t):
        return "Elektrik"
    if re.search(r"dizel|diesel|\bdci\b|\btdi\b|bluehdi|crdi|\bcdti\b|\bmultijet\b", t):
        return "Dizel"
    if re.search(r"benzin|\btsi\b|\btce\b|t-gdi|\bmpi\b|puretech|\btgdi\b|ecoboost|\btfsi\b|\bpetrol\b|\blpg\b|\bsce\b|turbo", t):
        return "Benzin"
    return None


def infer_gearbox(text: str) -> str | None:
    t = text.lower()
    if re.search(r"otomatik|\bdct\b|\bedc\b|\bedct\b|\bcvt\b|\bdsg\b|tiptronic|\bat\b|\bs tronic\b", t):
        return "Otomatik"
    if re.search(r"manuel|düz vites|\bmt\b", t):
        return "Manuel"
    return None


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "tr-TR,tr;q=0.9"})
    return s


_robots: dict[str, robotparser.RobotFileParser | None] = {}


def allowed(session: requests.Session, url: str) -> bool:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = robotparser.RobotFileParser()
        try:
            r = session.get(base + "/robots.txt", timeout=15)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            _robots[base] = rp
        except Exception:
            _robots[base] = None
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(USER_AGENT, url)


def fetch_http(session: requests.Session, url: str) -> str | None:
    for attempt in range(3):
        try:
            r = session.get(url, timeout=25)
            if r.status_code == 200:
                r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
                return r.text
            if r.status_code in (403, 404, 410):
                return None
        except requests.ConnectionError:
            return None  # alan adı yok / bağlantı kurulamadı: tekrar denemenin anlamı yok
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    return None


def fetch_rendered(url: str) -> str | None:
    """JavaScript ile oluşan sayfalar için (Playwright kuruluysa)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(user_agent=USER_AGENT, locale="tr-TR")
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(4000)  # fiyatların JavaScript ile gelmesi için kısa bekleme
            html = page.content()
            browser.close()
            return html
    except Exception as e:  # noqa: BLE001
        print(f"    tarayıcı hatası: {e}", file=sys.stderr)
        return None


# ----------------------------------------------------------------------------- ayrıştırma
def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def extract_jsonld(soup: BeautifulSoup, url: str) -> list[dict]:
    items = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for node in _walk(data):
            offers = node.get("offers")
            name = node.get("name")
            if not offers or not name:
                continue
            for off in offers if isinstance(offers, list) else [offers]:
                if not isinstance(off, dict):
                    continue
                try:
                    price = int(float(str(off.get("price") or off.get("lowPrice")).replace(".", "").replace(",", ".")))
                except (TypeError, ValueError):
                    continue
                if MIN_PRICE <= price <= MAX_PRICE:
                    items.append({"model": clean(name), "version": "", "price": price, "url": node.get("url") or url})
    return items


def _prev_heading(el) -> str:
    h = el.find_previous(["h1", "h2", "h3", "h4"])
    return clean(h.get_text(" ")) if h else ""


def extract_tables(soup: BeautifulSoup, url: str) -> list[dict]:
    items = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        head = [clean(c.get_text(" ")).lower() for c in rows[0].find_all(["th", "td"])]
        i_model = next((i for i, h in enumerate(head) if re.search(r"model|araç", h)), None)
        i_ver = next((i for i, h in enumerate(head) if re.search(r"versiyon|donanım|motor|paket", h)), None)
        i_price = next((i for i, h in enumerate(head) if "fiyat" in h), None)
        group = _prev_heading(table)
        for tr in rows[1:]:
            cells = [clean(c.get_text(" ")) for c in tr.find_all(["td", "th"])]
            if not cells or any(n in " ".join(cells).lower() for n in NOISE):
                continue
            prices = parse_prices(cells[i_price]) if i_price is not None and i_price < len(cells) else parse_prices(" ".join(cells))
            if not prices:
                continue
            if i_model is not None and i_model < len(cells):
                model = cells[i_model]
                version = cells[i_ver] if i_ver is not None and i_ver < len(cells) else ""
            else:
                non_price = [c for c in cells if not parse_prices(c)]
                model = group or (non_price[0] if non_price else "")
                version = " ".join(non_price[1:] if not group else non_price)
            items.append({"model": model, "version": version, "price": min(prices), "url": url})
    return items


def extract_cards(soup: BeautifulSoup, url: str) -> list[dict]:
    """Sayfadaki her fiyatı bulur, tam 1 fiyat içeren en büyük kapsayıcıyı 'kart' sayar."""
    items, seen = [], set()
    for node in soup.find_all(string=PRICE_RE):
        if node.find_parent(["script", "style"]):
            continue
        el = node.parent
        for _ in range(6):
            par = el.parent
            if par is None or len(parse_prices(par.get_text(" "))) != 1:
                break
            el = par
        if id(el) in seen:
            continue
        seen.add(id(el))
        text = el.get_text(" ")
        if any(n in text.lower() for n in NOISE):
            continue
        prices = parse_prices(text)
        if len(prices) != 1:
            continue
        heading = el.find(["h1", "h2", "h3", "h4", "h5"]) or el.find(class_=re.compile(r"title|name|model", re.I))
        lines = [clean(s) for s in el.stripped_strings if clean(s) and not parse_prices(s)]
        lines = [ln for ln in lines if len(ln) < 90]
        if heading and clean(heading.get_text(" ")):
            model = clean(heading.get_text(" "))
            version = " ".join(ln for ln in lines if ln != model)[:120]
        elif lines:
            model, version = lines[0], " ".join(lines[1:3])
        else:
            model, version = _prev_heading(el), ""
        link = el.find("a", href=True) or el.find_parent("a", href=True)
        items.append({"model": model, "version": version, "price": prices[0],
                      "url": urljoin(url, link["href"]) if link else url})
    return items


def extract_generic(html: str, url: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    for fn in (extract_jsonld, extract_tables, extract_cards):
        found = fn(soup, url)
        if found:
            return found
    return []


def normalize(raw: list[dict], brand: str, page_url: str) -> list[dict]:
    out, seen = [], set()
    prefix = re.compile(rf"^{re.escape(brand)}\s+", re.I)
    for r in raw:
        model = clean(prefix.sub("", clean(r.get("model", ""))))
        version = clean(prefix.sub("", clean(r.get("version", ""))))
        price = int(r["price"])
        if not model or len(model) > 60 or any(n in model.lower() for n in NOISE):
            continue
        key = (model.lower(), version.lower(), price)
        if key in seen:
            continue
        seen.add(key)
        both = f"{model} {version}"
        out.append({
            "id": hashlib.sha1(f"{brand}|{model}|{version}".lower().encode()).hexdigest()[:12],
            "brand": brand,
            "model": model,
            "version": version,
            "fuel": r.get("fuel") or infer_fuel(both),
            "gearbox": r.get("gearbox") or infer_gearbox(both),
            "segment": segment_for(brand, model, version),
            "price": price,
            "url": r.get("url") or page_url,
        })
    return out


# ----------------------------------------------------------------------------- marka akışı
def discover_urls(session: requests.Session, brand: dict, cache: dict) -> list[str]:
    if brand.get("urls"):
        return brand["urls"]
    if cache.get(brand["name"]):
        return cache[brand["name"]]
    root = brand["root"]
    html = fetch_http(session, root)
    found: list[str] = []
    if html:
        soup = BeautifulSoup(html, "lxml")
        host = urlparse(root).netloc
        scored = []
        for a in soup.find_all("a", href=True):
            href = urljoin(root + "/", a["href"])
            txt = (a["href"] + " " + a.get_text(" ")).lower()
            if urlparse(href).netloc != host or "fiyat" not in txt:
                continue
            if re.search(r"teklif|randevu|test-s|sürüş|surus|iletisim|form", txt):
                continue  # fiyat listesi değil, form/teklif sayfaları
            score = (2 if "liste" in txt else 0) + (1 if "fiyat" in a["href"].lower() else 0)
            scored.append((score, href))
        for _, href in sorted(scored, key=lambda x: -x[0]):
            if href not in found:
                found.append(href)
    if not found and html:  # ana sayfa açıldıysa yaygın yolları dene; açılmadıysa vazgeç
        found = [root.rstrip("/") + p for p in ("/fiyat-listesi", "/fiyatlar")]
    if not found:
        return []  # önbelleğe yazma, bir sonraki saat tekrar denensin
    cache[brand["name"]] = found[:3]
    return cache[brand["name"]]


def scrape_brand(session, brand: dict, cache: dict, debug: bool) -> tuple[list[dict], dict]:
    name = brand["name"]
    urls = discover_urls(session, brand, cache)
    print(f"  [{name}] sayfalar: {urls}")
    all_items: list[dict] = []
    last_error = None if urls else "ana sayfa açılamadı veya fiyat bağlantısı bulunamadı"
    deadline = time.time() + 120  # marka başına en fazla 2 dk
    for url in urls:
        if time.time() > deadline:
            last_error = "süre doldu"
            break
        if not allowed(session, url):
            last_error = f"robots.txt izin vermiyor: {url}"
            continue
        parser = PARSERS.get(name)
        html = None if brand.get("render") else fetch_http(session, url)
        raw = []
        if html is not None:
            raw = parser(html, url) if parser else extract_generic(html, url)
        if not raw and (html is not None or brand.get("render")):  # sayfa var ama fiyat yok -> tarayıcıyla dene
            rendered = fetch_rendered(url)
            if rendered:
                html = rendered
                raw = parser(html, url) if parser else extract_generic(html, url)
        if debug and html:
            DEBUG_DIR.mkdir(exist_ok=True)
            (DEBUG_DIR / f"{re.sub(r'[^a-z0-9]+', '_', name.lower())}_{abs(hash(url)) % 10**6}.html").write_text(html, encoding="utf-8")
        if not raw:
            last_error = f"fiyat bulunamadı: {url}"
        all_items += normalize(raw, name, url)
        time.sleep(1)
    # aynı id iki sayfada çıktıysa düşük fiyatı tut
    uniq: dict[str, dict] = {}
    for it in all_items:
        if it["id"] not in uniq or it["price"] < uniq[it["id"]]["price"]:
            uniq[it["id"]] = it
    info = {"sourceUrl": urls[0] if urls else brand["root"], "error": None if uniq else last_error or "sonuç yok"}
    return list(uniq.values()), info


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand", action="append", help="sadece bu marka(lar)")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--fixture", help="yerel HTML dosyasını ayrıştır (ağ kullanmaz)")
    args = ap.parse_args()

    if args.fixture:
        name = (args.brand or ["Test"])[0]
        html = Path(args.fixture).read_text(encoding="utf-8")
        raw = PARSERS[name](html, "file://fixture") if name in PARSERS else extract_generic(html, "file://fixture")
        print(json.dumps(normalize(raw, name, "file://fixture"), ensure_ascii=False, indent=2))
        return 0

    old = load_json(DATA_FILE, {"items": [], "brands": {}})
    was_demo = bool(old.get("demo"))
    old_items = {} if was_demo else {i["id"]: i for i in old.get("items", [])}
    old_brands = {} if was_demo else old.get("brands", {})
    cache = load_json(DISCOVERED_FILE, {})
    session = make_session()
    wanted = {b.lower() for b in args.brand} if args.brand else None

    def work(b):
        try:
            return b["name"], scrape_brand(session, b, cache, args.debug)
        except Exception as e:  # noqa: BLE001  tek marka tüm işi düşürmesin
            return b["name"], ([], {"sourceUrl": b["root"], "error": f"hata: {e}"})

    todo = [b for b in BRANDS if not wanted or b["name"].lower() in wanted]
    with ThreadPoolExecutor(max_workers=6) as ex:  # markalar paralel çekilir
        results = dict(ex.map(work, todo))

    kept_items: dict[str, dict] = {}
    brand_info: dict[str, dict] = {}
    ts = now_iso()
    for brand in BRANDS:
        name = brand["name"]
        old_for_brand = [i for i in old_items.values() if i["brand"] == name]
        if wanted and name.lower() not in wanted:  # seçilmeyen markalar olduğu gibi kalsın
            for i in old_for_brand:
                kept_items[i["id"]] = i
            if name in old_brands:
                brand_info[name] = old_brands[name]
            continue
        new_items, info = results[name]

        suspicious = bool(old_for_brand) and len(new_items) < DROP_RATIO * len(old_for_brand)
        if new_items and not suspicious:
            for it in new_items:
                prev = old_items.get(it["id"])
                it["seenAt"] = ts
                if prev and prev["price"] != it["price"]:
                    it["prevPrice"], it["changedAt"] = prev["price"], ts
                elif prev:
                    it["prevPrice"], it["changedAt"] = prev.get("prevPrice"), prev.get("changedAt")
                kept_items[it["id"]] = it
            brand_info[name] = {"status": "ok", "updatedAt": ts, "count": len(new_items), **info}
            print(f"  [{name}] {len(new_items)} fiyat")
        else:
            for i in old_for_brand:
                kept_items[i["id"]] = i
            reason = "sonuç sayısı şüpheli ölçüde düştü" if suspicious else info["error"]
            prev_info = old_brands.get(name, {})
            brand_info[name] = {"status": "stale" if old_for_brand else "error",
                                "updatedAt": prev_info.get("updatedAt"), "count": len(old_for_brand),
                                "sourceUrl": info["sourceUrl"], "error": reason}
            print(f"  [{name}] ATLANDI: {reason}")

    items = sorted(kept_items.values(), key=lambda i: (i["brand"], i["model"], i["price"]))
    out = {"updatedAt": ts, "demo": False, "brands": brand_info, "items": items}
    unmapped = sorted({f'{i["brand"]} {i["model"]}' for i in items if not i.get("segment")})

    print(f"\nToplam {len(items)} ilan, segmenti bilinmeyen model: {len(unmapped)}")
    if args.dry_run:
        print(json.dumps(out, ensure_ascii=False, indent=2)[:3000])
        return 0
    DATA_FILE.parent.mkdir(exist_ok=True)
    DATA_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    UNMAPPED_FILE.write_text(json.dumps(unmapped, ensure_ascii=False, indent=1), encoding="utf-8")
    DISCOVERED_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
