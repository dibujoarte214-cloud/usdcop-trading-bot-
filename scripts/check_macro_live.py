"""Live smoke check for BanRep TPM and FOMC target-range data."""
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.macro_sources import fetch_rate_differential, fetch_inflation_differential


def main() -> int:
    observation, diagnostics = fetch_rate_differential(as_of=date.today())
    if observation is None:
        print("Macro rate differential check failed:", diagnostics.get("reason", "unknown error"))
        return 1
    components = observation["components"]
    print("BanRep TPM:", components["colombia_rate_pct"], "%", components["colombia_observed_at"])
    print("Fed target midpoint:", components["us_target_midpoint_pct"], "%", components["us_observed_at"])
    print("Rate differential:", observation["current"], "percentage points")
    print("Comparison date:", components["comparison_date"])

    inflation, inflation_diagnostics = fetch_inflation_differential(as_of=date.today())
    if inflation is None:
        # Inflation combines two independent public providers. A temporary
        # BLS/DANE outage should be visible but must not fail the BanRep/Fed
        # policy-rate smoke check or the unit-test pipeline.
        print(
            "WARNING: optional inflation source unavailable:",
            inflation_diagnostics.get("reason", "unknown error"),
        )
        print("Policy-rate source check passed; inflation factor remains unavailable.")
        return 0
    print("Comparable CPI period:", inflation_diagnostics["period"])
    print("Colombia YoY CPI:", inflation_diagnostics["colombia_yoy_pct"], "%")
    print("U.S. YoY CPI:", inflation_diagnostics["us_yoy_pct"], "%")
    print("Inflation differential:", inflation_diagnostics["inflation_differential_pp"], "percentage points")
    print("DANE workbook:", inflation_diagnostics["dane_workbook_url"])
    print("BLS series:", inflation_diagnostics["bls_series_id"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
