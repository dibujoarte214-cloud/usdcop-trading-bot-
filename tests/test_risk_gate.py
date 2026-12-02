import unittest

from data.risk_gate import evaluate_trade_permission


class RiskGateTests(unittest.TestCase):
    def test_secondary_data_without_executable_quote_is_no_trade(self):
        result = evaluate_trade_permission(
            data_status="OK",
            volatility_pct=10.0,
            has_executable_quote=False,
            manual_confirmation=True,
        )
        self.assertEqual(result["decision"], "NO_OPERAR")
        self.assertIn("EXECUTABLE_QUOTE_MISSING", result["reasons"])

    def test_stale_or_warning_data_blocks_permission(self):
        result = evaluate_trade_permission(
            data_status="WARNING",
            volatility_pct=10.0,
            has_executable_quote=True,
            quote_age_minutes=2.0,
            spread_pct=0.2,
            manual_confirmation=True,
        )
        self.assertFalse(result["permitted"])
        self.assertIn("DATA_QUALITY_NOT_OK", result["reasons"])

    def test_high_volatility_blocks_permission(self):
        result = evaluate_trade_permission(
            data_status="OK",
            volatility_pct=30.0,
            has_executable_quote=True,
            quote_age_minutes=2.0,
            spread_pct=0.2,
            manual_confirmation=True,
        )
        self.assertIn("VOLATILITY_LIMIT_EXCEEDED", result["reasons"])

    def test_stale_quote_and_wide_spread_block_permission(self):
        result = evaluate_trade_permission(
            data_status="OK",
            volatility_pct=10.0,
            has_executable_quote=True,
            quote_age_minutes=20.0,
            spread_pct=2.0,
            manual_confirmation=True,
        )
        self.assertIn("EXECUTABLE_QUOTE_STALE", result["reasons"])
        self.assertIn("SPREAD_LIMIT_EXCEEDED", result["reasons"])

    def test_all_explicit_checks_are_required_to_allow(self):
        result = evaluate_trade_permission(
            data_status="OK",
            volatility_pct=10.0,
            has_executable_quote=True,
            quote_age_minutes=2.0,
            spread_pct=0.2,
            manual_confirmation=True,
        )
        self.assertTrue(result["permitted"])
        self.assertEqual(result["decision"], "ALLOW")

    def test_missing_volatility_and_confirmation_block(self):
        result = evaluate_trade_permission(
            data_status="OK",
            volatility_pct=None,
            has_executable_quote=False,
        )
        self.assertIn("VOLATILITY_UNAVAILABLE", result["reasons"])
        self.assertIn("MANUAL_CONFIRMATION_MISSING", result["reasons"])


if __name__ == "__main__":
    unittest.main()
