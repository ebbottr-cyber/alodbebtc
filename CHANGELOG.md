# ALODBEBTC V7 — Navy Control Center

## Navy sürümü

- Türkçe kontrol merkezi, dört piyasa motoru kartı, mobil alt navigasyon, Akademi akışı ve mevcut paper arşivine erişim eklendi.
- Motor çalışması, veri tazeliği, anlık portföy, model dosyası kapsamı ve doğrulama sonucu bağımsız kanıtlarla gösterilir.
- USD portföyü dört güncel kaynak ve geçerli kurlar gerektirir. Nakit, kullanılabilir sermaye, teminat ve özsermaye ayrı alanlardır. Kayıtlı ortak zamanlarda özgün geçmiş kur kullanılır.
- Genel Frankfurter/ECB, Kraken ve Binance USDⓈ-M veri bağlantıları isteğe bağlıdır. Üretim kur kaydı ve piyasa raporu dosyaları önceliklidir.
- Akademi, eğitim, öğrenme, optimizasyon, backtest ve veri kapsamı ekranları doğrulanmış rapor kayıtlarını okur. Yeni otomatik eğitim veya model terfi görevi başlatılmaz.
- Risk hedefi ve kaynağın etkin pozisyon limiti ayrı gösterilir. BIST ve NASDAQ için önceki V7 test sözleşmesindeki 10 değeri korunurken Navy’nin hedef karşılaştırması 20 kullanır.
- Ayrı bildirim günlüğü, CSV/JSON dönem raporları, Windows görev envanteri ve kaynak ölçümleri eklendi.
- Kurulum ve geri dönüş sarmalayıcıları, önceki kaynak sürümü doğrulaması, staging ve online SQLite yedekleri eklendi.

## Eklenen API yolları

Tüm yollar `/api/v7/` önekiyle ve mevcut panel kimlik doğrulamasıyla kullanılabilir.

| Alan | Yollar |
| --- | --- |
| Ana ekran | `overview`, `portfolio`, `markets` |
| Piyasalar | `markets/freqai`, `markets/kaiser`, `markets/bist`, `markets/nasdaq` |
| Paper defterleri | `positions`, `trades` |
| Akademi | `academy`, `models`, `training`, `learning`, `optimization`, `backtests`, `data` |
| Operasyon | `risk`, `system`, `services`, `events`, `reports` |

`positions` ve `trades` uçları `market`, `q`, `side`, `strategy`, `pnl`, `days`, `page` ve `limit` kabul eder. Sayfalama kaynak anlık görüntüsünün kayıt örneklemi üzerindedir. `reports?days=1|7|30&format=csv|json` indirilebilir dosya verir. Mevcut API yolları ve Basic Auth akışı korunur.

## Değişiklik alanları

- HTTP ve veri adaptörleri `alodbebtc/__main__.py`, `alodbebtc/v7.py` ve `alodbebtc/navy*.py`.
- Türkçe arayüz ve PWA `alodbebtc/web/navy.html`, `navy.css`, `navy.mjs` ve `manifest.webmanifest`.
- Dağıtım `deploy/v7/`, `scripts/package_v7.py`, `scripts/v7_deploy.py` ve paket kökündeki PowerShell girişleri.
- Testler `tests/test_navy.py` ve eski arayüzü arşiv rotasında doğrulayan `tests/test_v7_browser.py`.
