# Müşteri Avı Listesi

Her gün kendini güncelleyen, paylaşılabilir bir müşteri avı sayfası:

- **Açık web/uygulama ilanları** — R10.net "Yazılım & Kodlama İş Verenler" bölümünden, her gün 07:23'te.
- **Web sitesi kayıtlı olmayan işletmeler** — OpenStreetMap'ten (telefonu olan, web sitesi alanı boş), her Pazartesi.

Telefona ya da bilgisayara uygulama olarak yüklenebilir (PWA); ilk açılışta ilgi alanları sorulur, hesap gerekmez, seçimler yalnızca tarayıcıda saklanır.

Tamamen ücretsiz çalışır: GitHub Actions (zamanlayıcı) + GitHub Pages (barındırma).

## Elle güncelleme
GitHub → Actions → "Listeyi güncelle ve yayınla" → Run workflow. İşletmeleri de hemen yenilemek için "İşletme listesini de şimdi yenile" kutusunu işaretle.

Yerelde: `python scripts/update.py --osm`

## Veri kaynakları
- İşletmeler: © OpenStreetMap katkıcıları, ODbL lisansı.
- İlanlar: R10.net. İlan sahiplerinin telefon numaraları sayfada gizlenir.
