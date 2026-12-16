# ALODBEBTC — AI Crypto Trading Terminal

Binance USDⓈ-M ve Solana Meme Coin için bağımsız, otomatik paper trading terminali. Panel piyasa taramasını, paper bakiyesini, açık pozisyonları, işlem geçmişini, risk limitlerini ve özsermaye geçmişini gösterir. Piyasa verisi yoksa durum panelde görünür.

## Geliştirme yol haritası

[BEALOD V2.1–V2.5 zorunlu geliştirme planı](ROADMAP.md) veri güvenliğinden bağımsız Akademi’ye kadar beş sürümü kapsar.

## Çalıştırma

Python 3.12+ yeterlidir. Uygulama Python standart kütüphanesini kullanır.

```sh
python -m venv .venv
.venv/bin/python -m alodbebtc
```

Yerel panel `http://127.0.0.1:3000` adresinde çalışır. Otomatik taramalar başlatıldığında devreye girer. Simülatörün çalışma zamanı yapılandırması `settings.toml`, bağımsız defteri `var/alodbebtc.sqlite3` dosyasıdır. Bir motorun `paused` değeri `true` yapılırsa yeniden başlatmanın ardından yeni girişler durur ve veri bulunan açık pozisyonların otomatik çıkışları devam eder. Başlangıç sermayesi yalnızca yeni hesap oluşturulurken uygulanır. Panel ve HTTP API salt okunurdur. Yerel varsayılan adres döngü arayüzüdür. Paneli ağdan açan kurulumlarda ağ geçidi erişimi sınırlandırmalıdır.

```sh
python -m unittest discover -s tests -v
node --check alodbebtc/web/app.js
```

## Motorlar

| Motor | Piyasa verisi | Otomasyon |
| --- | --- | --- |
| ETRE | Binance USDⓈ-M genel kitap kotasyonu ve kapanmış saatlik mumlar | Orijinal ETRE trend oyu 7, 14 ve 30 günlük karşılaştırma yapar. UTC gün başındaki mumlarla long, short veya nötr yön verir. Kitap alış ve satış fiyatları paper dolumda kullanılır. |
| BEALOD | DEX Screener Solana havuzları | Hacim, likidite, alış oranı ve beş dakikalık fiyat hareketi birlikte değerlendirilir. Kâr alma, zarar durdurma ve süre sınırı paper çıkışını yönetir. Boş `mints` ayarı genel token boost listesinden pump.fun adaylarını alır. |

BEALOD, likiditesi en yüksek uygun havuzu seçer ve açık pozisyonları giriş havuzuyla eşler. Ücret ve likiditeye bağlı fiyat kayması modellenir. Mint son eki aday bulma filtresidir. Havuz güvenliği, sahip yoğunluğu, gerçekleşebilir swap ve işlem önceliği doğrulanmaz. DEX gözlem zamanı, kaynağın okunduğu zamandır. Kaynağın kotasyon üretim zamanı bilinmediği için gecikme modeli yaklaşık kalır.

ETRE, Binance uyarlamasında ayrı paper teminatı, simüle kaldıraç, komisyon, stop ve yaklaşık likidasyon kullanır. Binance kontrat kademeleri, funding, emir defteri derinliği ve emir miktarı adımları bu sürümde modellenmez. BEALOD hesabı USD, ETRE hesabı USDT cinsindendir. Risk limitleri başlangıç sermayesi üzerinden ayrı hesaplanır. Günlük gerçekleşen zarar limiti UTC gününde yeni girişleri durdurur. Fiyat yoksa o pozisyon için dolum üretilmez, mark güncelliğini yitirdiğinde değerleme gizlenir.

## Kaynaklar

- ETRE’nin saf trend oylama fonksiyonları ayrı bir yerel süreçte çalışır. Sabit kaynak commit’i `64403d68fee702d32a6a938fdfa5efd4fe444e5a`, kaynak yolu `etre2/kaldirac/trend.py`. Bu parçanın lisansı [GPL-3.0](etre/COPYING). [ETRE kaynak sürümü](https://github.com/ismailkaraabc/etre-trading-office/tree/64403d68fee702d32a6a938fdfa5efd4fe444e5a)
- BEALOD geliştirilirken DEX verisiyle zenginleştirme, birden fazla sinyali birleştirme ve gerçekçi paper maliyeti yaklaşımları incelendi. [Solana Pump.fun Bot kaynak sürümü](https://github.com/DeeKalshiWay/solana-pumpfun-bot/tree/60cdbbab1aeb1e905b18b5fde9064542a249131a)
- ALODBE 2.0 teknik referans olarak incelendi. Cyberbot Next kaynağı doğrulanana kadar bu sürüm geçici bir terminal arayüzü kullanır. [ALODBE 2.0 teknik referansı](https://github.com/ebbottr-cyber/ALODBE-2.0/tree/7828e60649821496f290a362180605825aaf701dc7aaf97ce52cae66db07a2f2)
