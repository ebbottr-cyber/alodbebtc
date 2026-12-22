"""Public, read-only futures prices. No exchange credentials are used."""

from .markets import BINANCE, public_data
from .v7 import age, is_number

SYMBOL = "BTCUSDT"


def binance_futures(clock):
    mark = public_data(f"{BINANCE}/fapi/v1/premiumIndex?symbol={SYMBOL}", timeout=2)
    if mark["symbol"] != SYMBOL:
        raise ValueError("Unexpected Binance mark symbol")
    timestamp = mark["time"] / 1000
    now = clock()
    if age(now, timestamp) is None or not 0 < float(mark["markPrice"]) < float("inf"):
        raise ValueError("Invalid Binance mark")
    rows = [{"asset": SYMBOL, "time": timestamp, "mark": float(mark["markPrice"])}]
    try:
        bars = public_data(f"{BINANCE}/fapi/v1/klines?symbol={SYMBOL}&interval=15m&limit=96", timeout=2)
        for bar in bars[:96]:
            if not is_number(bar[6]) or bar[6] / 1000 > now:
                continue
            values = {key: float(value) for key, value in zip(("open", "high", "low", "close", "volume"), bar[1:6])}
            if all(is_number(value) and value >= 0 for value in values.values()):
                rows.append({"asset": SYMBOL, "time": bar[0] / 1000, **values})
    except (OSError, TypeError, KeyError, IndexError, ValueError):
        pass
    return timestamp, rows, "Binance USDⓈ-M · BTCUSDT"
