import unittest

from data.calculator import (
    calculate_spot_round_trip,
    calculate_usd_position_exit,
    required_sell_price_for_target_return,
)


class SpotCalculatorTests(unittest.TestCase):
    def test_no_fees_and_equal_prices_break_even(self):
        result = calculate_spot_round_trip(100000, 4000, 4000)
        self.assertAlmostEqual(result["usd_received"], 25)
        self.assertAlmostEqual(result["cop_proceeds"], 100000)
        self.assertAlmostEqual(result["net_pnl"], 0)
        self.assertAlmostEqual(result["break_even_sell_price"], 4000)

    def test_buy_and_sell_fees_reduce_result(self):
        result = calculate_spot_round_trip(
            100000, 4000, 4100, buy_fee_pct=1, sell_fee_pct=1
        )
        self.assertLess(result["cop_proceeds"], 102500)
        self.assertGreater(result["break_even_sell_price"], 4000)

    def test_fixed_fees_are_deducted(self):
        result = calculate_spot_round_trip(
            100000, 4000, 4000, buy_fixed_cop=1000, sell_fixed_cop=500
        )
        self.assertAlmostEqual(result["usd_received"], 24.75)
        self.assertAlmostEqual(result["cop_proceeds"], 98500)

    def test_rejects_percentage_fee_of_100_or_more(self):
        with self.assertRaises(ValueError):
            calculate_spot_round_trip(100000, 4000, 4100, buy_fee_pct=100)

    def test_rejects_fixed_buy_fee_equal_to_capital(self):
        with self.assertRaises(ValueError):
            calculate_spot_round_trip(100000, 4000, 4100, buy_fixed_cop=100000)

    def test_rejects_negative_cost(self):
        with self.assertRaises(ValueError):
            calculate_spot_round_trip(100000, 4000, 4100, sell_fixed_cop=-1)

    def test_rejects_nan_and_infinite_inputs(self):
        field_names = (
            "cop_invested",
            "buy_cop_per_usd",
            "sell_cop_per_usd",
            "buy_fee_pct",
            "sell_fee_pct",
            "buy_fixed_cop",
            "sell_fixed_cop",
        )
        for invalid in (float("nan"), float("inf"), float("-inf")):
            for field_name in field_names:
                with self.subTest(value=invalid, field=field_name):
                    arguments = {
                        "cop_invested": 100000,
                        "buy_cop_per_usd": 4000,
                        "sell_cop_per_usd": 4100,
                        "buy_fee_pct": 0,
                        "sell_fee_pct": 0,
                        "buy_fixed_cop": 0,
                        "sell_fixed_cop": 0,
                    }
                    arguments[field_name] = invalid
                    with self.assertRaises(ValueError):
                        calculate_spot_round_trip(**arguments)


    def test_required_sell_price_reaches_target_net_return(self):
        target_price = required_sell_price_for_target_return(
            100000, 4000, 5, buy_fee_pct=1, sell_fee_pct=1,
            buy_fixed_cop=500, sell_fixed_cop=300,
        )
        result = calculate_spot_round_trip(
            100000, 4000, target_price, buy_fee_pct=1, sell_fee_pct=1,
            buy_fixed_cop=500, sell_fixed_cop=300,
        )
        self.assertAlmostEqual(result["net_return_pct"], 5.0)

    def test_required_sell_price_rejects_invalid_target_and_fees(self):
        with self.assertRaises(ValueError):
            required_sell_price_for_target_return(100000, 4000, -100)
        with self.assertRaises(ValueError):
            required_sell_price_for_target_return(100000, 4000, 5, sell_fee_pct=100)
        with self.assertRaises(ValueError):
            required_sell_price_for_target_return(100000, 4000, 5, buy_fixed_cop=100000)


class ExistingUsdPositionExitTests(unittest.TestCase):
    def test_exit_calculates_net_profit_and_break_even(self):
        result = calculate_usd_position_exit(
            usd_quantity=100, average_entry_price_cop=4000,
            current_sell_quote_cop=4200, sell_fee_pct=1, sell_fixed_cop=500,
        )
        self.assertAlmostEqual(result["cost_basis_cop"], 400000)
        self.assertAlmostEqual(result["gross_sale_cop"], 420000)
        self.assertAlmostEqual(result["net_proceeds_cop"], 415300)
        self.assertAlmostEqual(result["net_pnl_cop"], 15300)
        self.assertAlmostEqual(result["net_return_pct"], 3.825)
        self.assertAlmostEqual(
            result["break_even_sell_price"],
            (400000 + 500) / (100 * 0.99),
        )

    def test_exit_can_show_loss_without_hiding_it(self):
        result = calculate_usd_position_exit(10, 4200, 4000)
        self.assertLess(result["net_pnl_cop"], 0)
        self.assertLess(result["net_return_pct"], 0)

    def test_exit_rejects_fixed_fee_that_exceeds_sale_proceeds(self):
        with self.assertRaises(ValueError):
            calculate_usd_position_exit(
                usd_quantity=1, average_entry_price_cop=4000,
                current_sell_quote_cop=4100, sell_fixed_cop=4100,
            )

    def test_exit_accepts_numeric_strings_consistently(self):
        result = calculate_usd_position_exit("2", "4000", "4100", "0", "0")
        self.assertAlmostEqual(result["net_pnl_cop"], 200)

    def test_exit_rejects_invalid_values(self):
        invalid_cases = [
            {"usd_quantity": 0, "average_entry_price_cop": 4000, "current_sell_quote_cop": 4100},
            {"usd_quantity": 1, "average_entry_price_cop": -1, "current_sell_quote_cop": 4100},
            {"usd_quantity": 1, "average_entry_price_cop": 4000, "current_sell_quote_cop": 4100, "sell_fee_pct": 100},
            {"usd_quantity": 1, "average_entry_price_cop": 4000, "current_sell_quote_cop": 4100, "sell_fixed_cop": -1},
            {"usd_quantity": float("nan"), "average_entry_price_cop": 4000, "current_sell_quote_cop": 4100},
        ]
        for arguments in invalid_cases:
            with self.subTest(arguments=arguments):
                with self.assertRaises(ValueError):
                    calculate_usd_position_exit(**arguments)


if __name__ == "__main__":
    unittest.main()
