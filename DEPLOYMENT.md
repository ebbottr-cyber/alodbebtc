# ALODBEBTC paper kurulumu

## Docker Compose

Bu dağıtım 127.0.0.1 üzerinde 3000 portunu açar. Sunucunun yeniden açılışından sonra konteyner yeniden başlar. Veri, şifre ve arşiv Compose projesinin kendi `paper-data` volume’ündedir.

```sh
docker compose up -d --build --wait
docker compose ps
```

Panel `http://127.0.0.1:3000` adresinde çalışır. Kullanıcı adı `operator`. İlk çalıştırmada üretilen parolayı yalnızca güvenilir yerel konsoldan oku.

```sh
docker compose exec terminal cat /app/var/panel.password
```

Port değiştirmek için `ALODBEBTC_BIND_PORT`, Solana RPC sağlayıcısı için `ALODBEBTC_SOLANA_RPC_URL` kullanılır. Varsayılan risk ayarları `settings.toml` içindedir. Ayar değişikliğinden sonra `docker compose up -d --build --wait` ile aynı volume üzerinde yeniden kur. Sağlık ucu `/api/health` yalnızca sürecin erişilebilirliğini bildirir. Piyasa veri durumunu panelden, hesap mutabakatını kimlik doğrulamalı `/api/reconcile` üzerinden kontrol et.

Veri yedeğini SQLite online backup ile al. Aşağıdaki komutlar yalnızca bu uygulamanın konteyneri ve veri volume’ü üzerinde çalışır.

```sh
docker compose exec terminal python -m alodbebtc --backup /app/var/backup.sqlite3
docker compose cp terminal:/app/var/backup.sqlite3 ./alodbebtc-backup.sqlite3
```

## Python ile yerel çalışma

Python 3.12+ ve depo kaynakları gerekir. Temel REST çalışması Python standart kütüphanesini kullanır. PumpPortal keşfi için `python -m pip install --only-binary=:all: --require-hashes -r requirements.txt` komutuyla WebSocket bağımlılığını kur.

```sh
python -m alodbebtc --check
python -m alodbebtc --data-dir var
```

Kullanıcı adı `operator`. Yerel parola `var/panel.password` dosyasındadır. Varsayılan adres `http://127.0.0.1:3000`. `--data-dir` ve `--port` ile ayrı bir kurulum seçilebilir. Aynı veri dizinini tek çalışan süreç kullanır.

## Windows Server 2022 paketi

Paketi depo kökünden üret. Paketleyici doğrulanmış WebSocket wheel dosyasını pakete ekler. Windows tarafındaki yükleyici bu bağımlılığı ağ bağlantısı kullanmadan uygulamanın sürüm dizinine kurar.

```sh
python scripts/package_windows.py dist/ALODBEBTC-Windows.zip
```

Windows’ta ZIP’i ayıkla. Yönetici PowerShell oturumunda, tüm kullanıcıların çalıştırabildiği Python 3.12+ kurulumunun yolunu ver. Zamanlanmış görev açılışta **Local Service** hesabıyla çalışır ve sadece ALODBEBTC sürecini yönetir.

```powershell
.\deploy\windows\Manage-ALODBEBTC.ps1 -Action Install -Python 'C:\Program Files\Python312\python.exe'
.\deploy\windows\Manage-ALODBEBTC.ps1 -Action Update
.\deploy\windows\Manage-ALODBEBTC.ps1 -Action Rollback
```

Güncelleme için yeni ZIP’teki betiği çalıştır. Yükleyici kendi görevini durdurur, SQLite yedeği alır, yeni sürümü ayrı klasöre kopyalar ve mutabakat uç noktasını kontrol eder. Geri alma, önceki uygulamanın mevcut veritabanı şemasını okuyabildiğini doğrular. Şema uyumsuzsa mevcut defter korunur. Eski sürüm gerektiğinde, güncelleme öncesi yedeğin bir kopyasını ayrı bir veri dizininde ve ayrı portta aç. Kurulum durumu `%ProgramData%\ALODBEBTC\installation.json`, parola `state\panel.password`, uygulama günlüğü `state\terminal.log` içindedir.

## Tailscale

Uygulamayı loopback üzerinde tut. Cihaz tailnet’e alındıktan ve yöneticinin erişim politikası tanımlandıktan sonra ayrı HTTPS listener için önce `tailscale serve status` ile mevcut rotaları kontrol et. Boş bir HTTPS portunda örnek komut `tailscale serve --bg --https=8443 http://127.0.0.1:3000`. Panel parolası geçerliliğini korur. Tailscale Funnel ile herkese açık erişim bu kurulumun dışındadır.
