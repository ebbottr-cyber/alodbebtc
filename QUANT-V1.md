# ALODBEBTC Quant V1

Quant, mevcut beyaz Navy Control Center ve V7 API’lerinin üzerine eklenir. Navy menüsündeki **Quant Araştırma Merkezi** bağlantısı `/quant` sayfasını açar. Aynı HTTP sunucusunu, portu, Basic Auth akışını, PWA’yı ve Ubuntu/Windows uyumlu Python giriş noktasını kullanır.

## Tek Windows paketi

`ALODBEBTC-QUANT-V1-COMPLETE.zip` aday paketinde `INSTALL.ps1`, `UPDATE.ps1`, `VERIFY.ps1`, `ROLLBACK.ps1`, sabit sürümlü Python 3.12 x64 CCXT ve psutil wheel dosyaları, hazır grafik varlıkları ve `SHA256SUMS.txt` bulunur. Grafikler için VPS’de npm çalıştırılması gerekmez. Node.js 24 yalnızca bu çalışmadaki üretim ve sözdizimi kontrollerinde kullanıldı.

VPS’nin önceki ön kontrolü **etkin kaynak tabanının farklı olduğunu** bildirdi. O VPS için izinli kaynak eşlemesi ve etkin sürüm uyarlaması bekliyor. Kaynak toplama betiği kullanıcı oturumunda ZIP üretmişti. Bu çalışma ortamına aktarılan bir VPS kaynak arşivi bulunmadı. Etkin panelin `__main__.py`, `freqai_panel.py`, `ai_center.py`, `academy.py` ve `execution.py` dosyaları uyarlama için gereklidir. Salt okunur üretim veri sözleşmeleri, doğrulanmış manuel paper rotası ve Academy model kayıt şeması da üretim kabulünün girdileridir.

Doğrulanmış tabanda, yönetici PowerShell ile ayıklanan `ALODBEBTC` dizininden:

| İşlem | Komut |
| --- | --- |
| Ön kontrol | `powershell.exe -NoProfile -File .\VERIFY.ps1` |
| Onaylı kurulum | `powershell.exe -NoProfile -File .\INSTALL.ps1 -Apply` |
| Onaylı güncelleme | `powershell.exe -NoProfile -File .\UPDATE.ps1 -Apply` |
| Doğrulama | `powershell.exe -NoProfile -File .\VERIFY.ps1` |
| Geri dönüş | `powershell.exe -NoProfile -File .\ROLLBACK.ps1` |

Kurulum, etkin kaynak ağacı ve görev eylemini doğrular; %85 RAM eşiği ve disk kontrolünün ardından staging, kaynak ve görev yedekleri ile online SQLite kopyaları alır. Sadece panel görevini değiştirir. Quant işlemlerini veya eğitim işlerini zamanlayıcıya kaydetmez. Eski uygulama ve güncel defterler geri dönüş için ayrı kaldığından geri dönüş yeni işlemleri eski veritabanıyla ezmez. Bilinen Navy sürümünden güncellemede Quant kendi dağıtım günlüğünü kullanır. `Release differs from verified base` sonucu üretim geçişini durdurur.

## Kaynak yapılandırması

`deploy/quant-sources.example.toml` içindeki ilgili ayarları mevcut `state\v7-sources.toml` dosyasına ekleyin. Canlı yapılandırma paketle birlikte yazılmaz. Altılı görünüm ETRE, BEALOD, BIST, NASDAQ, NYSE ve XETRA hesaplarını ayrı gösterir. FREQAI ve KAISER mevcut Navy API’lerinde korunur. EUR dâhil ortak USD portföyü altı taze özsermaye kaydı ve dört geçerli para birimi kanıtı ister. Yerel FX dosyası veya isteğe bağlı genel EUR/TRY ve USDT sağlayıcıları kullanılır.

- `quant.bars.<piyasa>` JSON exportu `kind: "quant_bars"`, `mode: "paper"`, `live_orders: false`, `market`, `asset`, `currency`, `observed_at`, `interval_seconds` ve en fazla 720 `rows` içerir. Satır sırası UTC Unix saniyesi, open, high, low, close, volume. Henüz kapanmamış mumlar ve çelişkili çiftler çıkartılır.
- `quant.engines.nyse` ve `quant.engines.xetra` mevcut V7 snapshot/heartbeat sözleşmesini kullanır. Üretim motoru ve şeması doğrulanıncaya kadar ekran durumları N/A olur.
- `quant.whales` exportu `kind: "solana_transfers"`, paper bayrakları, `observed_at`, `mint`, `holders` içindeki `wallet/token_balance` ve `transfers` içindeki `id/from/to/quantity/at` alanlarını taşır. Bir transfer satır kimliği tekilleştirilir. Ağın bağlantı kümeleri gözlenebilir ilişkiyi gösterir. Cüzdanın kimliği veya şüpheli faaliyet hakkında hüküm oluşturulmaz.
- Order book, ticker, funding ve açık ilgi için CCXT seçimi yerel yapılandırmadan gelir. Sadece Kraken, Coinbase ve Binance USD-M izinlidir. CCXT istemcisi anahtar almaz; kitap ve ticker sonuçları sınırlıdır. Rate limit ve retry bilgileri saklanır. Sağlayıcılar gecikebilir, erişim bölgeye ve hizmet limitlerine bağlıdır.
- OpenBB, mevcut araştırma Python ortamında veya ayrı bir sanal ortamda isteğe bağlıdır. SEC/ECB/OECD servis erişimi ve sağlayıcı koşulları geçerlidir. Yalnızca açıkça çalıştırılan araştırma komutu export üretir. Hisse finansalları, makro, takvim ve dış kaynaktan sağlanan sektör satırları panelde okunur. İçerik abonelik izinleri otomatik verilmez.

## Araştırma görevleri

```powershell
C:\Python312\python.exe -m alodbebtc.quant_data C:\ProgramData\ALODBEBTC\state\quant-research.sqlite3 BTCUSDT 2024-01-03 --kind klines
C:\Python312\python.exe -m alodbebtc.quant_features C:\ProgramData\ALODBEBTC\state\quant-research.sqlite3 C:\Research\btc-academy.csv BTCUSDT
C:\Research\venv\Scripts\python.exe -m alodbebtc.quant_openbb C:\Research\openbb-calendar.json calendar
```

Binance importu tek çağrıda en fazla 31 günlük arşiv seçer. Eksik günler ayrı seçilerek tamamlanır; checksum, tek CSV üyesi, tarih sınırları, OHLCV ve çift tutarlılığı doğrulanır. `--kind trades` ve `--kind aggTrades` ayrı kayıt türleridir. Büyük arşivler boyut veya satır sınırında durur. Tarayıcı arşiv indirme veya veritabanı yazma komutu çalıştırmaz.

Akademi CSV üreticisi Binance USD-M dakika verisinden tam 15 dakikalık mumlar oluşturur, eksik zaman aralıklarını geçersiz sayar ve olgunlaşmış ileri dönem getiri etiketlerini ayrı kaydeder. Örnekler mevcut V7 araştırma sözleşmesiyle okunur. Mevcut Akademi bütçesi, purge, holdout ve model terfi durumu korunur. Quant walk-forward araştırması dönüşümlere yalnız önceki kapanıştan karar verir, bir mum embargo uygular ve komisyon/kaymayı hesaba katar.

## Durum

| Durum | Kapsam |
| --- | --- |
| Tamamlandı | Altı motor görünümü ve doğrulanmış kurla birleştirme, geçmiş Binance importu, CCXT genel piyasa adaptörü, OpenBB exportu, RSI/MACD/EMA/ATR/VWAP, momentum/trend/rejim/volatilite, korelasyon, anomali, yaklaşık hacim profili, derinlik/kaynaklı tick ve emir akışı, yürüyen test, ayrı SHADOW ağ gösterimi, mevcut Akademi model raporları ve Türkçe kayıt sorguları. |
| Kaynağa bağlı | NYSE ve XETRA üretim motorları, BEALOD transfer exportu, gerçek VPS portföy defterleri ve Akademi model registry. | 
| Bekliyor | Manuel PAPER yazma yolu, yeni model eğitim zamanlaması ve otomatik raporlama, opsiyon IV yüzeyi, tarihsel likidite heatmap, teyitli sektör benchmark serileri, üretim model drift ve Champion/Challenger sürecinin ölçümü. |
| Akademi koruması | Model kayıtları ve eğitim raporları salt okunur. Türkçe Analyst desteklenen soruları gerçek kayıt türlerine eşler. Yerel LLM’ye serbest araç ya da emir yetkisi verilmez. |
