"""Compare manually verified executable USD/COP quotes with official TRM."""
from __future__ import annotations

import math


def compare_executable_quotes(
    *,
    official_trm: float,
    platform_buy_cop_per_usd: float,
    platform_sell_cop_per_usd: float,
) -> dict[str, float]:
    """Compare platform's buy/sell prices with TRM; no quote is fetched here.

    "platform_buy" is the price at which the platform sells USD to the user.
    "platform_sell" is the price at which the platform buys USD from the user.
    The platform spread is measured against the midpoint of those two quotes.
    """
    values = {
        "TRM oficial": official_trm,
        "precio plataforma vende USD": platform_buy_cop_per_usd,
        "precio plataforma compra USD": platform_sell_cop_per_usd,
    }
    for label, value in values.items():
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"{label} debe ser numérico.") from exc
        if not math.isfinite(number) or number <= 0:
            raise ValueError(f"{label} debe ser finito y mayor que cero.")
    if platform_buy_cop_per_usd < platform_sell_cop_per_usd:
        raise ValueError(
            "El precio al que la plataforma vende USD no puede ser inferior "
            "al precio al que compra USD."
        )

    midpoint = (platform_buy_cop_per_usd + platform_sell_cop_per_usd) / 2
    return {
        "buy_premium_vs_trm_pct": (
            platform_buy_cop_per_usd / official_trm - 1
        ) * 100,
        "sell_discount_vs_trm_pct": (
            platform_sell_cop_per_usd / official_trm - 1
        ) * 100,
        "platform_spread_cop": (
            platform_buy_cop_per_usd - platform_sell_cop_per_usd
        ),
        "platform_spread_pct_midpoint": (
            (platform_buy_cop_per_usd - platform_sell_cop_per_usd)
            / midpoint * 100
        ),
    }
