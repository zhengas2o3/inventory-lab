"""Discrete-time simulation of inventory replenishment policies.

Period sequence: (1) orders due this period arrive, (2) demand is realised
and filled from on-hand stock as far as possible (unfilled demand is lost,
or backlogged when ``backorders=True``), (3) the policy reviews the inventory
position (on hand + on order - backorders) and places an order that arrives
``lead_time`` periods later (lead time 0 means it arrives at the start of the
next period, since review happens at period end).

Costs per period: holding on end-of-period on-hand stock, shortage per unit
of demand not filled immediately, and a fixed cost per order placed.
"""

from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass

POLICIES = ("base-stock", "s-s", "r-q")
DEMAND_KINDS = ("constant", "poisson", "normal")


@dataclass
class SimulationResult:
    policy: str
    periods: int
    total_demand: int
    filled_immediately: int
    fill_rate: float
    orders_placed: int
    units_ordered: int
    average_on_hand: float
    max_on_hand: int
    stockout_periods: int
    holding_cost: float
    shortage_cost: float
    ordering_cost: float
    total_cost: float
    cost_per_period: float
    ending_on_hand: int

    def to_dict(self) -> dict:
        return asdict(self)


def generate_demand(kind: str, mean: float, periods: int, seed: int = 42,
                    sd: float | None = None) -> list[int]:
    """Seeded integer demand series (constant / Poisson / rounded normal)."""
    if kind not in DEMAND_KINDS:
        raise ValueError(f"demand kind must be one of {DEMAND_KINDS}")
    if mean < 0:
        raise ValueError("mean demand must be >= 0")
    if periods <= 0:
        raise ValueError("periods must be > 0")
    rng = random.Random(seed)
    if kind == "constant":
        if mean != int(mean):
            raise ValueError("constant demand mean must be an integer")
        return [int(mean)] * periods
    if kind == "poisson":
        # Knuth's algorithm; fine for the modest means used in demos/tests.
        limit = math.exp(-mean)
        series = []
        for _ in range(periods):
            k, p = 0, 1.0
            while True:
                p *= rng.random()
                if p <= limit:
                    break
                k += 1
            series.append(k)
        return series
    sigma = math.sqrt(mean) if sd is None else sd
    if sigma < 0:
        raise ValueError("sd must be >= 0")
    return [max(0, round(rng.gauss(mean, sigma))) for _ in range(periods)]


def _order_quantity(policy: str, inventory_position: int, params: dict) -> int:
    if policy == "base-stock":
        return max(0, params["S"] - inventory_position)
    if policy == "s-s":
        if inventory_position <= params["s"]:
            return max(0, params["S"] - inventory_position)
        return 0
    if policy == "r-q":
        if inventory_position <= params["r"]:
            # Order enough whole lots of Q to lift the position above r.
            lots = (params["r"] - inventory_position) // params["Q"] + 1
            return int(lots * params["Q"])
        return 0
    raise ValueError(f"policy must be one of {POLICIES}")


def validate_policy_params(policy: str, params: dict) -> dict:
    """Check and normalise policy parameters; returns an int-valued dict."""
    if policy not in POLICIES:
        raise ValueError(f"policy must be one of {POLICIES}")
    required = {"base-stock": ("S",), "s-s": ("s", "S"), "r-q": ("r", "Q")}[policy]
    cleaned = {}
    for key in required:
        if key not in params:
            raise ValueError(f"policy {policy} requires parameter {key}")
        value = params[key]
        if int(value) != value:
            raise ValueError(f"parameter {key} must be an integer")
        cleaned[key] = int(value)
    if policy == "base-stock" and cleaned["S"] < 0:
        raise ValueError("S must be >= 0")
    if policy == "s-s" and cleaned["S"] <= cleaned["s"]:
        raise ValueError("S must exceed s for the (s, S) policy")
    if policy == "r-q" and cleaned["Q"] <= 0:
        raise ValueError("Q must be > 0")
    return cleaned


def simulate(demand: list[int], policy: str, params: dict, lead_time: int = 1,
             initial_inventory: int = 0, holding_cost: float = 1.0,
             shortage_cost: float = 10.0, order_cost: float = 0.0,
             backorders: bool = False) -> SimulationResult:
    """Simulate one policy on a fixed demand series (deterministic given input)."""
    params = validate_policy_params(policy, params)
    if not demand:
        raise ValueError("demand series must not be empty")
    if any(d < 0 or int(d) != d for d in demand):
        raise ValueError("demand values must be non-negative integers")
    if lead_time < 0 or int(lead_time) != lead_time:
        raise ValueError("lead_time must be a non-negative integer")
    if initial_inventory < 0:
        raise ValueError("initial_inventory must be >= 0")
    for name, value in (("holding_cost", holding_cost),
                        ("shortage_cost", shortage_cost),
                        ("order_cost", order_cost)):
        if value < 0:
            raise ValueError(f"{name} must be >= 0")

    on_hand = int(initial_inventory)
    backlog = 0
    pipeline: dict[int, int] = {}  # arrival period -> quantity
    total_demand = filled = orders = units = stockouts = 0
    on_hand_sum = max_on_hand = 0
    holding = shortage = ordering = 0.0

    for t, d in enumerate(demand):
        arrived = pipeline.pop(t, 0)
        if arrived:
            on_hand += arrived
            if backlog:
                serve = min(on_hand, backlog)
                on_hand -= serve
                backlog -= serve
        total_demand += d
        fill = min(on_hand, d)
        on_hand -= fill
        filled += fill
        unfilled = d - fill
        if unfilled:
            stockouts += 1
            shortage += unfilled * shortage_cost
            if backorders:
                backlog += unfilled
        holding += on_hand * holding_cost
        on_hand_sum += on_hand
        max_on_hand = max(max_on_hand, on_hand)

        on_order = sum(pipeline.values())
        position = on_hand + on_order - backlog
        qty = _order_quantity(policy, position, params)
        if qty > 0:
            orders += 1
            units += qty
            ordering += order_cost
            arrival = t + max(lead_time, 1)
            pipeline[arrival] = pipeline.get(arrival, 0) + qty

    periods = len(demand)
    total = holding + shortage + ordering
    return SimulationResult(
        policy=policy,
        periods=periods,
        total_demand=total_demand,
        filled_immediately=filled,
        fill_rate=(filled / total_demand) if total_demand else 1.0,
        orders_placed=orders,
        units_ordered=units,
        average_on_hand=on_hand_sum / periods,
        max_on_hand=max_on_hand,
        stockout_periods=stockouts,
        holding_cost=holding,
        shortage_cost=shortage,
        ordering_cost=ordering,
        total_cost=total,
        cost_per_period=total / periods,
        ending_on_hand=on_hand,
    )


def compare_policies(demand: list[int], policies: list[tuple[str, dict]],
                     **kwargs) -> list[SimulationResult]:
    """Run several policies on the *same* demand series, cheapest first."""
    if not policies:
        raise ValueError("policies must not be empty")
    results = [simulate(demand, name, params, **kwargs) for name, params in policies]
    return sorted(results, key=lambda r: r.total_cost)
