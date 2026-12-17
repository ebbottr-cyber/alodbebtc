# ALODBEBTC kabul raporu

## Aşama 1 ve önceki panel talepleri

| Kontrol | Sonuç | Kanıt |
| --- | --- | --- |
| Veri doğrulaması ve fail-closed | PASS | 36 otomatik test; eski/uyuşmayan fiyat, eksik aday verisi ve risk verisi, RPC/rate-limit davranışı ve paper modundan sapmanın reddi. |
| Panel kimlik doğrulaması ve emir yasağı | PASS | Panel ve veri uçları anonim istekte HTTP 401, kimlikli okumada 200. POST emir isteği HTTP 405. Yalnızca sağlık ucu kimliksiz. |
| Kalıcı arşiv, migration ve tek süreç | PASS | Eski defter şeması migration testi, doğrulanmış fiyat ve reddedilen karar arşivi. Aynı Docker volume’üyle ikinci süreç reddedildi. |
| Docker kurulumu ve restart recovery | PASS | İzole Compose kurulumu sağlıklı. Cloud testinde doğrulanan CA paketi salt okunur bağlandı. Yeniden başlatma sonrası üç ETRE dolumu ve nakit korundu, tekrar emir oluşmadı. |
| Paper defteri mutabakatı | PASS | Otomatik testte açılış, kapanış, ücret ve kasıtlı nakit tutarsızlığı sınandı. Bulut defterinde üç ETRE dolumu mutabık. Canlı taramada BEALOD dolumu oluşmadı. Eski veritabanları için mutabakat migration anındaki bakiyeden sonraki dolumları kapsar. |
| Grafik, Haberler ve AI görünümü | PASS | 390 px Chromium testinde gerçek ETRE paper dolumuyla grafik işaretinin zamanı ve fiyatı, kaynak bağlantılı RSS haberleri ve LightGBM, River, Akademi durum ekranı doğrulandı. |
| Cyberbot Next arayüzünün iki piyasaya entegrasyonu | PASS | Paylaşılan `CyberbotNext-34025a3-Panel.zip` arşivinden uyarlanan panel 1440 px ve 390 px Chromium’da kontrol edildi. ETRE ve BEALOD arasında grafik geçişi, izleme filtresi, dönem seçimi, gerçek paper dolum etiketi, Haberler ve AI ekranı çalıştı. |
| Windows ZIP paket bütünlüğü | PASS | ZIP üretildi ve arşiv testi yapıldı. |
| Windows Server 2022 servis kurulum/güncelleme/geri alma | PASS | GitHub Windows 2022 çalıştırmasında temiz kurulum, yedekli güncelleme ve önceki uygulama sürümüne dönüş geçti. [Aşama 1 doğrulaması](https://github.com/ebbottr-cyber/alodbebtc/actions/runs/49868156267) |
| Tailscale erişimi ve cihaz erişim politikası | NOT_RUN | Bu test ortamı bir kullanıcı tailnet’ine bağlanmadı. |

## Aşama 2 ara kabulü

| Kontrol | Sonuç | Kanıt |
| --- | --- | --- |
| PumpPortal keşfi ve graduation kaydı | PASS | Genel WebSocket iki aboneliği onayladı. Canlı oluşturma ve migration olayları gözlendi. Arşiv testi aynı imzanın yeniden gelmesini ve sırası değişen olaylarda mint kimliğinin korunmasını sınadı. |
| Açıklanabilir puan ve creator gözlem arşivi | PASS | Testte puan bileşenlerinin toplamı ve hacim eşiğinin puandan bağımsız çalışması denetlendi. Yeniden gelen olaylar kurucu sayımını artırmadı. |
| Pump.fun bonding curve çözümlemesi | PASS | Gerçek mint ve curve çiftiyle hesap adresi doğrulandı. Şema testi rezervleri okudu ve farklı program sahibini reddetti. |
| Karşı olgu gözlemi | PASS | Testte 15 ve 60 dakikalık hedefler yazıldı. Farklı havuz fiyatı sonucu kapatmadı. Uygun zaman penceresindeki aynı havuz fiyatı gözlemi güncelledi ve emir oluşmadı. |
| PumpSwap kimliği, rezerv ve paper geçişi | PASS | Gerçek mint için kanonik havuz ve kasa hesabı Solana RPC üzerinden doğrulandı. Defter senaryosunda kanıt yokken ve kapasite yetmezken geçiş engellendi. Geçerli durumda pozisyonun fiyatı ve teminatı korunarak havuz güncellendi, yeni dolum oluşmadı ve mutabakat geçti. |
| GeckoTerminal hız sınırı | PASS | Yerel kota dolunca ağ çağrısı durdu. Pencere açıldığında ve sağlayıcının bekleme süresi sona erdiğinde tarama yeniden çalışabilir. Canlı API sınırında fiyatlar gizlendi. |
| Açık BEALOD pozisyonuyla canlı graduation | NOT_RUN | Gerçek bir açık BEALOD paper pozisyonunun graduation süreci bu işte gözlenmedi. |
| Büyük işlem ve holder sahipliği | PASS | Testte yinelenen imzalar ve anomali işaretli takaslar dışlandı. Aynı hesap sahibine ait token bakiyeleri bir arada değerlendirilerek örnek yoğunlaşma reddedildi. |
| Canlı karşı olgu sonuçlarının örneklem yeterliliği | NOT_RUN | Gözlem arşivi birikiyor. Bu kabul, strateji performansı veya model doğrulaması içermez. |

## Bekleyen aşamalar

BEALOD stratejisinin ilk kural seti ve gerekçe arşivi bu dalda bulunuyor. PumpPortal token oluşturma ve migration abonelikleri genel akışta doğrulandı. Sürekli curve takibi, ileri zincir analizi, ETRE katmanları, öğrenme ve Akademi için [zorunlu yol haritası](ROADMAP.md) geçerlidir. Yapay zekâ ekranındaki model durumları eğitim veya tahmin sonucu üretildiğini göstermez.
