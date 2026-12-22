"""Timestamped USD conversion rates from public sources or a verified local export."""

from datetime import date, datetime, time, timezone
from time import time as epoch

from .markets import public_data
from .v7 import age, is_number, load_json

MAX_AGE = {"TRY": 96 * 3600, "EUR": 96 * 3600, "USDT": 3600}


def frankfurter(currencies):
    query = ",".join(currencies)
    quote = public_data(f"https://api.frankfurter.dev/v1/latest?base=USD&symbols={query}", timeout=2)
    if quote["base"] != "USD" or quote["amount"] != 1:
        raise ValueError("FX denomination invalid")
    day = datetime.combine(date.fromisoformat(quote["date"]), time(), tzinfo=timezone.utc)
    return {unit: [{"at": day.timestamp(), "usd_per_unit": 1 / float(quote["rates"][unit]),
                    "source": "Frankfurter · ECB"}]
            for unit in currencies if quote["rates"].get(unit, 0) > 0}


def public_try():
    return frankfurter(("TRY",))["TRY"]


def public_usdt():
    quote = public_data("https://api.kraken.com/0/public/OHLC?pair=USDTUSD&interval=5", timeout=2)
    if quote["error"]:
        raise ValueError("Kraken FX unavailable")
    series = [rows for key, rows in quote["result"].items() if key != "last"]
    if len(series) != 1:
        raise ValueError("Unexpected Kraken denomination")
    return [{"at": row[0] + 300, "usd_per_unit": float(row[4]), "source": "Kraken · USDT/USD"}
            for row in series[0][:-1] if row[7] > 0]


def series(config):
    if path := config.get("fx"):
        raw = load_json(path)
        if raw.get("base") != "USD":
            raise ValueError("Invalid FX base")
        return {currency: raw.get("rates", {}).get(currency, []) for currency in MAX_AGE}
    result = {}
    if config.get("public_fx") is True:
        try:
            result.update(frankfurter(("TRY", "EUR")))
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            result["USDT"] = public_usdt()
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            pass
    return result


def normalized(data, now=epoch):
    observed = now()
    result = {}
    for currency in MAX_AGE:
        rows = data.get(currency)
        if not isinstance(rows, list) or len(rows) > 1000:
            continue
        samples = {}
        for row in rows:
            if (isinstance(row, dict) and age(observed, row.get("at")) is not None
                    and is_number(row.get("usd_per_unit")) and row["usd_per_unit"] > 0
                    and isinstance(row.get("source"), str) and row["source"].strip()):
                samples[row["at"]] = {**{key: row[key] for key in ("at", "usd_per_unit")},
                                      "source": row["source"][:80]}
        result[currency] = [samples[key] for key in sorted(samples)]
    return result


def rate_at(series, currency, stamp):
    if currency == "USD":
        return {"usd_per_unit": 1, "source": "USD", "at": None, "age_seconds": 0}
    for rate in reversed(series.get(currency, ())):
        if rate["at"] <= stamp:
            elapsed = stamp - rate["at"]
            if elapsed <= MAX_AGE[currency]:
                return {**rate, "age_seconds": elapsed}
            break
    return None
