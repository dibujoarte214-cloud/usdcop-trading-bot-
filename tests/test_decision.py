import unittest

from data.decision import evaluate_decision, evaluate_exit_decision


class DecisionGateTests(unittest.TestCase):
    def setUp(self):
        self.fundamental = {"status": "OK", "score": 3}

    def evaluate(self, **overrides):
        args = {
            "technical_score": 4,
            "fundamental_result": self.fundamental,
            "data_status": "OK",
            "executable_quote_verified": True,
            "quote_age_hours": 0.2,
            "expected_net_return_pct": 1.2,
            "estimated_drawdown_pct": 1.0,
        }
        args.update(overrides)
        return evaluate_decision(**args)

    def test_buy_stays_disabled_even_when_scores_and_supplied_estimates_look_positive(self):
        result = self.evaluate()
        self.assertEqual(result["decision"], "ESPERAR")
        self.assertTrue(any("validar fuera de muestra" in reason for reason in result["reasons"]))

    def test_missing_verified_quote_blocks_buy(self):
        result = self.evaluate(executable_quote_verified=False)
        self.assertEqual(result["decision"], "NO_OPERAR")
        self.assertTrue(any("cotización ejecutable" in x for x in result["reasons"]))

    def test_stale_quote_blocks_buy(self):
        self.assertEqual(self.evaluate(quote_age_hours=2)["decision"], "NO_OPERAR")

    def test_insufficient_fundamentals_block_buy(self):
        self.assertEqual(self.evaluate(fundamental_result={"status": "INSUFFICIENT_DATA"})["decision"], "NO_OPERAR")

    def test_cost_adjusted_edge_and_risk_limits_block_buy(self):
        self.assertEqual(self.evaluate(expected_net_return_pct=0.4)["decision"], "NO_OPERAR")
        self.assertEqual(self.evaluate(estimated_drawdown_pct=2.1)["decision"], "NO_OPERAR")

    def test_mixed_signals_mean_wait(self):
        self.assertEqual(self.evaluate(technical_score=1)["decision"], "ESPERAR")

    def test_rejects_non_finite_inputs(self):
        with self.assertRaises(ValueError):
            self.evaluate(expected_net_return_pct=float("nan"))
        with self.assertRaises(ValueError):
            self.evaluate(estimated_drawdown_pct=float("inf"))


class ExitDecisionTests(unittest.TestCase):
    def evaluate(self, **overrides):
        args = {
            "technical_score": -4,
            "fundamental_result": {"status": "OK", "score": -3},
            "data_status": "OK",
            "quote_confirmed_by_user": True,
            "quote_age_hours": 0.2,
            "has_usd_position": True,
        }
        args.update(overrides)
        return evaluate_exit_decision(**args)

    def test_bearish_historical_alignment_does_not_authorize_unvalidated_sell(self):
        result = self.evaluate()
        self.assertEqual(result["decision"], "ESPERAR")
        self.assertTrue(any("no está validada" in reason for reason in result["reasons"]))

    def test_no_usd_position_never_recommends_sell(self):
        self.assertEqual(self.evaluate(has_usd_position=False)["decision"], "ESPERAR")

    def test_all_directional_sell_signals_remain_blocked_without_prospective_validation(self):
        self.assertEqual(self.evaluate(technical_score=-5, fundamental_result={"status": "OK", "score": -5})["decision"], "ESPERAR")
        self.assertEqual(self.evaluate(technical_score=-1)["decision"], "ESPERAR")
        self.assertEqual(self.evaluate(fundamental_result={"status": "OK", "score": 1})["decision"], "ESPERAR")

    def test_missing_or_stale_quote_blocks_exit_advice(self):
        self.assertEqual(self.evaluate(quote_confirmed_by_user=False)["decision"], "NO_OPERAR")
        self.assertEqual(self.evaluate(quote_age_hours=2)["decision"], "NO_OPERAR")

    def test_insufficient_fundamentals_blocks_exit_advice(self):
        self.assertEqual(
            self.evaluate(fundamental_result={"status": "INSUFFICIENT_DATA"})["decision"],
            "NO_OPERAR",
        )

    def test_rejects_invalid_position_flag_and_non_finite_quote_age(self):
        with self.assertRaises(ValueError):
            self.evaluate(has_usd_position=1)
        with self.assertRaises(ValueError):
            self.evaluate(quote_age_hours=float("nan"))


if __name__ == "__main__":
    unittest.main()
