"""Command-line interface for inventory-lab."""

from __future__ import annotations

import argparse
import json
import sys

from .core import abc_classify, eoq, epq, fill_rate, newsvendor, safety_stock
from .simulate import compare_policies, generate_demand, simulate


def _emit(data: dict, as_json: bool, lines: list[str]) -> None:
    if as_json:
        print(json.dumps(data, indent=2))
    else:
        print("\n".join(lines))


def _fmt(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"


def cmd_eoq(args) -> int:
    if args.production_rate:
        result = epq(args.demand, args.order_cost, args.holding_cost,
                     args.production_rate, args.unit_cost)
        title = "Economic production quantity (EPQ)"
    else:
        result = eoq(args.demand, args.order_cost, args.holding_cost, args.unit_cost)
        title = "Economic order quantity (EOQ)"
    lines = [
        title,
        f"  order quantity       {_fmt(result.order_quantity)}",
        f"  orders per year      {_fmt(result.orders_per_year)}",
        f"  cycle length (days)  {_fmt(result.cycle_length_years * 365, 1)}",
        f"  max inventory        {_fmt(result.max_inventory)}",
        f"  average inventory    {_fmt(result.average_inventory)}",
        f"  ordering cost / yr   {_fmt(result.ordering_cost_per_year)}",
        f"  holding cost / yr    {_fmt(result.holding_cost_per_year)}",
        f"  purchase cost / yr   {_fmt(result.purchase_cost_per_year)}",
        f"  total cost / yr      {_fmt(result.total_cost_per_year)}",
    ]
    _emit(result.to_dict(), args.json, lines)
    return 0


def cmd_newsvendor(args) -> int:
    result = newsvendor(args.mean, args.sd, args.price, args.cost, args.salvage)
    lines = [
        "Newsvendor (single period, normal demand)",
        f"  critical fractile    {_fmt(result.critical_fractile, 4)}",
        f"  z                    {_fmt(result.z, 4)}",
        f"  order quantity       {_fmt(result.order_quantity)}",
        f"  expected sales       {_fmt(result.expected_sales)}",
        f"  expected shortage    {_fmt(result.expected_shortage)}",
        f"  expected leftover    {_fmt(result.expected_leftover)}",
        f"  expected profit      {_fmt(result.expected_profit)}",
        f"  in-stock probability {_fmt(result.in_stock_probability, 4)}",
    ]
    _emit(result.to_dict(), args.json, lines)
    return 0


def cmd_safety_stock(args) -> int:
    result = safety_stock(args.daily_demand, args.sd_daily, args.lead_time,
                          args.service_level, args.sd_lead_time)
    data = result.to_dict()
    lines = [
        f"Safety stock for {args.service_level:.1%} cycle service level",
        f"  z                         {_fmt(result.z, 4)}",
        f"  lead-time demand mean     {_fmt(result.lead_time_demand_mean)}",
        f"  lead-time demand sd       {_fmt(result.lead_time_demand_sd)}",
        f"  safety stock              {_fmt(result.safety_stock)}",
        f"  reorder point             {_fmt(result.reorder_point)}",
        f"  expected shortage / cycle {_fmt(result.expected_shortage_per_cycle)}",
    ]
    if args.order_quantity:
        rate = fill_rate(args.order_quantity, result.lead_time_demand_sd,
                         result.reorder_point, result.lead_time_demand_mean)
        data["fill_rate"] = rate
        lines.append(f"  fill rate at Q={_fmt(args.order_quantity, 0):>8}    {_fmt(rate, 4)}")
    _emit(data, args.json, lines)
    return 0


def cmd_abc(args) -> int:
    items = []
    for spec in args.item:
        parts = spec.rsplit(":", 2)
        if len(parts) != 3:
            raise ValueError(f"item must be NAME:ANNUAL_DEMAND:UNIT_COST, got {spec!r}")
        items.append((parts[0], float(parts[1]), float(parts[2])))
    rows = abc_classify(items, args.a_cutoff, args.b_cutoff)
    if args.json:
        print(json.dumps([r.to_dict() for r in rows], indent=2))
        return 0
    print(f"{'item':<16}{'demand':>10}{'unit cost':>11}{'annual value':>14}"
          f"{'share':>8}{'cumul.':>8}  class")
    for r in rows:
        print(f"{r.name:<16}{r.annual_demand:>10,.0f}{r.unit_cost:>11,.2f}"
              f"{r.annual_value:>14,.2f}{r.value_share:>8.1%}"
              f"{r.cumulative_share:>8.1%}  {r.category}")
    return 0


def _policy_params(args, policy: str) -> dict:
    if policy == "base-stock":
        return {"S": args.base_stock}
    if policy == "s-s":
        return {"s": args.s, "S": args.big_s}
    return {"r": args.reorder_point, "Q": args.order_quantity}


def _sim_kwargs(args) -> dict:
    return dict(lead_time=args.lead_time, initial_inventory=args.initial,
                holding_cost=args.holding_cost, shortage_cost=args.shortage_cost,
                order_cost=args.order_cost, backorders=args.backorders)


def _demand(args) -> list[int]:
    return generate_demand(args.demand_kind, args.mean_demand, args.periods,
                           seed=args.seed, sd=args.sd_demand)


def _sim_lines(result) -> list[str]:
    return [
        f"  fill rate          {result.fill_rate:.2%} "
        f"({result.filled_immediately}/{result.total_demand})",
        f"  orders placed      {result.orders_placed} ({result.units_ordered} units)",
        f"  average on hand    {_fmt(result.average_on_hand)}",
        f"  stockout periods   {result.stockout_periods}/{result.periods}",
        f"  holding cost       {_fmt(result.holding_cost)}",
        f"  shortage cost      {_fmt(result.shortage_cost)}",
        f"  ordering cost      {_fmt(result.ordering_cost)}",
        f"  total cost         {_fmt(result.total_cost)} "
        f"({_fmt(result.cost_per_period)}/period)",
    ]


def cmd_simulate(args) -> int:
    demand = _demand(args)
    result = simulate(demand, args.policy, _policy_params(args, args.policy),
                      **_sim_kwargs(args))
    lines = [f"Simulation: {args.policy} over {args.periods} periods "
             f"({args.demand_kind} demand, mean {args.mean_demand}, seed {args.seed})"]
    lines += _sim_lines(result)
    _emit(result.to_dict(), args.json, lines)
    return 0


def cmd_compare(args) -> int:
    demand = _demand(args)
    policies = [(name, _policy_params(args, name))
                for name in ("base-stock", "s-s", "r-q")]
    results = compare_policies(demand, policies, **_sim_kwargs(args))
    if args.json:
        print(json.dumps([r.to_dict() for r in results], indent=2))
        return 0
    print(f"Policy comparison on identical demand ({args.periods} periods, "
          f"{args.demand_kind} mean {args.mean_demand}, seed {args.seed}, "
          f"lead time {args.lead_time})")
    print(f"{'policy':<12}{'fill rate':>10}{'orders':>8}{'avg stock':>11}"
          f"{'stockouts':>11}{'total cost':>12}{'cost/period':>13}")
    for r in results:
        print(f"{r.policy:<12}{r.fill_rate:>10.2%}{r.orders_placed:>8}"
              f"{r.average_on_hand:>11.2f}{r.stockout_periods:>11}"
              f"{r.total_cost:>12,.2f}{r.cost_per_period:>13,.2f}")
    print(f"Cheapest: {results[0].policy}")
    return 0


def cmd_demo(args) -> int:
    print("inventory-lab demo (synthetic numbers)")
    print()
    demo_args = argparse.Namespace(
        demand=12000, order_cost=75, holding_cost=2.5, unit_cost=10,
        production_rate=None, json=False)
    cmd_eoq(demo_args)
    print()
    cmd_newsvendor(argparse.Namespace(mean=200, sd=40, price=50, cost=20,
                                      salvage=5, json=False))
    print()
    cmd_safety_stock(argparse.Namespace(
        daily_demand=50, sd_daily=12, lead_time=5, service_level=0.95,
        sd_lead_time=1, order_quantity=500, json=False))
    print()
    cmd_compare(argparse.Namespace(
        demand_kind="poisson", mean_demand=20, sd_demand=None, periods=365,
        seed=42, lead_time=3, initial=60, holding_cost=0.05,
        shortage_cost=5.0, order_cost=25.0, backorders=False,
        base_stock=90, s=60, big_s=110, reorder_point=70, order_quantity=100,
        json=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="inventory-lab",
        description="Inventory models and replenishment-policy simulation "
                    "(EOQ/EPQ, newsvendor, safety stock, ABC, policy simulation).")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, help_text):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="emit JSON")
        return p

    p = add("eoq", "economic order quantity (or EPQ with --production-rate)")
    p.add_argument("--demand", type=float, required=True, help="annual demand")
    p.add_argument("--order-cost", type=float, required=True)
    p.add_argument("--holding-cost", type=float, required=True,
                   help="holding cost per unit per year")
    p.add_argument("--unit-cost", type=float, default=0.0)
    p.add_argument("--production-rate", type=float, default=None,
                   help="annual production rate; switches to the EPQ model")
    p.set_defaults(func=cmd_eoq)

    p = add("newsvendor", "single-period newsvendor model (normal demand)")
    p.add_argument("--mean", type=float, required=True)
    p.add_argument("--sd", type=float, required=True)
    p.add_argument("--price", type=float, required=True)
    p.add_argument("--cost", type=float, required=True)
    p.add_argument("--salvage", type=float, default=0.0)
    p.set_defaults(func=cmd_newsvendor)

    p = add("safety-stock", "safety stock and reorder point")
    p.add_argument("--daily-demand", type=float, required=True)
    p.add_argument("--sd-daily", type=float, required=True)
    p.add_argument("--lead-time", type=float, required=True, help="days")
    p.add_argument("--sd-lead-time", type=float, default=0.0, help="days")
    p.add_argument("--service-level", type=float, default=0.95)
    p.add_argument("--order-quantity", type=float, default=None,
                   help="also report the (r, Q) fill rate for this Q")
    p.set_defaults(func=cmd_safety_stock)

    p = add("abc", "ABC classification by annual usage value")
    p.add_argument("--item", action="append", required=True,
                   metavar="NAME:DEMAND:UNIT_COST")
    p.add_argument("--a-cutoff", type=float, default=0.80)
    p.add_argument("--b-cutoff", type=float, default=0.95)
    p.set_defaults(func=cmd_abc)

    def sim_args(p, with_policy):
        if with_policy:
            p.add_argument("--policy", choices=("base-stock", "s-s", "r-q"),
                           default="s-s")
        p.add_argument("--periods", type=int, default=365)
        p.add_argument("--demand-kind", choices=("constant", "poisson", "normal"),
                       default="poisson")
        p.add_argument("--mean-demand", type=float, default=20.0)
        p.add_argument("--sd-demand", type=float, default=None)
        p.add_argument("--seed", type=int, default=42)
        p.add_argument("--lead-time", type=int, default=3)
        p.add_argument("--initial", type=int, default=0)
        p.add_argument("--holding-cost", type=float, default=0.05,
                       help="per unit per period")
        p.add_argument("--shortage-cost", type=float, default=5.0,
                       help="per unit short")
        p.add_argument("--order-cost", type=float, default=0.0,
                       help="fixed cost per order")
        p.add_argument("--backorders", action="store_true",
                       help="backlog unfilled demand instead of losing it")
        p.add_argument("--base-stock", type=int, default=90, help="S for base-stock")
        p.add_argument("--s", type=int, default=60, help="s for (s, S)")
        p.add_argument("--big-s", type=int, default=110, help="S for (s, S)")
        p.add_argument("--reorder-point", type=int, default=70, help="r for (r, Q)")
        p.add_argument("--order-quantity", type=int, default=100, help="Q for (r, Q)")

    p = add("simulate", "simulate one replenishment policy")
    sim_args(p, with_policy=True)
    p.set_defaults(func=cmd_simulate)

    p = add("compare", "compare base-stock, (s, S) and (r, Q) on identical demand")
    sim_args(p, with_policy=False)
    p.set_defaults(func=cmd_compare)

    p = add("demo", "run a synthetic end-to-end demo")
    p.set_defaults(func=cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "json"):
        args.json = False
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
