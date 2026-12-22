# ALODBEBTC V7 — Navy Control Center

Navy, port 3000’deki mevcut Python paneline dört piyasa görünümü ve Merkezi AI Akademi V5 ekler. Harici motorlar kendi görevlerinde çalışır. ETRE ve BEALOD ekranlarına **ETRE / BEALOD Arşivi** üzerinden ulaşılır.

## Belgeler

- [Quant V1 entegrasyonu ve Windows paketi](QUANT-V1.md)
- [Quant bağımlılık incelemesi](QUANT-DEPENDENCIES.md)
- [Quant test ve performans raporu](QUANT-TEST-REPORT.md)
- [Değişiklikler ve API](CHANGELOG.md)
- [Test raporu](TEST-REPORT.md)
- [VPS dağıtım ve kaynak doğrulama raporu](DEPLOYMENT-REPORT.md)
- [Mevcut V7 kaynak sözleşmesi](deploy/v7/README.md)

## Windows Server 2022

ZIP dosyasını ayıklayın ve yönetici PowerShell oturumunda `ALODBEBTC` dizinini açın. Paket içeriğinin SHA-256 özetleri `SHA256SUMS.txt` dosyasındadır. VPS kaynak eşlemelerini ve etkin panel sürümünü [dağıtım raporundaki](DEPLOYMENT-REPORT.md) adımlarla doğrulayın.

| İşlem | Komut |
| --- | --- |
| Salt okunur görev ve süreç envanteri | `powershell.exe -NoProfile -File .\VERIFY.ps1 -Inventory` |
| Etkin sürüm ve panel doğrulaması | `powershell.exe -NoProfile -File .\VERIFY.ps1` |
| Staging, yedekleme ve onaylı uygulama | `powershell.exe -NoProfile -File .\INSTALL.ps1 -Apply` |
| Tekrar çalıştırma / güncelleme | `powershell.exe -NoProfile -File .\UPDATE.ps1 -Apply` |
| Uygulama sürümünü geri alma | `powershell.exe -NoProfile -File .\ROLLBACK.ps1` |

Kurulum betiği etkin release ve görev eylemiyle eşleşme ister. Başarılı ön kontrolden sonra aynı panel görevini aynı porta geçirir. Geri dönüş kaynak sürümünü değiştirir ve güncel işlem defterlerini yerinde bırakır. Paket canlı VPS’de çalıştırılmadığından kurulum kabulü VPS operatörüne aittir.

## Geliştirme

Python 3.12 ve mevcut Windows dağıtım ortamında pinlenen psutil kullanılır. İzleme modu `--v7-sources` ile etkinleşir ve mevcut uyumlu ETRE/BEALOD defterini salt okunur açar. Parametre verilmediğinde veri dizinindeki `v7-sources.toml` varsa izleme modu etkinleşir. Eski bağımsız simülatörün varsayılan çalıştırma davranışı korunur.

```sh
python3 -m compileall -q alodbebtc tests scripts
node --check alodbebtc/web/navy.mjs
python3 -m unittest discover -s tests -v
V7_BROWSER=1 python3 -m unittest discover -s tests -v
```
