# V7 RAM ve disk raporu

| Bileşen | Uygulama ve kanıt |
| --- | --- |
| FREQAI 6 GiB | Panel, PID ve başlangıç zamanı eşleşirse anlık RSS okur. Üretimdeki 6 GiB korumanın mekanizması ve etkinliği kaynak veya VPS erişimiyle teyit edilecek. Motorun koruması, stratejisi ve süreç yaşam döngüsüne dokunulmadı. |
| Akademi 5 GiB | Windows worker’ına Job Object üzerinden 5 GiB commit sınırı uygulanır. Linux worker’da adres alanı sınırı kullanılır. Üst süreç worker ve alt süreç RSS toplamını izler. Windows çalışma testi bekliyor. |
| Sistem %85 | İş öncesinde sistem RAM yüzdesi kontrol edilir. Eğitim sırasında 250 ms aralıkla RAM ve FREQAI kanıtı yeniden kontrol edilir. FREQAI güvenli durumu bilinmiyorsa yeni ağır iş bekler. VPS’teki FREQAI zamanlayıcısı, mevcut görev kaynağıyla ayrıca doğrulanmalıdır. |
| Sıralama | Mevcut Akademi araştırma kökünde tek eğitim kilidi ve tek worker vardır. BLAS ve model eğitim iş parçacıkları sınırlandırılır. Betik kendi kendine yeniden başlatma planlamaz. Yarım kalan bir oturumda eğitim kilidi güvenli tarafta kalır. |
| Veri ve disk | 48 MiB, 40.000 satır giriş sınırı. Piyasa başına 24 sürüm sınırına veya 1 GiB serbest alan eşiğine ulaşınca yeni eğitim bekler. Sürüm dosyaları otomatik silinmez. Versiyon ve dosya büyümesi yalnızca V7 araştırma kökünde yönetilir. |
| Panel | Piyasa başına tek eşzamanlı okuma ve 10 saniye önbellek. Snapshot 1 MiB ile sınırlı. FREQAI SQLite sorguları 150 ms kilit bekleme, 250 ms SQLite yürütme bütçesi ve sınırlı sonuç kullanır. Legacy özsermaye görünümü son 48 saatle sınırlıdır. |
| VPS kaynak denetimi | `verify.ps1 -Inventory` Python, Node ve Freqtrade çalışma setini ve port 3000’i listeler. Gereksiz süreç, uzun süreli sızıntı, mevcut log/model disk büyümesi ve toplam bellek basıncı VPS’te ölçülmedi. |
