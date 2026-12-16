from dataclasses import dataclass
from decimal import Decimal
from time import time

D = Decimal
VERSION = "BEALOD V2.2"


@dataclass(frozen=True)
class PoolContext:
    created_at: int | None = None
    hourly_volume: Decimal | None = None
    hourly_change: Decimal | None = None
    trades: int | None = None


@dataclass(frozen=True)
class Decision:
    phase: str
    reason: str
    eligible: bool = False
    volume_multiple: Decimal | None = None
    pool_age_minutes: int | None = None

    @property
    def rule(self):
        return f"{VERSION} · {self.phase} · {self.reason}"


def evaluate(quote, context, limits, now=None):
    now = int(time()) if now is None else now
    if context.created_at is None or not 0 <= context.created_at <= now:
        return Decision("Bilinmiyor", "Havuz açılış zamanı doğrulanamadı")

    age = (now - context.created_at) // 60
    if age < 15:
        return Decision("Açılış", "İlk 15 dakika gözlem", pool_age_minutes=age)
    phase = "Erken" if age < 360 else "Büyüme" if age < 4320 else "Yerleşik"
    if any(value is None for value in (quote.volume, quote.change, quote.buy_ratio,
                                       context.hourly_volume, context.hourly_change, context.trades)):
        return Decision(phase, "5 dk veya 1 saat verisi eksik", pool_age_minutes=age)

    previous_volume = context.hourly_volume - quote.volume
    if previous_volume <= 0:
        return Decision(phase, "Önceki hacim tabanı doğrulanamadı", pool_age_minutes=age)

    # Exclude the current 5-minute window. For a new pool use only its observed lifetime.
    volume_multiple = quote.volume * D(min(55, age - 5)) / (5 * previous_volume)
    early = phase == "Erken"
    checks = (
        (quote.liquidity >= D(limits["minimum_liquidity"]), "Likidite eşiğin altında"),
        (D(limits["minimum_change_5m"]) <= quote.change <= D(limits["maximum_change_5m"]),
         "5 dk momentum aralık dışında"),
        (context.hourly_change >= 0, "1 saat fiyat yönü negatif"),
        (quote.volume >= D(limits["minimum_volume_5m"]), "5 dk hacim eşiğin altında"),
        (volume_multiple >= (D("1.50") if early else D("1.25")), "Hacim ivmesi yetersiz"),
        (context.trades >= (20 if early else 12), "5 dk işlem sayısı yetersiz"),
        (quote.buy_ratio >= max(D(limits["minimum_buy_ratio"]), D("0.65") if early else D(0)),
         "Alım baskısı yetersiz"),
    )
    reason = next((reason for passed, reason in checks if not passed), None)
    return Decision(phase, reason or "Momentum, hacim ve alım baskısı uygun",
                    reason is None, volume_multiple, age)
