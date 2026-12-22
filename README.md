# ALODBEBTC V7 — Navy Control Center

Dört piyasanın Navy kurulumu, veri sözleşmeleri ve kabul durumunu [Türkçe V7 kılavuzunda](README-TR.md) bulabilirsiniz.

## Önceki bağımsız ETRE / BEALOD terminali

Binance USDⓈ-M ve Solana Meme Coin için bağımsız, otomatik paper trading terminali. Panel piyasa taramasını, paper bakiyesini, açık pozisyonları, işlem geçmişini, risk limitlerini ve özsermaye geçmişini gösterir. Piyasa verisi yoksa durum panelde görünür.

## Geliştirme yol haritası

[BEALOD V2.1–V2.5 zorunlu geliştirme planı](ROADMAP.md) veri güvenliğinden bağımsız Akademi’ye kadar beş sürümü kapsar.

## Çalıştırma

Tek komutlu Docker Compose kurulumu, yerel Python ve Windows paketi için [kurulum rehberine](DEPLOYMENT.md) bak. Python 3.12+ ile yerel paper çalışma standart kütüphaneyle başlar. PumpPortal akışı için `requirements.txt` içindeki WebSocket paketi kullanılır.

```sh
python -m venv .venv
.venv/bin/python -m alodbebtc
```

Yerel panel `http://127.0.0.1:3000` adresinde çalışır. Kullanıcı adı `operator`. İlk çalıştırmada parola `var/panel.password` dosyasına yazılır. Otomatik taramalar başlatıldığında devreye girer. Simülatörün çalışma zamanı yapılandırması `settings.toml`, bağımsız defteri `var/alodbebtc.sqlite3` dosyasıdır. Bir motorun `paused` değeri `true` yapılırsa yeniden başlatmanın ardından yeni girişler durur ve veri bulunan açık pozisyonların otomatik çıkışları devam eder. Başlangıç sermayesi yalnızca yeni hesap oluşturulurken uygulanır. Panel ve HTTP API salt okunurdur. Yerel varsayılan adres döngü arayüzüdür. Paneli ağdan açan kurulumlarda ağ geçidi erişimi sınırlandırmalıdır.

```sh
python -m unittest discover -s tests -v
node --check alodbebtc/web/app.js
```

## Motorlar

| Motor | Piyasa verisi | Otomasyon |
| --- | --- | --- |
| ETRE | Binance USDⓈ-M genel kitap kotasyonu ve kapanmış saatlik mumlar | Orijinal ETRE trend oyu 7, 14 ve 30 günlük karşılaştırma yapar. UTC gün başındaki mumlarla long, short veya nötr yön verir. Kitap alış ve satış fiyatları paper dolumda kullanılır. |
| BEALOD V2.1 | DEX Screener, GeckoTerminal, Solana RPC | Hacim, likidite, alış oranı ve beş dakikalık fiyat hareketi birlikte değerlendirilir. Kâr alma, zarar durdurma ve süre sınırı paper çıkışını yönetir. Boş `mints` ayarı genel token boost listesinden pump.fun adaylarını alır. |

### BEALOD veri, risk ve strateji kontrolleri

- BEALOD, aday için DEX Screener’daki likiditesi en yüksek havuzu seçer. Açık pozisyon, giriş havuzuna bağlı kalır. Paper fiyatı aynı havuzdaki ve aynı token çiftindeki GeckoTerminal işlemlerinden alınır. Anomali işareti olan işlemler, 120 saniyeden eski işlemler ve 5 USD altındaki işlemler fiyat doğrulamasında kabul edilmez. İki kaynaktaki fiyat farkı %10’u aşarsa paper fiyatı kullanılamaz.
- Yeni giriş için geçerli beş dakikalık istatistikler, yakın zamanda doğrulanmış bir satış ve Solana RPC risk kontrolleri gerekir. Mint veya dondurma yetkisi, metadata dışındaki Token-2022 uzantıları, tek token hesabında %20’den fazla ya da en büyük 10 hesapta toplam %50’den fazla arz yoğunlaşması girişi engeller. Eksik veri veya kaynak hız sınırı da girişi kapatır. Yoğunlaşma hesabı token hesapları üzerindendir. Havuz ve saklama hesapları bu orana dahildir.
- Panel, doğrulanmış fiyatı, kaynak işlem zamanını, DEX gözlemini ve engel gerekçesini gösterir. Geçerli fiyatı veya yeterli likiditesi olmayan açık pozisyonun değerlemesi beklemeye alınır. Simüle çıkış için aynı havuzda doğrulanmış fiyat ve yeterli likidite gerekir.
- Varsayılan risk verisi kaynağı Solana’nın genel RPC’sidir. Gerekirse süreç ortamındaki `ALODBEBTC_SOLANA_RPC_URL` ile bir HTTPS RPC sağlayıcısı kullanılabilir. Rug kontrolleri risk göstergelerine dayanır. Likidite kilidi, cüzdan sahipliği ve swap gerçekleşebilirliği bu veriyle doğrulanmaz. Ücret ve likiditeye bağlı kayma simüle edilir.


ETRE, Binance uyarlamasında ayrı paper teminatı, simüle kaldıraç, komisyon, stop ve yaklaşık likidasyon kullanır. Binance kontrat kademeleri, funding, emir defteri derinliği ve emir miktarı adımları bu sürümde modellenmez. BEALOD hesabı USD, ETRE hesabı USDT cinsindendir. Risk limitleri başlangıç sermayesi üzerinden ayrı hesaplanır. Günlük gerçekleşen zarar limiti UTC gününde yeni girişleri durdurur. Fiyat yoksa o pozisyon için dolum üretilmez, mark güncelliğini yitirdiğinde değerleme gizlenir.

BEALOD V2.2’nin temel karar motoru beş dakikalık momentum, hacim ivmesi, alım baskısı ve havuz yaşını birlikte değerlendirir. Havuz yaşı tokenın zincir üstü yaşı değildir. Kararlar SQLite arşivine yazılır. PumpPortal’ın ücretsiz token oluşturma ve graduation olayları aday keşfine dahil edilir. Pump.fun’dan PumpSwap’a paper havuz geçişi tamamlanmış curve hesabı, kanonik havuz, güncel token kasaları ve yakın satış gözlemi gerektirir. Doğrulama, simüle pozisyon miktarı için rezerv sınırı uygular. Geçiş, varlık kimliğini ve açık pozisyonun maliyetini korur. Panel, reddedilen adayların aynı havuzdaki 15 ve 60 dakika sonraki doğrulanmış fiyat gözlemlerini gösterir. Her hedef için beş dakikalık gözlem penceresi kullanılır. Bu fiyat farkı işlem getirisi olarak kullanılmaz. Bonding curve paneli, Pump.fun program adresinden türetilerek doğrulanan hesabın kalan ham token rezervini ve tamamlanma durumunu gösterir. Bilinmeyen başlangıç rezervinden yüzdelik doluluk üretilmez. Büyük alış ve satışlar havuzun son iki dakikalık doğrulanmış işlemlerinden, işlem imzası başına tek kayıtla sayılır. Aynı slot ve ilk 90 saniye alıcı sayıları gözlemdir. Bu sayılar cüzdan itibarı veya doğrulanmış bundle/sniper tespiti olarak kullanılmaz. V2.2’nin kalan zincir analizi işleri yol haritasındadır.

Paneldeki LONG ve SHORT noktaları gerçek piyasa verisiyle simüle edilmiş paper dolumlarının zaman ve fiyatını gösterir. Haberler CoinDesk ve Decrypt akışlarından okunur. AI görünümünde model geliştirme durumları ve arşiv sayıları gösterilir.

## Kaynaklar

- Bonding curve çözümlemesi Pump.fun’un yayımladığı ve commit’e sabitlenen hesap şemasına dayanır. [Pump.fun IDL](https://github.com/pump-fun/pump-public-docs/blob/e244b35ba70864c029411e81ed1bbd4dee4d2926/idl/pump.json)

- ETRE’nin saf trend oylama fonksiyonları ayrı bir yerel süreçte çalışır. Sabit kaynak commit’i `64403d68fee702d32a6a938fdfa5efd4fe444e5a`, kaynak yolu `etre2/kaldirac/trend.py`. Bu parçanın lisansı [GPL-3.0](etre/COPYING). [ETRE kaynak sürümü](https://github.com/ismailkaraabc/etre-trading-office/tree/64403d68fee702d32a6a938fdfa5efd4fe444e5a)
- BEALOD geliştirilirken DEX verisiyle zenginleştirme, birden fazla sinyali birleştirme ve gerçekçi paper maliyeti yaklaşımları incelendi. [Solana Pump.fun Bot kaynak sürümü](https://github.com/DeeKalshiWay/solana-pumpfun-bot/tree/60cdbbab1aeb1e905b18b5fde9064542a249131a)
- ETRE ve BEALOD arayüzleri, paylaşılan `CyberbotNext-34025a3-Panel.zip` arşivindeki terminal tasarımıyla uyarlandı. Üst piyasa şeridi, sekmeler, izleme listesi, grafik ve paper hesap panelleri ALODBEBTC’nin mevcut veri uçlarını kullanır.
- ALODBE 2.0 teknik referans olarak incelendi. [ALODBE 2.0 teknik referansı](https://github.com/ebbottr-cyber/ALODBE-2.0/tree/7828e60649821496f290a362180605825aaf701dc7aaf97ce52cae66db07a2f2)
