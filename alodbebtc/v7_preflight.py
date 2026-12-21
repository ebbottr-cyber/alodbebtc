"""Check that the panel has real, fresh evidence before replacing the owned terminal."""

import argparse
import json

from .v7 import ACTIVE, MARKETS, V7, config_sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources")
    args = parser.parse_args()
    try:
        reports = V7(config_sources(args.sources)).dashboard()["markets"]
    except (ValueError, TypeError, OSError) as error:
        parser.exit(1, f"V7 mappings invalid: {type(error).__name__}\n")
    problems = []
    for name in MARKETS:
        report = reports[name]
        if (report["status"] not in ACTIVE or report["data_status"] != "FRESH"
                or not report.get("limit_verified")):
            problems.append(name)
    freqai = reports["freqai"]
    checks = freqai.get("training", {}).get("checks", {})
    if freqai.get("database_status") != "READY" or not checks or not all(checks.values()):
        problems.append("freqai_model_or_ledger")
    print(json.dumps({"eligible": not problems, "unverified": problems}))
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
