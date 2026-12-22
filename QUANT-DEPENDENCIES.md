# Quant V1 bağımlılık incelemesi

GitHub repository/release bilgileri, npm dağıtımları ve PyPI Python koşulları Cloud oturumunda kontrol edildi. Paketlenen tarayıcı dosyalarına upstream lisans ve varsa NOTICE dosyaları eşlik eder. GitHub sürümü ile npm veya PyPI sürümü ayrıdır.

| Proje | Lisans ve sürüm | Entegrasyon |
| --- | --- | --- |
| [Binance Public Data](https://github.com/binance/binance-public-data) | GitHub SPDX bilgisi yok, license API 404, master üzerinde veri biçimleri ve checksum belgelenmiş | Upstream kaynak kodu kopyalanmadı. Anahtarsız veri arşivleri direkt alınır. Arşiv dağıtımı ve abonelik hakları ayrıca sağlayıcı koşullarına bağlıdır. |
| [CCXT](https://github.com/ccxt/ccxt) | MIT, 4.5.98, Python ≥3.10 | Win x64 CPython 3.12 wheel ve transitive kilit tek pakette. Salt okunur public metotlar ve HTTPS doğrulaması. |
| [OpenBB](https://github.com/openbq-org/OpenBB) | LICENSE dosyasında Apache-2.0, PyPI 5.0.0, Python ≥3.10 ve <4 | SEC, ECB ve OECD rota imzaları doğrulandı. İsteğe bağlı ayrı araştırma ortamı. |
| [Lightweight Charts](https://github.com/tradingview/lightweight-charts) | Apache-2.0, 5.4.0 | İsteğe bağlı yüklenen mumlar, pozisyon çizgileri, araştırma işaretleri. |
| [KLineChart](https://github.com/klinecharts/KLineChart) | Apache-2.0, v10.1.1 | Mum işlevi mevcut Lightweight Charts üzerinden sunuldu. |
| [ECharts](https://github.com/apache/echarts) | Apache-2.0, 6.1.0 | Korelasyon heatmap, derinlik, tick ve hacim profili. |
| [D3](https://github.com/d3/d3) | ISC, v7.9.2 | Ayrı yükleme gerektirmeyen grafikler mevcut render yüzeyleriyle sunuldu. |
| [Plotly.js](https://github.com/plotly/plotly.js) | MIT, v4.3.1 | Opsiyon sağlayıcısı doğrulanmadığından IV yüzeyi bağlanmadı. |
| [uPlot](https://github.com/leeoniya/uPlot) | MIT, 1.6.32 | Mevcut Navy ve Lightweight Charts zaman serisi görünümü korunur. |
| [3d-force-graph](https://github.com/vasturiano/3d-force-graph) | MIT, npm 1.81.5, Node ≥12 build duyurusu | Yalnızca kullanıcının 3B ağı açma eyleminde yüklenir. |
| [Three.js](https://github.com/mrdoob/three.js) | MIT, r188; 3d-force-graph bağımlılık aralığı ≥0.179, <1 | Dağıtılan 3d-force-graph tarayıcı bundle’ının Three.js uygulaması kullanılır. |
| [Motion](https://github.com/motiondivision/motion) | MIT, npm 15.0.3 | Hafif panel giriş animasyonu; reduced-motion tercihinde yüklenmez. |

Başlangıç sayfası 3B, mum ve heatmap kütüphanelerini yüklemez. Ham Binance ve Solana kaynak verisi ZIP’e eklenmez.
