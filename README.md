# SıfırFiyat – sıfır araç fiyat listesi

Üretici sitelerinden sıfır araç fiyatlarını **her saat** çeker, tek sayfada listeler.
Segment (A–F), marka, yakıt, fiyat aralığı filtresi ve fiyat sıralaması vardır.

```
index.html                  arayüz (tek dosya, sunucu gerektirmez)
data/prices.json            fiyat verisi (scraper her saat üzerine yazar)
scraper/scrape.py           fiyat çekici
scraper/brands.py           marka listesi ve fiyat sayfası adresleri
scraper/segments.py         model → segment eşlemesi
.github/workflows/update.yml  saatlik çalışma + yayın
```

## Kurulum (yaklaşık 10 dk, ücretsiz)

1. GitHub'da yeni bir **public** depo açın ve bu klasörün içeriğini yükleyin (`main` dalı).
2. Depoda **Settings → Pages → Source: GitHub Actions** seçin.
3. **Actions** sekmesinden "Fiyatları güncelle ve yayınla" iş akışını **Run workflow** ile bir kez elle çalıştırın.
4. Bittiğinde site `https://KULLANICI.github.io/DEPO/` adresinde açılır. Bundan sonra her saat kendiliğinden güncellenir.

## Önemli: ilk çalıştırmada marka marka kontrol edin

Marka sayfalarının adresleri ve HTML yapıları buradan doğrulanamadı. Scraper önce ana sayfada "fiyat" içeren
bağlantıyı arar, sayfadan tablo / JSON-LD / kart yapısını otomatik ayrıştırır, gerekirse tarayıcıyla (Playwright) açar.
Her markada çalışacağının garantisi yoktur. Kendi bilgisayarınızda:

```bash
pip install -r requirements.txt && python -m playwright install chromium
python scraper/scrape.py --brand Renault --debug      # tek marka dene, HTML'i .debug/ altına kaydeder
```

Bir marka 0 fiyat veriyorsa:
- `scraper/brands.py` içinde o markaya `"urls": ["https://.../fiyat-listesi"]` ekleyin, veya
- sitenin fiyatları çektiği JSON/API adresini bulup `PARSERS` içine kısa bir ayrıştırıcı yazın (örnek dosyada var).

`data/unmapped.json` segmenti bulunamayan modelleri listeler; `scraper/segments.py` içine ekleyin.

## Güvenlik önlemleri

- Bir marka çekilemezse o markanın **eski fiyatları korunur** ve sitede uyarı çıkar.
- Sonuç sayısı eskisinin %40'ının altına düşerse (site yapısı değişmiş olabilir) güncelleme reddedilir.
- `robots.txt` izin vermeyen sayfalar çekilmez. Sitelerin kullanım şartlarını kontrol etmek sizin sorumluluğunuzdadır.

## Bilmeniz gerekenler

- GitHub'ın zamanlanmış işleri birkaç dakika gecikebilir; 60 gün hiç etkinlik olmayan depoda durdurulabilir (bot commit'leri bunu çoğunlukla önler).
- Fiyatlar üreticilerin liste fiyatlarıdır; kampanya/bayi farkı olabilir.
- Şu an `data/prices.json` içinde 7 satırlık **örnek veri** var; ilk başarılı çalıştırmada tamamen gerçek veriyle değişir.
