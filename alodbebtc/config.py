import re
import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MINT = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
SYMBOL = re.compile(r"[A-Z0-9]{2,16}USDT")


@dataclass(frozen=True)
class Risk:
    capital: Decimal
    max_positions: int
    trade_fraction: Decimal
    exposure_fraction: Decimal
    daily_loss_fraction: Decimal
    stop: Decimal
    fee: Decimal
    paused: bool
    leverage: int = 1
    target: Decimal | None = None
    maximum_hold_minutes: int | None = None


class Settings:
    def __init__(self, file: Path):
        with file.open("rb") as stream:
            values = tomllib.load(stream)
        self.bealod = values["bealod"]
        self.etre = values["etre"]
        self.polling = values["polling"]
        self.risks = {
            name: self._risk(values[name], name)
            for name in ("bealod", "etre")
        }
        self.mints = self._universe(self.bealod["mints"], MINT, 20)
        if any(not mint.endswith("pump") for mint in self.mints):
            raise ValueError("BEALOD mints must be pump.fun candidates")
        self.symbols = self._universe(self.etre["symbols"], SYMBOL, 8)
        if not self.symbols:
            raise ValueError("ETRE needs at least one USDT symbol")
        for engine in ("solana", "binance"):
            seconds = self.polling[f"{engine}_seconds"]
            if type(seconds) is not int or not 20 <= seconds <= 600:
                raise ValueError("Polling interval must be 20–600 seconds")
        thresholds = self.bealod
        if not (
            Decimal(thresholds["minimum_liquidity"]) > 0
            and Decimal(thresholds["minimum_volume_5m"]) > 0
            and Decimal("0.5") <= Decimal(thresholds["minimum_buy_ratio"]) <= 1
            and 0 <= Decimal(thresholds["minimum_change_5m"])
            < Decimal(thresholds["maximum_change_5m"]) <= 100
        ):
            raise ValueError("Invalid BEALOD thresholds")

    @staticmethod
    def _universe(items, pattern, max_size):
        if (
            not isinstance(items, list)
            or len(items) > max_size
            or any(not isinstance(item, str) or not pattern.fullmatch(item) for item in items)
            or len(set(items)) != len(items)
        ):
            raise ValueError("Invalid market universe")
        return items

    @staticmethod
    def _risk(values, name):
        risk = Risk(
            capital=Decimal(values["capital"]),
            max_positions=values["max_positions"],
            trade_fraction=Decimal(values["trade_fraction"]),
            exposure_fraction=Decimal(values["exposure_fraction"]),
            daily_loss_fraction=Decimal(values["daily_loss_fraction"]),
            stop=Decimal(values["stop"]),
            fee=Decimal(values["fee"]),
            paused=values["paused"],
            leverage=values["leverage"] if name == "etre" else 1,
            target=Decimal(values["target"]) if name == "bealod" else None,
            maximum_hold_minutes=values["maximum_hold_minutes"] if name == "bealod" else None,
        )
        if not (
            0 < risk.capital <= 100000000
            and type(risk.max_positions) is int and 1 <= risk.max_positions <= 10
            and type(risk.paused) is bool
            and type(risk.leverage) is int and 1 <= risk.leverage <= 3
            and 0 < risk.trade_fraction <= risk.exposure_fraction <= 1
            and 0 < risk.daily_loss_fraction <= Decimal("0.20")
            and 0 < risk.stop < Decimal(1) / risk.leverage
            and 0 <= risk.fee <= Decimal("0.05")
        ):
            raise ValueError(f"Invalid {name} risk limits")
        if name == "bealod" and not (
            0 < risk.target <= 1 and type(risk.maximum_hold_minutes) is int
            and 1 <= risk.maximum_hold_minutes <= 1440
        ):
            raise ValueError("Invalid BEALOD exits")
        return risk
