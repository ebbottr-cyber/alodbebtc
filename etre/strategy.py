# SPDX-License-Identifier: GPL-3.0-only
# ETRE upstream 64403d68fee702d32a6a938fdfa5efd4fe444e5a, etre2/kaldirac/trend.py.
# Unchanged trend voting functions extracted to remove venue and execution dependencies.
import json
import sys

SAAT_MS = 3_600_000
GUN_MS = 24 * SAAT_MS


BELIRSIZ = "belirsiz"


def yon_hesapla(mumlar: list[dict], son_fiyat: float, gunler: list[int], simdi_ms: int, min_oy: int = 0) -> str | None:
    """Saatlik mumlardan yön: şimdiki fiyat her gün sayısı için o kadar gün önceki kapanışla kıyaslanır, çoğunluk (eşitlikte yok).
    7 Ara: |oy| < min_oy ise BELIRSIZ (pozisyon tutulmaz). None = geçmiş eksik (karar verilmez, eski hedef korunur)."""
    ok = yon_oku(mumlar, son_fiyat, gunler, simdi_ms)
    if ok is None:
        return None                          # geçmiş eksik: bu coin için karar verilmez
    oy = sum(ok)
    if min_oy and abs(oy) < min_oy:
        return BELIRSIZ
    return "long" if oy > 0 else "short" if oy < 0 else None


def yon_oku(mumlar: list[dict], son_fiyat: float, gunler: list[int], simdi_ms: int) -> list[int] | None:
    """8 Ara (kullanıcı: "dönemlere göre okumalar short mu long mu görünsün"): her gün sayısı için +1 (fiyat o günden yukarıda,
    long oyu) / −1 (aşağıda, short oyu) / 0. gunler sırasıyla. None = geçmiş eksik."""
    return oku_kapanis(sorted((int(x["t"]), float(x["c"])) for x in mumlar), son_fiyat, gunler, simdi_ms)


def oku_kapanis(kapanis: list[tuple[int, float]], son_fiyat: float, gunler: list[int], simdi_ms: int) -> list[int] | None:
    """yon_oku'nun sıralı (t, kapanış) listesiyle çalışan hali (11 Ara: anlık okuma her panel isteğinde, bisect ile hızlı)."""
    import bisect
    out = []
    for g in gunler:
        i = bisect.bisect_right(kapanis, (simdi_ms - int(g) * 24 * SAAT_MS, float("inf")))
        if i == 0:
            return None
        ref = kapanis[i - 1][1]
        out.append(1 if son_fiyat > ref else -1 if son_fiyat < ref else 0)
    return out


if __name__ == "__main__":
    request = json.load(sys.stdin)
    result = {
        symbol: yon_hesapla(**observation)
        for symbol, observation in request.items()
    }
    json.dump(result, sys.stdout)
