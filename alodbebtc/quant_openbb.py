"""Explicit, offline-panel OpenBB export jobs. The terminal never starts these jobs."""
import argparse
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import time

from .quant_data import ram_allowed
from .v7_research import atomic_json

STATEMENTS = {
    "income_statement": {"total_revenue": "revenue", "net_income": "net_income"},
    "balance_sheet": {"total_assets": "assets", "total_liabilities": "liabilities"},
    "cash_flow": {"net_cash_from_operating_activities": "operating_cash_flow"},
}
SYMBOL = re.compile(r"[A-Z][A-Z0-9.-]{0,12}")


def obtain(obb, kind, symbols, today):
    if kind == "equity":
        for symbol in symbols:
            for method, mapping in STATEMENTS.items():
                statement = getattr(obb.sec,method)(symbol=symbol, provider="sec", limit=4)
                for item in statement.results[:4]:
                    row = item.model_dump(mode="json")
                    yield {"asset":symbol,"provider":"OpenBB / SEC","indicator":method,
                           "date":row.get("period_ending") or row.get("date"),
                           "period":row.get("fiscal_period") or row.get("period"),
                           "currency":row.get("reported_currency") or row.get("currency"),
                           **{dest:row.get(source) for source,dest in mapping.items()}}
    elif kind == "calendar":
        result = obb.ecb.calendar(provider="ecb",start_date=today,end_date=today+timedelta(days=30))
        for item in result.results[:60]:
            row = item.model_dump(mode="json")
            yield {"date":row.get("date") or row.get("release_date"),"provider":"OpenBB / ECB",
                   "event":row.get("title") or row.get("event")}
    else:
        result = obb.oecd.gdp_real(provider="oecd",country="united_states,germany",
                                   start_date=today-timedelta(days=730),end_date=today)
        for item in result.results[:60]:
            row = item.model_dump(mode="json")
            yield {"date":row.get("date"),"country":row.get("country"),"provider":"OpenBB / OECD",
                   "indicator":"real_gdp","value":row.get("value")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("kind", choices=("equity","calendar","macro"))
    parser.add_argument("--symbols", nargs="+", default=["AAPL"])
    parser.add_argument("--academy-lock", type=Path)
    args = parser.parse_args()
    if len(args.symbols) > 4 or any(not SYMBOL.fullmatch(item) for item in args.symbols):
        parser.error("Invalid ticker selection")
    if not ram_allowed() or (args.academy_lock and args.academy_lock.exists()):
        parser.exit(2,"HOLD: RAM or Academy lock\n")
    if args.output.exists():
        previous = json.loads(args.output.read_text(encoding="utf-8"))
        if previous.get("kind") != "public_fundamentals":
            parser.error("Output must be a Quant fundamentals export")
    if args.output.is_symlink():
        parser.error("Output must be a local regular file")

    from openbb import obb
    rows = list(obtain(obb,args.kind,args.symbols,datetime.now(UTC).date()))
    if not rows:
        parser.exit(3,"No provider data, existing export retained\n")
    atomic_json(args.output,{"kind":"public_fundamentals","mode":"paper","live_orders":False,
                             "observed_at":int(time()),"rows":rows})
    print(f"{len(rows)} verified research rows")


if __name__ == "__main__":
    main()
