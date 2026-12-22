# Navy V7 dağıtım raporu

## Kaynak denetimi ve korunma matrisi

Geliştirme tabanı, `codex/v7-unified-ai` dalının `e2d13a66aee1f96b62690399512c3fe99eb4802c` sürümüdür. `main` dalı yalnızca önceki ETRE ve BEALOD terminalini içeriyordu. Depodaki V7 dalında HTTP sunucusu, Basic Auth, FREQAI SQLite sorguları, model metadata okuyucusu, standart paper anlık görüntü sözleşmesi ve araştırma kodu bulundu. Cloud oturumunda Windows VPS, Tailscale kimliği, üretim veritabanları ve referans görseli yoktu.

| Bileşen | Depoda bulunan kanıt ve koruma | Üretimde doğrulanacak kaynak |
| --- | --- | --- |
| ETRE / BEALOD | Mevcut defter, API ve arayüz. Monitor modunda salt okunur ve ayrı arşiv | Etkin Scheduled Task, hesap ve SQLite mutabakatı |
| Binance FREQAI | Resmi trade SQLite sorgusu, dry-run kanıtı, heartbeat, model dosyası metadata eşlemesi | `C:\ALODBE-FREQAI\freqai-paper.sqlite3`, etkin config/override, log, model identifier ve cüzdan export şeması |
| Solana KAISER | Salt okunur dosya veya loopback JSON adaptörü ve bayat veri koruması | `C:\ALODBE-KAISER\data\kaiser.sqlite3`, gerçek portföy/quote API’si, heartbeat ve güvenli manuel paper rotası |
| BIST | Paper anlık görüntü, salt okunur fiyat ve veri kapsamı raporu | `history\bist.sqlite3`, `state\bist_paper.sqlite3`, üretici şemaları, seans ve veri gecikmesi |
| NASDAQ | Paper anlık görüntü, salt okunur fiyat ve veri kapsamı raporu | `history\nasdaq_history.sqlite3`, `auto-paper-pilot\engine.sqlite3`, üretici şemaları, seans ve veri gecikmesi |
| Akademi | Mevcut shadow araştırma ve RAM koruması, rapor okuma, paylaşımlı kilit dosyası yaşı | `C:\ProgramData\ALODBEBTC-AI` altındaki Akademi bileşenleri, aktif görevler, kayıt şemaları ve kilit sahibi |
| VPS / Tailscale | Aynı loopback portu, Basic Auth ve yalnız panel görevi için release değişimi | Task Scheduler izinleri, Windows 5.1, gerçek RAM/disk, Tailscale HTTPS |

`academy.py`, `collector.py`, `shared_guard.py`, `ai_supervisor.py`, `intelligence_core.py`, `label_engine.py`, `central_v1.py`, `central_v2.py`, `central_v3.py`, `learning_v4.py`, `training_readiness.py`, `quant_research.py` ve `bist_bridge.py` bu depoda bulunmadı. Bunlar, dört motorun aktif kaynakları veya salt okunur sütun ve API sözleşmeleri ve gizli değer içermeyen görev envanteri üretim eşlemelerini tamamlamak için gereken girdilerdir.

## Kurulum sırası

1. `VERIFY.ps1 -Inventory` ile görevleri ve port 3000 sürecini inceleyin. Etkin panel Git sürümüyle uyuşmuyorsa `deploy\v7\collect-source.ps1` etkin kaynak ağacını toplayabilir.
2. `state\v7-sources.toml` yolunda doğrulanmış paper kaynakları tanımlanmalıdır. Dağıtımda paket şablonu üretim ayarlarına otomatik yazılmaz.
3. `INSTALL.ps1 -Apply` yalnızca tanınan panel görevi ve doğrulanmış taban imzalarını kabul eder. Manuel değişiklikler işlemden önce durdurur.
4. RAM ve disk eşikleri kontrol edilir. Önceki kaynak ağacı, panel yapılandırmaları ve ilgili görev XML’leri VPS’nin yedek dizinine kopyalanır. Ayrı release klasörüne kopyalanan kod doğrulanır ve sabit Windows psutil tekerleği çevrimdışı kurulur.
5. Staging, Python uygulama kontrolü, read-only kaynak kanıtı ve kaynak/kurulum tutarlılığı denetiminden geçer. SQLite yedekleri online backup API ile ve `integrity_check` ile alınır. Pozisyon hedefi farkı raporlanır ve motor konfigürasyonuna yazılmaz.
6. Onaylı uygulama yalnızca depo tarafından yönetilen `ALODBEBTC-Paper` görevini durdurur, görev çalışma dizinini değiştirir ve aynı portta paneli başlatır. Sağlık veya mutabakat başarısızsa eski çalışma dizini geri yüklenir. Geri dönüş sırasında işlem veritabanları yerinde kalır.

## Navy kaynak sözleşmesi

`[navy]` bölümü, geçerli `v7-sources.toml` dosyasına eklenebilir. Dosya yolları mutlaktır. `academy`, `models`, `training`, `learning`, `optimization`, `backtests`, `data`, `risk` anahtarları atomik yayımlanan JSON nesnelerine işaret eder. Her nesne `kind`, `mode: "paper"`, `live_orders: false`, UTC Unix saniye cinsinden `observed_at`, isteğe bağlı `provider` ve `rows` içerir. İzinli alanlar `alodbebtc/navy.py` içindedir. Dosyalar en fazla 1 MiB ve 600 satır olabilir. Akademi operasyon akışını beslemek için genel aşama satırlarının `stage` ve `state` alanları bulunur. Piyasa bazlı aşama kayıtları ayrıntı ekranında gösterilir.

- `[navy.market_quotes]` içinde piyasa adı ve `kind: "quotes"` olan fiyat export yolu tanımlanabilir. `time` UTC Unix saniyesidir. OHLC değerleri kaynakta kaydedilmiş fiyatlardır.
- `fx` dosyası `base: "USD"` ve `rates` nesnesi içerir. TRY ve USDT listelerinde `at`, `usd_per_unit`, `source` alanları kullanılır. Kaynak geçmişi doğrulanmış yayın zamanıyla sağlanır. Anlık değerlemede USDT için bir saat, ECB günlük döviz kuru için dört gün üst sınırdır. Tarihsel özsermaye yalnızca ortak kayıt zamanlarından ve o tarihte bilinen kurlardan hesaplanır.
- `public_fx = true` genel Frankfurter ve Kraken bağlantılarını etkinleştirir. `public_binance = true` doğrulanmış Binance BTCUSDT mark ve kapalı 15 dakika mumlarını isteğe bağlı açar. Yerel, onaylı export dosyaları varsa onlara öncelik verilir.
- `shared_lock` etkin kilit dosyasının mutlak yoludur. Panel dosya varlığını ve son değiştirilme zamanını okur. Kilit sahipliği ve bekleyen görevler için Akademi’nin kendi rapor kaydı gerekir.
- Motor export’larında `automation`, `strategies`, `last_trade_at` ve `account` alanları kaynak motordan gelir. Dönem PnL’leri dört motorda aynı UTC dönem sınırlarını ve aynı gerçekleşme tanımını kullanmalıdır. Kurla dönüştürülmüş anlık yerel PnL ile tarihsel USD özsermaye serisi ayrı sunulur.
- Gizli değerler ve ham loglar export sözleşmesine eklenmemelidir. Manuel paper kontrolü için doğrulanmış yerel rotalar gerekli olduğundan bu aday yeni bir emir kontrolü sunmaz.

## Üretim kabulü

**Bekliyor.** Windows VPS erişimi, kaynak üreticiler ve aktif şemalar doğrulanmadı. PowerShell 7.4 ayrıştırıcısı 11 betiğin sözdizimini doğruladı. Kurulum, gerçek görev geçişi, Tailscale, gerçek servis durumları, disk/RAM arşiv yükü ve otomatik geri dönüş bu görevde çalıştırılmadı. V7 panelleri Akademi, BIST, NASDAQ ve KAISER için uydurma üretim şemaları kullanmaz. Etkin risk limitleri, pozisyon sayıları, modeller ve quote tazeliği yalnızca bağlı kaynakların kanıtı kadar gösterilir.
