# BEALOD zorunlu geliştirme yol haritası

Aşağıdaki beş sürüm ALODBEBTC’nin zorunlu geliştirme kapsamındadır. Sıra V2.1’den V2.5’e ilerler. Tüm işlem yürütme otomatik paper trading ile sınırlıdır.

- [x] **BEALOD V2.1 — Veri ve güvenlik.** Eksik, geçersiz ve güncelliğini yitirmiş verileri tespit et. Paper işlemlerde doğrulanmış fiyatları kullan. Rug pull riskini tespit eden kontroller geliştir ve risk doğrulanamadığında yeni girişi engelle.
- [ ] **BEALOD V2.2 — Strateji motoru.** Momentum, hacim ve alım baskısını coin yaşam döngüsü analiziyle birleştir. Strateji kararlarının gerekçesini kaydet.
- [ ] **BEALOD V2.3 — LightGBM.** Yeterli etiketlenmiş veri toplandıktan sonra, tanımlı paper işlem sonucunun başarı olasılığını tahmin eden bir LightGBM modeli geliştir ve ileri tarihli ayrı verilerde değerlendir.
- [ ] **BEALOD V2.4 — River Online ML.** Modeli yeni piyasa verileriyle sürekli güncelle. Sonuç etiketi ortaya çıktığında öğrenmeyi sürdür ve model performansını zaman içinde izle.
- [ ] **BEALOD V2.5 — Bağımsız Akademi.** Strateji karşılaştırması, eğitim, backtest ve shadow trading işlevlerini ALODBEBTC içinde geliştir. Shadow sinyallerini ve sonuçlarını otomatik paper işlem defterinden ayrı izle.

Panel, sürümler geliştikçe veri kalitesini, risk kararlarını, strateji gerekçelerini ve Akademi sonuçlarını gösterecek.
