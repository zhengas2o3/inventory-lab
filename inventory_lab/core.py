"""Core inventory models: EOQ/EPQ, newsvendor, safety stock, ABC analysis.

All formulas are textbook closed forms implemented with the standard library
only.  Demand in the stochastic models is assumed normally distributed unless
stated otherwise.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from statistics import NormalDist

_NORM = NormalDist()


def _positive(name: str, value: float, *, allow_zero: bool = False) -> float:
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if allow_zero:
        if value < 0:
            raise ValueError(f"{name} must be >= 0")
    elif value <= 0:
        raise ValueError(f"{name} must be > 0")
    return float(value)


# --------------------------------------------------------------------------- EOQ
@dataclass
class EOQResult:
    order_quantity: float
    orders_per_year: float
    cycle_length_years: float
    ordering_cost_per_year: float
    holding_cost_per_year: float
    purchase_cost_per_year: float
    total_cost_per_year: float
    max_inventory: float
    average_inventory: float

    def to_dict(self) -> dict:
        return asdict(self)


def eoq(annual_demand: float, order_cost: float, holding_cost: float,
        unit_cost: float = 0.0) -> EOQResult:
    """Economic order quantity.

    Q* = sqrt(2 D S / H).  At the optimum the annual ordering cost equals the
    annual holding cost.
    """
    d = _positive("annual_demand", annual_demand)
    s = _positive("order_cost", order_cost)
    h = _positive("holding_cost", holding_cost)
    c = _positive("unit_cost", unit_cost, allow_zero=True)
    q = math.sqrt(2.0 * d * s / h)
    ordering = d / q * s
    holding = q / 2.0 * h
    purchase = d * c
    return EOQResult(
        order_quantity=q,
        orders_per_year=d / q,
        cycle_length_years=q / d,
        ordering_cost_per_year=ordering,
        holding_cost_per_year=holding,
        purchase_cost_per_year=purchase,
        total_cost_per_year=ordering + holding + purchase,
        max_inventory=q,
        average_inventory=q / 2.0,
    )


def eoq_total_cost(annual_demand: float, order_cost: float, holding_cost: float,
                   quantity: float, unit_cost: float = 0.0) -> float:
    """Annual cost of ordering a fixed quantity Q (not necessarily optimal)."""
    d = _positive("annual_demand", annual_demand)
    s = _positive("order_cost", order_cost)
    h = _positive("holding_cost", holding_cost)
    q = _positive("quantity", quantity)
    c = _positive("unit_cost", unit_cost, allow_zero=True)
    return d / q * s + q / 2.0 * h + d * c


def epq(annual_demand: float, setup_cost: float, holding_cost: float,
        production_rate: float, unit_cost: float = 0.0) -> EOQResult:
    """Economic production quantity (finite replenishment rate).

    Q* = sqrt(2 D S / (H (1 - d/p))) where d and p are annual demand and
    production rates.  Inventory peaks at Q (1 - d/p) because stock is
    consumed while it is being produced.
    """
    d = _positive("annual_demand", annual_demand)
    s = _positive("setup_cost", setup_cost)
    h = _positive("holding_cost", holding_cost)
    p = _positive("production_rate", production_rate)
    c = _positive("unit_cost", unit_cost, allow_zero=True)
    if p <= d:
        raise ValueError("production_rate must exceed annual_demand")
    rho = d / p
    q = math.sqrt(2.0 * d * s / (h * (1.0 - rho)))
    max_inv = q * (1.0 - rho)
    ordering = d / q * s
    holding = max_inv / 2.0 * h
    purchase = d * c
    return EOQResult(
        order_quantity=q,
        orders_per_year=d / q,
        cycle_length_years=q / d,
        ordering_cost_per_year=ordering,
        holding_cost_per_year=holding,
        purchase_cost_per_year=purchase,
        total_cost_per_year=ordering + holding + purchase,
        max_inventory=max_inv,
        average_inventory=max_inv / 2.0,
    )


# --------------------------------------------------------------------- newsvendor
def normal_loss(z: float) -> float:
    """Standard normal loss function L(z) = E[(Z - z)+] = phi(z) - z (1 - Phi(z))."""
    return _NORM.pdf(z) - z * (1.0 - _NORM.cdf(z))


@dataclass
class NewsvendorResult:
    critical_fractile: float
    z: float
    order_quantity: float
    expected_sales: float
    expected_shortage: float
    expected_leftover: float
    expected_profit: float
    in_stock_probability: float

    def to_dict(self) -> dict:
        return asdict(self)


def newsvendor(mean_demand: float, sd_demand: float, price: float,
               unit_cost: float, salvage_value: float = 0.0) -> NewsvendorResult:
    """Single-period (newsvendor) model with normal demand.

    Underage cost Cu = price - cost, overage cost Co = cost - salvage.
    The optimal quantity is the critical fractile Cu / (Cu + Co) quantile of
    demand.  Expected shortage uses the normal loss function.
    """
    mu = _positive("mean_demand", mean_demand, allow_zero=True)
    sigma = _positive("sd_demand", sd_demand)
    p = _positive("price", price)
    c = _positive("unit_cost", unit_cost, allow_zero=True)
    v = _positive("salvage_value", salvage_value, allow_zero=True)
    if p <= c:
        raise ValueError("price must exceed unit_cost")
    if v >= c:
        raise ValueError("salvage_value must be below unit_cost")
    cu = p - c
    co = c - v
    fractile = cu / (cu + co)
    z = _NORM.inv_cdf(fractile)
    q = mu + z * sigma
    shortage = sigma * normal_loss(z)
    leftover = shortage + q - mu
    sales = mu - shortage
    profit = p * sales + v * leftover - c * q
    return NewsvendorResult(
        critical_fractile=fractile,
        z=z,
        order_quantity=q,
        expected_sales=sales,
        expected_shortage=shortage,
        expected_leftover=leftover,
        expected_profit=profit,
        in_stock_probability=_NORM.cdf(z),
    )


# ------------------------------------------------------------------ safety stock
@dataclass
class SafetyStockResult:
    service_level: float
    z: float
    lead_time_demand_mean: float
    lead_time_demand_sd: float
    safety_stock: float
    reorder_point: float
    expected_shortage_per_cycle: float

    def to_dict(self) -> dict:
        return asdict(self)


def safety_stock(mean_daily_demand: float, sd_daily_demand: float,
                 lead_time_days: float, service_level: float = 0.95,
                 sd_lead_time_days: float = 0.0) -> SafetyStockResult:
    """Safety stock and reorder point for a target cycle service level.

    Lead-time demand variance combines demand and lead-time variability:
    Var = L * sigma_d^2 + d^2 * sigma_L^2 (independent demand and lead time).
    """
    d = _positive("mean_daily_demand", mean_daily_demand)
    sd = _positive("sd_daily_demand", sd_daily_demand, allow_zero=True)
    lead = _positive("lead_time_days", lead_time_days)
    sd_lead = _positive("sd_lead_time_days", sd_lead_time_days, allow_zero=True)
    if not 0.0 < service_level < 1.0:
        raise ValueError("service_level must be in (0, 1)")
    var = lead * sd ** 2 + d ** 2 * sd_lead ** 2
    sd_lt = math.sqrt(var)
    z = _NORM.inv_cdf(service_level)
    ss = z * sd_lt
    return SafetyStockResult(
        service_level=service_level,
        z=z,
        lead_time_demand_mean=d * lead,
        lead_time_demand_sd=sd_lt,
        safety_stock=ss,
        reorder_point=d * lead + ss,
        expected_shortage_per_cycle=sd_lt * normal_loss(z),
    )


def fill_rate(order_quantity: float, sd_lead_time_demand: float,
              reorder_point: float, mean_lead_time_demand: float) -> float:
    """Type-2 service level (fill rate) of a continuous-review (r, Q) policy.

    fill rate = 1 - E[shortage per cycle] / Q, with the expected shortage
    from the normal loss function at z = (r - mu_L) / sigma_L.
    """
    q = _positive("order_quantity", order_quantity)
    sigma = _positive("sd_lead_time_demand", sd_lead_time_demand)
    z = (reorder_point - mean_lead_time_demand) / sigma
    return 1.0 - sigma * normal_loss(z) / q


# --------------------------------------------------------------------------- ABC
@dataclass
class ABCItem:
    name: str
    annual_demand: float
    unit_cost: float
    annual_value: float
    value_share: float
    cumulative_share: float
    category: str

    def to_dict(self) -> dict:
        return asdict(self)


def abc_classify(items: list[tuple[str, float, float]],
                 a_cutoff: float = 0.80, b_cutoff: float = 0.95) -> list[ABCItem]:
    """ABC classification by annual usage value (demand x unit cost).

    Items are ranked by annual value; an item is class A while the cumulative
    value share *including* it stays at or below ``a_cutoff`` (the item that
    crosses the cutoff still counts as A if the share before it was below the
    cutoff, the usual convention), then B up to ``b_cutoff``, else C.
    """
    if not items:
        raise ValueError("items must not be empty")
    if not 0.0 < a_cutoff < b_cutoff <= 1.0:
        raise ValueError("cutoffs must satisfy 0 < a_cutoff < b_cutoff <= 1")
    rows = []
    seen: set[str] = set()
    for name, demand, cost in items:
        if name in seen:
            raise ValueError(f"duplicate item name: {name}")
        seen.add(name)
        d = _positive(f"annual_demand[{name}]", demand, allow_zero=True)
        c = _positive(f"unit_cost[{name}]", cost, allow_zero=True)
        rows.append((name, d, c, d * c))
    total = sum(r[3] for r in rows)
    if total <= 0:
        raise ValueError("total annual value must be > 0")
    rows.sort(key=lambda r: (-r[3], r[0]))
    result: list[ABCItem] = []
    cumulative = 0.0
    for name, d, c, value in rows:
        share = value / total
        before = cumulative
        cumulative += share
        if before < a_cutoff:
            category = "A"
        elif before < b_cutoff:
            category = "B"
        else:
            category = "C"
        result.append(ABCItem(name, d, c, value, share, cumulative, category))
    return result
