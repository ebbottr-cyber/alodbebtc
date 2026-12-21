# V7 doğrulama raporu

| İstenen kontrol | Cloud sonucu | Windows VPS sonucu |
| --- | --- | --- |
| FREQAI motor sağlığı ve heartbeat kesilmesi | Süreç kimliği durumu, eski heartbeat ve STOPPED geçişi test fikstürüyle geçti | Bekliyor |
| FREQAI eğitim ilerlemesi | Parite sözlüğü, benzersiz parite sayısı, mevcut ve eksik model dosyaları test fikstürüyle geçti | Etkin 100 paritenin tam eğitimi bekliyor |
| KAISER API timeout, kart ve geri dönüş | HTTP timeout ve başarılı yanıt testleri geçti. 393 × 851 Android Chromium emülasyonunda STALE ve toparlanma görüldü | Kök neden ve üretim toparlanması bekliyor |
| BIST ve NASDAQ maksimum 10 | Panel, yayımlanan 10’u doğruluyor ve yayımlanmış 3’ü koruyup tutarsız olarak gösteriyor | Risk motoru ve runtime override değişikliği bekliyor |
| Bakiye ve açık pozisyonların korunması | Salt okunur modu, açık pozisyonu ve bakiyeyi koruyan SQLite yedeği geçti | Bekliyor |
| Portföy çift sayımı | Dört etkin anahtar ve ayrı eski hesap uç noktası kapsamı geçti | Üretim hesap kimlikleri bekliyor |
| SQLite bütünlüğü | Fixture üzerinde online backup ve integrity_check geçti | Tüm üretim SQLite dosyaları bekliyor |
| RAM koruması | Guard birim testlerinde taze STOPPED ve bayat heartbeat ayrımı geçti. Linux gölge eğitim çalıştı | FREQAI 6 GiB ve VPS’te Windows Job Object sınırı doğrulaması bekliyor |
| Mobil PWA | Dört kart, KAISER menüsü, Android görünümü, manifest, ikonlar ve etkin service worker Chromium ile geçti | VPS URL’si ve fiziksel mobil kurulum bekliyor |
| Gerçek emir engelleme | Panel HTTP POST’a 405 verdi, canlı mod başlangıçta reddedildi ve canlı etiketli snapshot önbellekten atıldı | Dört harici motorun emir yolları bekliyor |
| Güncelleme ve geri dönüş | PowerShell parser geçti. Temel sürüm fingerprint’i yerel yama fikstürünü reddetti. Yedek ve veri koruma yerelde geçti | Scheduled Task geçişi ve rollback uygulanmadı |
| Merkezi Akademi veri okuması | Ortak CSV sözleşmesi, veri kalitesi ve ileri etiket sızıntısı testleri geçti | Dört piyasa için üretim veri okuması bekliyor |

Cloud’da 62 kontrol geçti ve Windows Job Object testi platform nedeniyle atlandı. Tam çalıştırma komutu `V7_BROWSER=1 python -m unittest discover -s tests -v`. Python 3.12 ve Chromium kullanıldı. HTTP ve tarayıcı testleri çalışma ortamının loopback soketlerine erişen oturumda çalıştırıldı. Güvenlik sınırları nedeniyle standart komut sandbox’ında soket açılması ilk denemede reddedildi. PowerShell 7.7.1 ayrıştırması Linux’ta yapıldı.

## Gerçek verili gölge deney

Binance Data Vision USDⓈ-M BTCUSDT 15 dakikalık Ocak 2025 genel arşivi. 2.955 etiketli gözlem. Sıralı üç bölme ve son bölmenin öncesinde kapanan eğitim etiketleri kullanıldı. Son holdout 591 gözlem içerdi. Karşılaştırma maliyeti işlem başına 10 baz puan varsayımıdır. Toplam net getiri sütunu, maliyet sonrası tahmin işlemlerinin birim getiri toplamıdır. Canlı hesap özsermayesi veya bileşik kâr olarak yorumlanmaz.

| Model | Holdout dengeli doğruluk | Karar sayısı | Net toplam |
| --- | ---: | ---: | ---: |
| LightGBMRegressor 4.7.0 | %51,33 | 103 | −%8,99 |
| XGBoost 3.4.1 | %51,96 | 122 | −%12,82 |
| Her ara dönemde long referansı | %50,00 | 591 | −%61,49 |

İki aday da HOLD. Bu deney ayrı bir Cloud araştırma dizininde, gerçek Freqtrade süreci yerine durmuş süreç fikstürüyle çalıştırıldı. Komutun girdi oluşturucusu `scripts/v7_binance_sample.py`. [Makine okunur deney sonucu](binance-futures-shadow.json) · [Genel veri arşivi](https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/15m/BTCUSDT-15m-2025-01.zip)

Her iki kaydedilmiş model de 1 Şubat 2025 saat 05.15 UTC BTCUSDT gözlemiyle yeniden yüklendi ve WAIT yayımladı. Tahmin edilen 15 dakikalık hareketler sırasıyla %0,0036 ve %0,0231 idi. İkisi de %0,10 maliyet eşiğinin altında kaldı. Tarihsel replay çıktısı etkin panel sinyali olarak kabul edilmez. [Şubat arşivi](https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/15m/BTCUSDT-15m-2025-02.zip)

İlk Windows CI koşusunda iki fixture SQLite bağlantısı açık kaldığı için geçici dizin temizliği hata verdi. Job Object düşük limit testi aynı koşuda geçti. Fixture bağlantıları deterministik olarak kapatılacak şekilde düzeltildi. [Windows CI geçmişi](https://github.com/ebbottr-cyber/alodbebtc/actions/workflows/v7-validation.yml?query=branch%3Acodex%2Fv7-unified-ai)

## Heartbeat ve envanter güncellemesi

Python 3.12 ile `python -m unittest discover -s tests -q` çalıştı. 63 test geçti. Chromium ve Windows Job Object kontrolleri bu koşuda atlandı. Yeni testler, önbellekteki heartbeat 90 saniyeyi geçtiğinde sinyallerin hemen kaldırıldığını ve WAITING ile RAM HOLD durumlarında sinyal yayımlanmadığını doğruladı. Salt okunur `-InventoryOnly` akışının Windows VPS çalıştırması bekliyor.
