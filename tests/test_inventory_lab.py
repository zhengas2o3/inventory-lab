"""Tests for inventory-lab.  Reference values are hand-computed textbook cases."""

import io
import json
import math
import unittest
from contextlib import redirect_stdout

from inventory_lab import (
    abc_classify,
    compare_policies,
    eoq,
    eoq_total_cost,
    epq,
    fill_rate,
    generate_demand,
    newsvendor,
    normal_loss,
    safety_stock,
    simulate,
)
from inventory_lab.cli import main


class TestEOQ(unittest.TestCase):
    def test_reference_case(self):
        # sqrt(2*12000*75/2.5) = sqrt(720000) = 848.528...
        r = eoq(12000, 75, 2.5, unit_cost=10)
        self.assertAlmostEqual(r.order_quantity, math.sqrt(720000), places=9)
        self.assertAlmostEqual(r.ordering_cost_per_year, r.holding_cost_per_year, places=9)
        self.assertAlmostEqual(r.ordering_cost_per_year, 1060.6602, places=3)
        self.assertAlmostEqual(r.purchase_cost_per_year, 120000.0)
        self.assertAlmostEqual(r.average_inventory, r.order_quantity / 2)

    def test_optimum_beats_neighbours(self):
        best = eoq(12000, 75, 2.5).total_cost_per_year
        for q in (500, 700, 1000, 1500):
            self.assertLess(best, eoq_total_cost(12000, 75, 2.5, q))

    def test_total_cost_at_optimum_matches(self):
        r = eoq(5000, 40, 1.2, unit_cost=3)
        self.assertAlmostEqual(
            eoq_total_cost(5000, 40, 1.2, r.order_quantity, 3),
            r.total_cost_per_year, places=9)

    def test_invalid_inputs(self):
        for args in ((0, 75, 2.5), (12000, 0, 2.5), (12000, 75, -1)):
            with self.assertRaises(ValueError):
                eoq(*args)


class TestEPQ(unittest.TestCase):
    def test_reference_case(self):
        # rho = 0.5, Q = sqrt(2*10000*50/(2*0.5)) = 1000, peak stock 500.
        r = epq(10000, 50, 2, production_rate=20000)
        self.assertAlmostEqual(r.order_quantity, 1000.0, places=9)
        self.assertAlmostEqual(r.max_inventory, 500.0, places=9)
        self.assertAlmostEqual(r.ordering_cost_per_year, 500.0, places=9)
        self.assertAlmostEqual(r.holding_cost_per_year, 500.0, places=9)

    def test_epq_quantity_exceeds_eoq(self):
        self.assertGreater(epq(10000, 50, 2, 20000).order_quantity,
                           eoq(10000, 50, 2).order_quantity)

    def test_production_must_exceed_demand(self):
        with self.assertRaises(ValueError):
            epq(10000, 50, 2, production_rate=10000)


class TestNormalLoss(unittest.TestCase):
    def test_at_zero(self):
        # L(0) = phi(0) = 1/sqrt(2 pi)
        self.assertAlmostEqual(normal_loss(0.0), 1 / math.sqrt(2 * math.pi), places=12)

    def test_decreasing_and_positive(self):
        values = [normal_loss(z) for z in (-2, -1, 0, 1, 2, 3)]
        self.assertTrue(all(v > 0 for v in values))
        self.assertEqual(values, sorted(values, reverse=True))


class TestNewsvendor(unittest.TestCase):
    def test_reference_case(self):
        # Cu = 30, Co = 15, fractile 2/3, z = 0.430727..., Q = 200 + 40z.
        r = newsvendor(200, 40, price=50, unit_cost=20, salvage_value=5)
        self.assertAlmostEqual(r.critical_fractile, 2 / 3, places=12)
        self.assertAlmostEqual(r.z, 0.4307273, places=6)
        self.assertAlmostEqual(r.order_quantity, 217.2291, places=3)
        self.assertAlmostEqual(r.in_stock_probability, 2 / 3, places=9)

    def test_accounting_identities(self):
        r = newsvendor(200, 40, price=50, unit_cost=20, salvage_value=5)
        self.assertAlmostEqual(r.expected_sales + r.expected_shortage, 200.0, places=9)
        self.assertAlmostEqual(r.expected_leftover - r.expected_shortage,
                               r.order_quantity - 200.0, places=9)
        profit = 50 * r.expected_sales + 5 * r.expected_leftover - 20 * r.order_quantity
        self.assertAlmostEqual(r.expected_profit, profit, places=9)

    def test_higher_margin_orders_more(self):
        low = newsvendor(200, 40, price=30, unit_cost=20)
        high = newsvendor(200, 40, price=90, unit_cost=20)
        self.assertLess(low.order_quantity, 200)
        self.assertGreater(high.order_quantity, 200)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            newsvendor(200, 40, price=20, unit_cost=20)
        with self.assertRaises(ValueError):
            newsvendor(200, 40, price=50, unit_cost=20, salvage_value=20)
        with self.assertRaises(ValueError):
            newsvendor(200, 0, price=50, unit_cost=20)


class TestSafetyStock(unittest.TestCase):
    def test_reference_case(self):
        # Var(LTD) = 5*12^2 + 50^2*1^2 = 3220, sd = 56.745..., z95 = 1.644854.
        r = safety_stock(50, 12, 5, service_level=0.95, sd_lead_time_days=1)
        self.assertAlmostEqual(r.lead_time_demand_mean, 250.0)
        self.assertAlmostEqual(r.lead_time_demand_sd, math.sqrt(3220), places=9)
        self.assertAlmostEqual(r.z, 1.6448536, places=6)
        self.assertAlmostEqual(r.safety_stock, 1.6448536 * math.sqrt(3220), places=4)
        self.assertAlmostEqual(r.reorder_point, 250 + r.safety_stock, places=9)

    def test_no_variability_no_safety_stock(self):
        r = safety_stock(50, 0, 5)
        self.assertEqual(r.safety_stock, 0.0)
        self.assertEqual(r.reorder_point, 250.0)

    def test_higher_service_more_stock(self):
        self.assertLess(safety_stock(50, 12, 5, 0.90).safety_stock,
                        safety_stock(50, 12, 5, 0.99).safety_stock)

    def test_invalid_service_level(self):
        for level in (0.0, 1.0, 1.5):
            with self.assertRaises(ValueError):
                safety_stock(50, 12, 5, level)

    def test_fill_rate(self):
        # z = 0 -> shortage = sigma * L(0); fill = 1 - that / Q.
        sigma, q = 40.0, 200.0
        expected = 1 - sigma / math.sqrt(2 * math.pi) / q
        self.assertAlmostEqual(fill_rate(q, sigma, 250, 250), expected, places=12)
        # A higher reorder point or larger Q both raise the fill rate.
        self.assertLess(fill_rate(q, sigma, 250, 250), fill_rate(q, sigma, 300, 250))
        self.assertLess(fill_rate(q, sigma, 250, 250), fill_rate(400, sigma, 250, 250))


class TestABC(unittest.TestCase):
    def test_classification(self):
        items = [("A1", 1000, 50), ("A2", 500, 40), ("B1", 400, 10),
                 ("C1", 100, 5), ("C2", 50, 2)]
        # Values 50000/20000/4000/500/100, total 74600; cum shares
        # .670/.938/.992/.999/1 -> A, A (crosses .80), B (before <.95), C, C.
        rows = abc_classify(items)
        self.assertEqual([r.name for r in rows], ["A1", "A2", "B1", "C1", "C2"])
        self.assertEqual([r.category for r in rows], ["A", "A", "B", "C", "C"])
        self.assertAlmostEqual(rows[-1].cumulative_share, 1.0, places=12)
        self.assertAlmostEqual(sum(r.value_share for r in rows), 1.0, places=12)

    def test_sorted_by_value_not_input_order(self):
        rows = abc_classify([("small", 10, 1), ("big", 10, 100)])
        self.assertEqual(rows[0].name, "big")
        self.assertEqual(rows[0].category, "A")

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            abc_classify([])
        with self.assertRaises(ValueError):
            abc_classify([("x", 1, 1), ("x", 2, 2)])
        with self.assertRaises(ValueError):
            abc_classify([("x", 1, 1)], a_cutoff=0.95, b_cutoff=0.80)


class TestDemandGeneration(unittest.TestCase):
    def test_constant(self):
        self.assertEqual(generate_demand("constant", 7, 5), [7] * 5)
        with self.assertRaises(ValueError):
            generate_demand("constant", 7.5, 5)

    def test_seeded_reproducible(self):
        a = generate_demand("poisson", 20, 100, seed=1)
        b = generate_demand("poisson", 20, 100, seed=1)
        c = generate_demand("poisson", 20, 100, seed=2)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertTrue(all(v >= 0 for v in a))

    def test_poisson_mean_roughly_right(self):
        series = generate_demand("poisson", 20, 4000, seed=42)
        self.assertAlmostEqual(sum(series) / len(series), 20, delta=1.0)

    def test_normal_non_negative(self):
        series = generate_demand("normal", 5, 500, seed=3, sd=10)
        self.assertTrue(all(v >= 0 for v in series))


class TestSimulation(unittest.TestCase):
    def test_base_stock_hand_trace(self):
        # Start 25, demand 10/period, S=25, lead 1: each period ends at 15
        # after ordering 10, which arrives next period.
        r = simulate([10, 10, 10], "base-stock", {"S": 25}, lead_time=1,
                     initial_inventory=25, holding_cost=1.0, shortage_cost=10.0)
        self.assertEqual(r.filled_immediately, 30)
        self.assertEqual(r.fill_rate, 1.0)
        self.assertEqual(r.orders_placed, 3)
        self.assertEqual(r.units_ordered, 30)
        self.assertEqual(r.average_on_hand, 15.0)
        self.assertEqual(r.holding_cost, 45.0)
        self.assertEqual(r.ending_on_hand, 15)

    def test_rq_hand_trace(self):
        # Start 20, demand 5, r=10, Q=20, lead 1:
        # ends: 15 (no order), 10 (order 20), 25, 20, 15, 10 (order 20)
        r = simulate([5] * 6, "r-q", {"r": 10, "Q": 20}, lead_time=1,
                     initial_inventory=20, holding_cost=1.0, shortage_cost=10.0,
                     order_cost=7.0)
        self.assertEqual(r.orders_placed, 2)
        self.assertEqual(r.units_ordered, 40)
        self.assertEqual(r.ordering_cost, 14.0)
        self.assertEqual(r.average_on_hand, (15 + 10 + 25 + 20 + 15 + 10) / 6)
        self.assertEqual(r.fill_rate, 1.0)

    def test_ss_orders_only_below_s(self):
        # Start 30, demand 10, s=15, S=40, lead 1:
        # t0 end 20 (no order), t1 end 10 -> order 30, t2 stock 40-10=30 end.
        r = simulate([10, 10, 10], "s-s", {"s": 15, "S": 40}, lead_time=1,
                     initial_inventory=30, holding_cost=0.0, shortage_cost=10.0)
        self.assertEqual(r.orders_placed, 1)
        self.assertEqual(r.units_ordered, 30)
        self.assertEqual(r.ending_on_hand, 30)

    def test_lost_sales_vs_backorders(self):
        demand = [10, 0]
        lost = simulate(demand, "base-stock", {"S": 10}, lead_time=1,
                        initial_inventory=0, holding_cost=0.0, shortage_cost=2.0)
        back = simulate(demand, "base-stock", {"S": 10}, lead_time=1,
                        initial_inventory=0, holding_cost=0.0, shortage_cost=2.0,
                        backorders=True)
        self.assertEqual(lost.fill_rate, 0.0)
        self.assertEqual(lost.shortage_cost, 20.0)
        self.assertEqual(lost.ending_on_hand, 10)   # replenishment stays on shelf
        self.assertEqual(lost.units_ordered, 10)
        # With backorders the inventory position is -10, so base-stock orders
        # 20: 10 clear the backlog on arrival, 10 remain on the shelf.
        self.assertEqual(back.units_ordered, 20)
        self.assertEqual(back.ending_on_hand, 10)

    def test_lead_time_delays_arrival(self):
        # Lead 2: order placed end of t0 arrives at start of t2.
        r = simulate([10, 10, 10], "base-stock", {"S": 10}, lead_time=2,
                     initial_inventory=10, holding_cost=0.0, shortage_cost=1.0)
        self.assertEqual(r.filled_immediately, 20)  # t1 demand is lost
        self.assertEqual(r.stockout_periods, 1)

    def test_cost_accounting(self):
        demand = generate_demand("poisson", 20, 365, seed=42)
        r = simulate(demand, "s-s", {"s": 60, "S": 110}, lead_time=3,
                     initial_inventory=80, holding_cost=0.05,
                     shortage_cost=5.0, order_cost=25.0)
        self.assertAlmostEqual(
            r.total_cost, r.holding_cost + r.shortage_cost + r.ordering_cost, places=9)
        self.assertAlmostEqual(r.cost_per_period, r.total_cost / 365, places=9)
        self.assertTrue(0.0 <= r.fill_rate <= 1.0)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            simulate([], "base-stock", {"S": 10})
        with self.assertRaises(ValueError):
            simulate([1], "s-s", {"s": 40, "S": 40})
        with self.assertRaises(ValueError):
            simulate([1], "r-q", {"r": 10, "Q": 0})
        with self.assertRaises(ValueError):
            simulate([1], "nope", {})
        with self.assertRaises(ValueError):
            simulate([-1], "base-stock", {"S": 10})

    def test_compare_sorted_by_cost(self):
        demand = generate_demand("poisson", 20, 365, seed=42)
        results = compare_policies(
            demand,
            [("base-stock", {"S": 90}), ("s-s", {"s": 60, "S": 110}),
             ("r-q", {"r": 70, "Q": 100})],
            lead_time=3, initial_inventory=80, holding_cost=0.05,
            shortage_cost=5.0, order_cost=25.0)
        costs = [r.total_cost for r in results]
        self.assertEqual(costs, sorted(costs))
        self.assertEqual({r.policy for r in results}, {"base-stock", "s-s", "r-q"})


class TestCLI(unittest.TestCase):
    def run_cli(self, argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_eoq_json(self):
        code, out = self.run_cli(
            ["eoq", "--demand", "12000", "--order-cost", "75",
             "--holding-cost", "2.5", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertAlmostEqual(data["order_quantity"], math.sqrt(720000), places=6)

    def test_global_json_flag_before_subcommand(self):
        code, out = self.run_cli(
            ["--json", "newsvendor", "--mean", "200", "--sd", "40",
             "--price", "50", "--cost", "20", "--salvage", "5"])
        self.assertEqual(code, 0)
        self.assertAlmostEqual(json.loads(out)["critical_fractile"], 2 / 3, places=9)

    def test_abc_text(self):
        code, out = self.run_cli(
            ["abc", "--item", "widget:1000:50", "--item", "gadget:10:1"])
        self.assertEqual(code, 0)
        self.assertIn("widget", out)
        self.assertIn("A", out)

    def test_simulate_and_compare(self):
        code, out = self.run_cli(["simulate", "--policy", "r-q", "--periods", "90"])
        self.assertEqual(code, 0)
        self.assertIn("fill rate", out)
        code, out = self.run_cli(["compare", "--periods", "90", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 3)

    def test_demo_runs(self):
        code, out = self.run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("EOQ", out)
        self.assertIn("Cheapest:", out)

    def test_bad_input_returns_2(self):
        code, _ = self.run_cli(
            ["eoq", "--demand", "-5", "--order-cost", "75", "--holding-cost", "2.5"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
