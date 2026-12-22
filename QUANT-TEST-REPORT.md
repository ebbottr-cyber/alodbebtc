# Quant V1 doğrulama raporu

## Test edilen

- Cloud Linux Python 3.12 ve Chromium’da 89 test yürütüldü. 88 test geçti, Windows Job Object testi atlandı. HTTP Basic Auth, verilen bütün Quant GET rotaları, canlı/paper emir yazma yolu bulunmaması, SQLite salt okunur davranış, yabancı veritabanını koruma, RAM eşiği, çift kayıt/çelişki, ileriye bakış ve walk-forward maliyet testi kapsandı.
- Desktop ve 390 px mobil Chromium’da Quant navigasyonu, Lightweight Charts mum grafiğinin ihtiyaç anında yüklenmesi, eski Navy PWA ve Türkçe kayıt sorgusu doğrulandı.
- 11 PowerShell dosyası PowerShell 7.4 ayrıştırıcısından ve uygulama JavaScript dosyaları Node sözdizimi kontrolünden geçti.
- Binance BTCUSDT USD-M arşivinden dört UTC gününde 5.760 bir dakikalık mum doğrulandı. İlk gün tekrar içe aktarıldığında 0 yeni satır yazıldı. Başka bir açık arşivde 402.023 gerçekleşen işlem ve 168.096 aggregate trade kaydı checksum ile doğrulandı ve ayrı araştırma dosyasına yazıldı.
- Binance mumlarından 346 olgunlaşmış 15 dakikalık araştırma örneği çıktı. Mevcut Akademi’nin veri şeması ve point-in-time denetimi örnekleri kabul etti.
- CCXT ile Kraken BTC/USD ve Binance BTC/USDT:USDT order book ve ticker verisi alındı. Binance funding ve open interest döndürdü. Mevcut HTTPS proxy ve sertifika doğrulaması kullanıldı.
- OpenBB 5.0.0, Python 3.12 üzerinde SEC finansal tablo ve OECD makro işlem imzalarını sundu. Gerçek ECB takvim isteği 15 satırlık export oluşturdu. SEC ve OECD için üretim erişim kabulü bekliyor.
- CPython 3.12 Windows x64 hedefi için 22 CCXT wheel dosyası çözümlendi ve paket özetleriyle eşleştirildi.

## Ölçümler

Linux Cloud önizleme sürecinde, önbellekli on yerel istekle altı piyasa özetinin medyanı 0,69 ms ve 2,4 KiB idi. 720 mum taşıyan gerçek tarihsel yanıtın medyanı 3,74 ms ve 77,3 KiB idi. Python panel süreci yaklaşık 24,5 MiB RSS ve gözlem anında %0,6 CPU gösterdi. Bu ölçümlerin kapsamı Cloud önizlemesi ve kamuya açık araştırma verisi. VPS’nin 18 CPU/24 GB profilinde iş yükü ölçülmedi.

## Üretimde doğrulanacak

Windows Server 2022’de Scheduled Task geçişi, CCXT wheel kurulumunun çalışma zamanı, yedekleme, geri dönüş, panel erişim güvenliği ve gerçek altı piyasa kapsamı için kabul bekliyor. VPS ön kontrolünde etkin kod ağacı paket tabanından farklı çıktı. Kullanıcının VPS’de ürettiği kaynak arşivi bu görevde yüklenmedi. Manuel paper, özel üretim veri yazıcıları ve model terfi davranışlarının çalışan VPS kaynaklarından incelenmesi gerekir.

## GitHub değişiklik kapsamı

Quant Python modülleri, mevcut HTTP katmanı, beyaz Quant arayüzü ve V7 paketleyici/dağıtım betikleri. Aktif strateji ve yürütme motorları, kullanıcı defterleri ve VPS görev tanımları değiştirilmedi. Kaynak uyumsuzluğu koruması uygulanmaya devam eder.
