"""Cálculos transparentes para simulaciones spot COP/USD.

Las tasas porcentuales se aplican sobre el monto convertido en cada tramo.
Los cargos fijos se introducen en COP. No se asume ninguna tarifa de Littio.
"""
from __future__ import annotations

import math


def calculate_spot_round_trip(
    cop_invested: float,
    buy_cop_per_usd: float,
    sell_cop_per_usd: float,
    buy_fee_pct: float = 0.0,
    sell_fee_pct: float = 0.0,
    buy_fixed_cop: float = 0.0,
    sell_fixed_cop: float = 0.0,
) -> dict[str, float]:
    """Return estimated USD received, COP proceeds, net P/L and break-even.

    Buy fixed fee is deducted from COP before conversion. Buy percentage fee
    reduces acquired USD. Sell percentage fee reduces COP proceeds. Sell fixed
    fee is deducted from final COP proceeds. Quotes are user-entered executable
    buy/sell quotes, so their difference already contains the displayed spread.
    """
    values = {
        "COP invertidos": cop_invested,
        "precio de compra": buy_cop_per_usd,
        "precio de venta": sell_cop_per_usd,
        "comisión de compra (%)": buy_fee_pct,
        "comisión de venta (%)": sell_fee_pct,
        "cargo fijo de compra": buy_fixed_cop,
        "cargo fijo de venta": sell_fixed_cop,
    }
    for label, value in values.items():
        try:
            finite = math.isfinite(float(value))
        except (TypeError, ValueError, OverflowError):
            finite = False
        if not finite:
            raise ValueError(f"El valor de {label} debe ser un número finito.")
        if value < 0:
            raise ValueError(f"El valor de {label} no puede ser negativo.")
    if cop_invested <= 0 or buy_cop_per_usd <= 0:
        raise ValueError("El capital y el precio de compra deben ser mayores que cero.")
    if sell_cop_per_usd <= 0:
        raise ValueError("El precio de venta debe ser mayor que cero.")
    if buy_fee_pct >= 100 or sell_fee_pct >= 100:
        raise ValueError("Las comisiones porcentuales deben ser inferiores al 100%.")
    if buy_fixed_cop >= cop_invested:
        raise ValueError("El cargo fijo de compra debe ser inferior al capital.")

    cop_for_conversion = cop_invested - buy_fixed_cop
    usd_received = (cop_for_conversion / buy_cop_per_usd) * (1 - buy_fee_pct / 100)
    gross_sale_cop = usd_received * sell_cop_per_usd
    cop_proceeds = gross_sale_cop * (1 - sell_fee_pct / 100) - sell_fixed_cop
    net_pnl = cop_proceeds - cop_invested
    break_even = (cop_invested + sell_fixed_cop) / (
        usd_received * (1 - sell_fee_pct / 100)
    )
    return {
        "usd_received": usd_received,
        "cop_proceeds": cop_proceeds,
        "net_pnl": net_pnl,
        "net_return_pct": net_pnl / cop_invested * 100,
        "break_even_sell_price": break_even,
        "gross_sale_cop": gross_sale_cop,
    }


def required_sell_price_for_target_return(
    cop_invested: float,
    buy_cop_per_usd: float,
    target_return_pct: float,
    buy_fee_pct: float = 0.0,
    sell_fee_pct: float = 0.0,
    buy_fixed_cop: float = 0.0,
    sell_fixed_cop: float = 0.0,
) -> float:
    """Return the sell quote needed to reach a target net return after all fees."""
    values = {
        "COP invertidos": cop_invested,
        "precio de compra": buy_cop_per_usd,
        "rentabilidad objetivo (%)": target_return_pct,
        "comisión de compra (%)": buy_fee_pct,
        "comisión de venta (%)": sell_fee_pct,
        "cargo fijo de compra": buy_fixed_cop,
        "cargo fijo de venta": sell_fixed_cop,
    }
    for label, value in values.items():
        try:
            finite = math.isfinite(float(value))
        except (TypeError, ValueError, OverflowError):
            finite = False
        if not finite:
            raise ValueError(f"El valor de {label} debe ser un número finito.")
        if value < 0 and label != "rentabilidad objetivo (%)":
            raise ValueError(f"El valor de {label} no puede ser negativo.")
    if cop_invested <= 0 or buy_cop_per_usd <= 0:
        raise ValueError("El capital y el precio de compra deben ser mayores que cero.")
    if target_return_pct <= -100:
        raise ValueError("La rentabilidad objetivo debe ser superior a -100%.")
    if buy_fee_pct >= 100 or sell_fee_pct >= 100:
        raise ValueError("Las comisiones porcentuales deben ser inferiores al 100%.")
    if buy_fixed_cop >= cop_invested:
        raise ValueError("El cargo fijo de compra debe ser inferior al capital.")

    usd_received = (
        (cop_invested - buy_fixed_cop) / buy_cop_per_usd
        * (1 - buy_fee_pct / 100)
    )
    net_sale_factor = usd_received * (1 - sell_fee_pct / 100)
    if net_sale_factor <= 0:
        raise ValueError("Los costos dejan un monto convertible no válido.")
    target_cop_proceeds = cop_invested * (1 + target_return_pct / 100)
    return (target_cop_proceeds + sell_fixed_cop) / net_sale_factor



def calculate_usd_position_exit(
    usd_quantity: float,
    average_entry_price_cop: float,
    current_sell_quote_cop: float,
    sell_fee_pct: float = 0.0,
    sell_fixed_cop: float = 0.0,
) -> dict[str, float]:
    """Estimate net COP and P/L for selling an existing USD position.

    average_entry_price_cop is the user's all-in historical cost per USD;
    acquisition fees must not be charged again. The current sell quote already
    includes the platform spread, so no additional spread/slippage is applied.
    """
    raw_values = {
        "cantidad USD": usd_quantity,
        "costo promedio de adquisición": average_entry_price_cop,
        "cotización actual de venta": current_sell_quote_cop,
        "comisión de venta (%)": sell_fee_pct,
        "cargo fijo de venta": sell_fixed_cop,
    }
    values = {}
    for label, value in raw_values.items():
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"El valor de {label} debe ser numérico.") from exc
        if not math.isfinite(number):
            raise ValueError(f"El valor de {label} debe ser un número finito.")
        if number < 0:
            raise ValueError(f"El valor de {label} no puede ser negativo.")
        values[label] = number

    usd_quantity = values["cantidad USD"]
    average_entry_price_cop = values["costo promedio de adquisición"]
    current_sell_quote_cop = values["cotización actual de venta"]
    sell_fee_pct = values["comisión de venta (%)"]
    sell_fixed_cop = values["cargo fijo de venta"]
    if usd_quantity <= 0 or average_entry_price_cop <= 0 or current_sell_quote_cop <= 0:
        raise ValueError("La cantidad USD y los precios deben ser mayores que cero.")
    if sell_fee_pct >= 100:
        raise ValueError("La comisión de venta debe ser inferior al 100%.")

    cost_basis_cop = usd_quantity * average_entry_price_cop
    gross_sale_cop = usd_quantity * current_sell_quote_cop
    net_before_fixed_fee = gross_sale_cop * (1 - sell_fee_pct / 100)
    if sell_fixed_cop >= net_before_fixed_fee:
        raise ValueError("El cargo fijo de venta debe ser inferior al valor recibido antes de ese cargo.")
    net_proceeds_cop = net_before_fixed_fee - sell_fixed_cop
    net_pnl_cop = net_proceeds_cop - cost_basis_cop
    break_even_sell_price = (
        cost_basis_cop + sell_fixed_cop
    ) / (usd_quantity * (1 - sell_fee_pct / 100))
    return {
        "cost_basis_cop": cost_basis_cop,
        "gross_sale_cop": gross_sale_cop,
        "net_proceeds_cop": net_proceeds_cop,
        "net_pnl_cop": net_pnl_cop,
        "net_return_pct": net_pnl_cop / cost_basis_cop * 100,
        "break_even_sell_price": break_even_sell_price,
    }
