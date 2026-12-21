# ALODBEBTC V7 inceleme paketi

Bu paket GitHub’daki `feature/bealod-v3-adaptive` dalının `f767bf387abfa77efa6902b1cdb2e7e1b662f342` commit’ini temel alır. VPS’te tarif edilen dört motorun ve Merkezi Akademi’nin üretim kaynakları bu depoda yoktur. Paket V7 **inceleme adayıdır**. Üretim şemaları, yapılandırma öncelikleri ve paper emir engelleri kaynak üzerinden doğrulanıncaya kadar üretim kabulü bekler.

## Windows ön kontrolü

Ayıklanmış paket kökünden, yönetici PowerShell oturumunda şu komut salt okunur envanter çıkarır.

```powershell
.\deploy\v7\verify.ps1 -Inventory
```

Envanter görev adını ve çalışma dizinini, 3000 portunu ve Python, Node, Freqtrade süreçlerinin bellek ölçümlerini listeler. Görev komut satırını ve kimlik doğrulama bilgilerini dışarı vermez.

```powershell
.\deploy\v7\install.ps1
```

Ön kontrol, depodaki yükleyiciye ait görev eyleminin çalışma dizininden etkin release’i bulur. Kaynak dosyalarını temel commit’le karşılaştırır ve port 3000’deki paper panel ile defter mutabakatını sorgular. Sürüm numarası veya sürüm klasörü adı varsaymaz. Görev yapısı farklıysa ya da bir yerel yama varsa durur.

Üretim kaynak eşlemeleri, işlemlerin paper olduğu ve çalıştırma hesabının veri okuma yetkisi doğrulandıktan sonra, **yalnızca uyumlu ortamda** aşağıdaki tek komut kullanılabilir.

```powershell
.\deploy\v7\install.ps1 -Apply
```

`update.ps1 -Apply` aynı yolu çalıştırır. Betik portu, görev hesabını ve görev parametrelerini muhafaza eder. Mevcut SQLite defterini online backup API ile yedekler ve yedeğin bütünlüğünü denetler. Görev XML’iyle panel yapılandırmasını aynı yedek dizinine kaydeder. Yeni dosyaları ayrı release’e koyup offline psutil tekerleğini kurar. Kaynak doğrulaması geçerse yalnızca panel görevini yeni çalışma dizininde başlatır. Sağlık, mutabakat veya piyasa kanıtı başarısız olduğunda önceki çalışma dizinine döner. Harici motorları ve Akademi’yi yönetmez. Eski ETRE ve BEALOD defteri V7 monitör modunda salt okunurdur. Aynı başarılı güncellemeyi tekrar çalıştırmak mevcut release’i doğrular. Rollback için `.\deploy\v7\rollback.ps1` kullanılır. Rollback önce mevcut defterin tutarlı yedeğini alır ve önceki kaynak sürümüne döner. Yeni işlemleri eski yedekle değiştirmez.

## Çevrimiçi başlatıcı

`deploy/v7/online.ps1` yönetici PowerShell oturumunda aday ve temel commit arşivlerini GitHub'dan indirir. Arşivler SHA-256 ile doğrulanır ve geçici dizin temizlenir. `-Action Verify` varsayılan salt okunur ön kontroldür. `-Action Inventory` Windows görev ve süreç envanterini çıkarır. Üretim kaynakları doğrulandıktan sonra `-Action Apply` mevcut yedekleme ve doğrulama akışını çağırır. `-Action Rollback` önceki sürüm için mevcut geri dönüş betiğini kullanır. Varsayılan Windows Python yolu `C:\Python312\python.exe` değeridir.

## Etkin VPS kaynaklarını toplama

GitHub’dan sabit commit ile alınan çalışma kopyasının kökünde aşağıdaki komut, görevleri, kaynak köklerini ve 3000 portunun süreç kimliğini JSON olarak ekrana yazar. Görev argümanlarının değerleri, veri dosyaları ve kaynak içerikleri çıktıya dahil edilmez.

```powershell
.\deploy\v7\collect-source.ps1 -InventoryOnly
```


Ön kontrol `Release differs from verified base` döndürürse etkin VPS kaynakları GitHub tabanından farklıdır. `deploy/v7/collect-source.ps1` etkin panel sürümünü Scheduled Task üzerinden bulur. Kaynak kodu ve sınırlı görev envanterini Windows kullanıcı dizininde bir ZIP'e yazar. Görev parametresi değerleri, veritabanları, canlı ayar dosyaları, model dosyaları ve loglar arşiv dışında kalır. Yaygın kimlik bilgisi kalıpları bulunan kaynaklar `inventory.json` içindeki `held_files` alanına yazılır. Arşivi paylaşmadan önce kaynaklarda gömülü anahtar veya parola bulunmadığını inceleyin.

## Kaynak eşlemesi

`v7-sources.example.toml` bir şablondur. Üretici süreçler ve gerçek dosya yolları belirlendikten sonra ilgili alanlar `state\v7-sources.toml` içinde tanımlanır. Her piyasa, kendi motorundan atomik olarak yayımlanan iki JSON kullanır. Yayımlayıcıların kaynaklarının bu pakete ayrıca bağlanması gerekir. Model ve emir motoru arasında V7 panelinden yazma yolu bulunmaz.

- Heartbeat alanları `market`, `mode: "paper"`, `live_orders: false`, UTC Unix saniye cinsinden `observed_at`, `state` ve `process: {pid, created_at, executable}` değerleridir. İzinli durumlar RUNNING, TRAINING, DOWNLOADING, WAITING, RAM HOLD, STOPPED ve ERROR. WAITING ve RAM HOLD sırasında işlem sinyalleri panelde güncel gösterilmez. Eğitimin başlangıç Unix zamanını `training_cycle_started`, süren pariteyi `active_pair` alanı taşır. En fazla 90 saniyelik heartbeat güncel sayılır. Akademi başlama denetimi daha sıkı 30 saniyelik eşiği kullanır.
- Portföy alanları `market`, `mode`, `live_orders`, `observed_at`, `currency`, motorun risk katmanından gelen etkin `max_positions`, `account`, `history`, `signals`, `positions`, `trades` ve `ai`. Alan adları ve sınırlar `alodbebtc/v7.py` içinde tanımlıdır. `win_rate` 0–1 oranıdır. Özkaynak noktaları `{bucket, value}`, sinyaller `{asset, signal, observed_at, expires_at, score}` biçimindedir. Her K/Z alanı, hesap para biriminde kaynak defterinden gelir. Gerçekleşmiş ve gerçekleşmemiş K/Z ayrı sağlanır. Karşılaştırmayı mümkün kılmak için gün, hafta ve ay K/Z tanımları, komisyonlar ve hesap saat dilimi üretici tarafından açıkça sabitlenmelidir.
- KAISER’in mevcut yerel API’si bu sözleşmeyi sunuyorsa `snapshot` yerine `snapshot_url` tanımlanabilir. İstemci döngü adreslerine HTTP GET yapar ve yönlendirme izlemez. Son başarılı portföy anlık görüntüsü süreç içindeki küçük önbellekte kalır.
- FREQAI, çözümlenmiş paper ayarlarını, resmi `pair_dictionary.json` öğelerini, bunlarla eşleşen LightGBM artifact ve metadata dosyalarını, log dosyasını ve salt okunur paper SQLite defterini ayrı ayrı inceler. Model dosyalarını açıp deserialize etmez. Yapılandırılmış heartbeat yoksa resmi Freqtrade log biçimini kullanabilmek için `heartbeat` alanını çıkarıp `log_utc_offset_minutes` alanını eklemek gerekir. Bu yolda panel, heartbeat PID’si, süreç başlangıç tarihi, komut satırındaki tek config ve eğitim logunu eşleştirir. Config yolu mutlak olmalı ve gizli değer içermeyen çözümlenmiş dry-run ayarlarına işaret etmelidir. Sonradan devreye giren runtime override’lar ayrıca kaynakta denetlenmelidir. Aktif eğitim döngüsü yüzdesi, geçerli döngü başlangıç zamanı ile artifact kanıtı birlikte varsa gösterilir.
- `research` mevcut Akademi araştırma dizininden piyasa bazlı HOLD raporuna işaret eder. İsteğe bağlı `shadow_signals`, `alodbebtc.v7_shadow` ile üretilen ve süresi dolmamış gölge tahminlerine işaret eder. V7 alanları panelde aktif ve shadow model için ayrı tutulur. Mevcut kontrol süreçleri model seçimi ve terfiden sorumlu kalır.

## Araştırma

`python -m alodbebtc.v7_research` mevcut Akademi altında hazırlanmış bir araştırma dizininde tek çalışımlık shadow işidir. Araştırma kökü `.alodbe-research-root` işaretini ister. Tüm piyasalar bu kökü paylaşır. Yalnızca ayrı araştırma dosyalarına çıktı yazar. İşlem motoruna veya mevcut model kayıt dizinine bağlanmaz. Araştırma ortamı bağımlılıkları model işine göre psutil, numpy, scikit-learn, LightGBM, XGBoost CPU, River ve Qlib’dir. Bunlar mevcut Akademi’nin Python ortamına göre yönetilmelidir. Panel paketi, Windows için sadece doğrulanmış psutil tekerleğini içerir.

CSV kimliği `market,asset,observed_at,feature_at,label_at,gross_return,cost` ve piyasaya özgü özelliklerdir. Her gözlemden sonraki etiket zamanı ayrıdır. Her zaman bölmesinde etiket tarihi sınırı geçen eğitim satırları çıkartılır. Son test dilimi ayrı tutulur. Komisyon ve kayma için pozitif maliyet tabanı zorunludur. Sonucun her zaman terfi durumu HOLD’dur. BIST ve NASDAQ için `python -m alodbebtc.v7_qlib`, mevcut Qlib sağlayıcısının günlük takvim ve verisinden sınırlı CSV çıkarabilir. Varlık eşlemesi ve sektör karşılaştırmalarının ilgili tarihte geçerli olması kaynağı sağlayan tarafın sorumluluğundadır. KAISER işinde işlem ve kaçırılan fırsat etiketlerinin hangi defter ve tarama kayıtlarından çıkarıldığı canlı kaynakla doğrulanmalıdır.

Test ve kapsam ayrıntıları [test raporunda](../../reports/V7-TEST.md), [değişiklik raporunda](../../reports/V7-CHANGES.md) ve [RAM raporunda](../../reports/V7-RAM.md) yer alır.
