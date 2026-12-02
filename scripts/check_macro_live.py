"""Live smoke check for BanRep TPM and FOMC target-range data."""
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.macro_sources import fetch_rate_differential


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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
