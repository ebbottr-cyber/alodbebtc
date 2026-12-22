# Navy V7 test raporu

Test ortamı Cloud Linux, Python 3.12, Node.js ve Chromium. Tarayıcı testleri gerçek panel işleyicisini yerel HTTP üzerinden ve test kimliğiyle açtı. Üretim kayıtları ve referans tasarım görseli ortamda bulunmadı.

| Kontrol | Sonuç |
| --- | --- |
| Python derleme ve JavaScript syntax | Geçti |
| Birim, entegrasyon ve tarayıcı testleri | 76 test toplandı, 75 geçti ve Windows Job Object testi Linux’ta atlandı |
| PowerShell sözdizimi | 11 dosya PowerShell 7.4 ayrıştırıcısında geçti |
| HTTP, API yolu, Basic Auth, POST reddi, cache kontrolü, CSV/JSON | Geçti |
| SQLite salt okunur FREQAI erişimi, online backup, defter korunması | Geçti |
| USD/USDT/TRY, eksik ve bayat kur, nakit/özsermaye, PnL, geçmiş kurda ileriye bakış | Geçti |
| FREQAI heartbeat, KAISER zaman aşımı ve toparlanması, süre aşan sinyaller | Geçti |
| Regresyon metrikleri, KAISER baseline başarısızlığı, model terfi kilidi | Geçti |
| Linux kilit dosyası salt okunur gözlem ve kalıcı olay tekilleştirmesi | Geçti |
| 1920×1080 masaüstü, 390 px mobil, navigasyon, arama, PWA | Chromium’da geçti |
| Frankfurter, Kraken ve Binance genel kaynak erişimi | Cloud’da geçerli veri yanıtı alındı |
| Windows Job Object, 5.1 çalışma zamanı, Scheduled Task, Tailscale, VPS geri dönüş | Gerçek Windows VPS’de çalıştırılmadı |
| Referans görselle karşılaştırma | Referans görseli erişilebilir değildi |

Motorlar üretim verisi bağlı olmadığında ekran görüntülerinde veri yok durumu gösterilir. Piyasa kartlarında görünen boş alanlar üretim değerlerine dönüştürülmedi.

## Performans

Piyasa adaptörleri 10 saniye süreli cache ve bağımsız hata yönetimi kullanır. Kur kaynakları 120 saniye, kaynak ölçümleri 30 saniye, Scheduled Task görünümü 60 saniye cache kullanır. SQLite piyasa sorgularında satır sınırı ve ilerleme zaman aşımı bulunur. Tarayıcı masaüstünde 30 saniye, mobilde 60 saniye aralıkla ve görünür durumdayken yeniler. Üretim VPS RAM, CPU ve gecikme profili ölçülmedi.
