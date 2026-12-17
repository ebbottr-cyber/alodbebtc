# ALODBEBTC geliştirme yol haritası

Çalışma ayrı geliştirme dalında yürür. Bir sonraki aşama, mevcut aşamanın kabul testleri tamamlandıktan sonra başlar. ALODBEBTC yalnızca gerçek veriyle otomatik paper trading yapar.

## Aşama 1 — Altyapı ve güvenlik

- [x] Kaynak zamanı, fiyat tutarlılığı, stale veri kontrolü, fail-closed giriş ve geçerli fiyatla paper çıkış.
- [x] Veri kaynaklarında yeniden bağlantı, HTTP hız sınırı ve geçici hatalarda bekleme.
- [x] Kalıcı fiyat ve karar arşivi, SQLite WAL, sürümlü migration, tek süreç kilidi, tekrar eden dolumları engelleme ve restart recovery.
- [x] Paper hesaplarında nakit, teminat, ücret ve gerçekleşen PnL mutabakatı.
- [x] Kimlik doğrulamalı panel, loopback varsayılanı ve otomatik paper Compose kurulumu.
- [x] Windows Server 2022 üzerinde kurulum, güncelleme, yeniden başlatma ve geri alma kabul testi.

## Aşama 2 — BEALOD V2.2

- [x] V2.1 veri ve güvenlik temeli, mint/dondurma yetkisi, yoğunlaşma, yakın satış, güncel fiyat ve likidite kontrolü.
- [x] Momentumu, hacim ivmesini, alım baskısını ve havuz yaşam evresini birleştiren açıklanabilir strateji, karar arşivi ve panel görünümü.
- [x] PumpPortal WebSocket ile token keşfi, ilk bonding curve adresi ve graduation olayı arşivi.
- [x] Onaylı Solana RPC hesabından bonding curve rezervleri ve tamamlanma durumu.
- [ ] Bağımsız kaynaklarla ve tarihsel başlangıç rezervleriyle doluluk yüzdesinin doğrulanması.
- [x] Creator adresinin gözlemlenen token oluşturma ve graduation geçmişi.
- [x] İmza bazında tekilleştirilmiş büyük alış/satış ve cüzdan gözlemleri, aynı-slot alıcı kümeleri ve ilk 90 saniye alıcı sayımı.
- [ ] Doğrulanmış creator değerlendirmesi, geçmiş performansa dayalı smart money sınıflandırması ve zincir verisiyle bundle/sniper/rug doğrulaması.
- [x] Örneklenen büyük token hesaplarının aynı zincir üstü sahibi altında birleştirilmesi ve yoğunlaşma kapısı.
- [ ] Tam mint sahiplik dağılımı ve tüm DEX türlerinde pozisyon boyutuna göre gerçekleşebilirlik kabulü. Kanonik PumpSwap için güncel kasa rezervi sınırı uygulanır.
- [x] Reddedilen adaylar için doğrulanmış aynı-havuz fiyatlarıyla 15 ve 60 dakikalık karşı olgu takibi.
- [x] Risk kapılarını koruyan açıklanabilir signal fusion puanı. Momentum, hacim ivmesi, alım baskısı ve likidite bileşenleri karar arşivinde tutulur.
- [x] Kanonik PumpSwap geçişi için tamamlanmış curve, zincir üstü kasa rezervi, güncel satış ve paper maliyet kimliği kontrolleri.
- [x] Olgun ve taşınmış adayların keşif sırası, fiyat doğrulama kotası önceliği ve panelde paper defteri giriş sonucu.
- [ ] Mevcut risk eşikleriyle canlı BEALOD paper açılışı, kapanışı ve mutabakatı. Genel Solana RPC’nin `getTokenLargestAccounts` metodu kota hatası verdi. Kabul için bu metodu destekleyen bir RPC ve tüm kontrolleri geçen canlı aday gerekir.
- [ ] Canlı BEALOD paper pozisyonunun gerçek bir graduation boyunca izlenerek geçiş ve mutabakatın kabulü.

## Aşama 3 — ETRE Binance USDⓈ-M

- [x] Orijinal ETRE trend kuralı, kapanmış saatlik mumlar ve genel kitap verisiyle long, short ve neutral kararları.
- [ ] Dinamik kontrollü USDⓈ-M evreni, WebSocket, OHLCV, funding, open interest ve derinlik akışı.
- [ ] 5m, 15m, 1h, 4h ve 1d trend, momentum, volatilite ve piyasa rejimi katmanları.
- [ ] Spread, kayma, funding, komisyon, gecikme, miktar adımı ve borsaya özgü likidasyon modelinin birlikte doğrulanması.
- [ ] Yeni kurallar için shadow mod ve sonuç karşılaştırması.

## Aşama 4 — Yapay zekâ sistemi

- [ ] **V2.3 LightGBM** yeterli etiketli gerçek veri toplandıktan sonra başarı olasılığı modeli.
- [ ] **V2.4 River** yeni piyasa verileri ve sonuç etiketleriyle online öğrenme.
- [ ] Optuna ile parametre optimizasyonu, SHAP ile açıklanabilirlik, feature store ve label pipeline.
- [ ] Veri sızıntısı ve overfitting kontrolleri, zaman sıralı eğitim/validation ve ayrı holdout.
- [ ] Concept drift, champion–challenger, model kayıt ve sürüm yönetimi, rollback.
- [x] Panelde model ve Akademi durumunu mevcut veri ve teslimat bilgisiyle gösterme.

## Aşama 5 — V2.5 Bağımsız Merkezi Akademi

- [ ] Kaynak limitli Qlib ve VectorBT entegrasyonları.
- [ ] Strateji karşılaştırması, eğitim, backtest, walk-forward, shadow ve paper sonuçları.
- [ ] Net PnL, profit factor, Sharpe, Sortino, maximum drawdown ve örneklem yeterliliği.
- [ ] Başarılı ve başarısız paper işlemlerin analizi, otomatik araştırma ve raporlama.
- [ ] Risk limitlerinin otomatik gevşetilmesini ve doğrulanmamış modellerin aktive edilmesini önleyen kabul kontrolleri.

## Aşama 6 — ALODBEBTC Terminal V5

- [x] Türkçe ve mobil uyumlu BEALOD ve ETRE görünümleri, fiyat grafiği, paper LONG/SHORT işaretleri, haber akışı ve model durum görünümü.
- [x] Paylaşılan Cyberbot Next arşivinden ETRE ve BEALOD için terminal düzeni, ortak piyasa şeridi ve mobil izleme listesi uyarlaması.
- [ ] Terminal menülerinin tamamı: Ana Sayfa, Binance Futures, BEALOD Solana, Piyasa Tarayıcı, Paper Portföy, İşlem Geçmişi, AI Modelleri, Merkezi Akademi, Backtest, Risk Merkezi, Haberler, Sistem Sağlığı, Ayarlar.
- [ ] Mobil PWA, Windows Server 2022, bağımsız servis ve güvenli Tailscale kabulü. Terminalin tüm verisi kaynak veya veritabanı durumuna bağlanır.

[Kabul sonuçları](ACCEPTANCE.md) · [Kurulum ve geri alma](DEPLOYMENT.md)
