"""Validate the staged Navy candidate against existing read-only market sources."""

import argparse
import json
from pathlib import Path

from .navy import Navy, config_navy
from .v7 import ACTIVE, V7, config_sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    args = parser.parse_args()
    navy = Navy(V7(config_sources(args.sources)), config_navy(args.sources))
    result = navy.read("markets", {})["data"]
    problems = [market for market, row in result.items()
                if row["status"] not in ACTIVE or row["data_status"] != "FRESH"
                or not row["currency_verified"] or (row.get("max_positions") or 0) < 1]
    if result["freqai"].get("database_status") != "READY":
        problems.append("freqai_ledger")
    print(json.dumps({"eligible": not problems, "unverified": problems,
                      "risk_target_differences": [key for key, row in result.items()
                                                  if row["limit_matches_target"] is False]}))
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
