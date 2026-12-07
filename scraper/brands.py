"""Markalar ve fiyat sayfaları.

Her marka için:
  name   : görünen ad
  root   : resmi site ana adresi
  urls   : (isteğe bağlı) fiyat listesi sayfalarının kesin adresi. Verilmezse
           scraper ana sayfadaki "fiyat" içeren bağlantıları kendisi bulur.
  render : True ise sayfa tarayıcıyla (Playwright) açılır; fiyatlar JavaScript
           ile geliyorsa gerekir. False ise önce düz HTTP denenir, sonuç boşsa
           otomatik olarak tarayıcıya geçilir.
  parser : (isteğe bağlı) PARSERS içindeki özel ayrıştırıcının adı.

ÖNEMLİ: Buradaki adresler resmi ana sayfalardır; fiyat sayfası yolları
doğrulanmadı. İlk kurulumda her markayı şöyle deneyin:
    python scraper/scrape.py --brand Renault --debug
Çıktıda hangi sayfaların bulunduğu ve kaç fiyat ayrıştırıldığı görünür.
Bir marka 0 sonuç veriyorsa "urls" alanına doğru sayfayı yazın veya
PARSERS'a özel bir ayrıştırıcı ekleyin.
"""

BRANDS = [
    {"name": "Renault", "root": "https://www.renault.com.tr"},
    {"name": "Dacia", "root": "https://www.dacia.com.tr"},
    {"name": "Fiat", "root": "https://www.fiat.com.tr"},
    {"name": "Toyota", "root": "https://www.toyota.com.tr"},
    {"name": "Hyundai", "root": "https://www.hyundai.com/tr"},
    {"name": "Volkswagen", "root": "https://www.vw.com.tr"},
    {"name": "Škoda", "root": "https://www.skoda.com.tr"},
    {"name": "Opel", "root": "https://www.opel.com.tr"},
    {"name": "Peugeot", "root": "https://www.peugeot.com.tr"},
    {"name": "Citroën", "root": "https://www.citroen.com.tr"},
    {"name": "Ford", "root": "https://www.ford.com.tr"},
    {"name": "Honda", "root": "https://www.honda.com.tr"},
    {"name": "Kia", "root": "https://www.kia.com/tr"},
    {"name": "SEAT", "root": "https://www.seat.com.tr"},
    {"name": "Cupra", "root": "https://www.cupraofficial.com.tr"},
    {"name": "Nissan", "root": "https://www.nissan.com.tr"},
    {"name": "Chery", "root": "https://www.cherytr.com"},
    {"name": "Togg", "root": "https://www.togg.com.tr"},
    {"name": "BYD", "root": "https://www.bydauto.com.tr"},
    {"name": "MG", "root": "https://www.mgmotor.com.tr"},
    {"name": "Tesla", "root": "https://www.tesla.com/tr_tr"},
    {"name": "BMW", "root": "https://www.bmw.com.tr"},
    {"name": "Mercedes-Benz", "root": "https://www.mercedes-benz.com.tr"},
    {"name": "Audi", "root": "https://www.audi.com.tr"},
    {"name": "Volvo", "root": "https://www.volvocars.com/tr"},
    {"name": "Mazda", "root": "https://www.mazda.com.tr"},
    {"name": "Suzuki", "root": "https://www.suzuki.com.tr"},
    {"name": "MINI", "root": "https://www.mini.com.tr"},
    {"name": "Jeep", "root": "https://www.jeep.com.tr"},
    {"name": "Lexus", "root": "https://www.lexus.com.tr"},
]

# Özel ayrıştırıcı örneği (sitenin kendi JSON'u/API'si varsa daha sağlamdır):
#
# def renault_parser(html: str, url: str) -> list[dict]:
#     data = json.loads(html)                     # örn. bir API yanıtı
#     return [{"model": m["name"], "version": v["name"], "price": v["price"],
#              "fuel": v.get("fuel"), "url": url} for m in data for v in m["versions"]]
#
# PARSERS["Renault"] = renault_parser
PARSERS: dict = {}
