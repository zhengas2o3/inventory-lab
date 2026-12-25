"""inventory-lab: inventory models and replenishment-policy simulation."""

from .core import (
    ABCItem,
    EOQResult,
    NewsvendorResult,
    SafetyStockResult,
    abc_classify,
    eoq,
    eoq_total_cost,
    epq,
    fill_rate,
    newsvendor,
    normal_loss,
    safety_stock,
)
from .simulate import (
    SimulationResult,
    compare_policies,
    generate_demand,
    simulate,
)

__version__ = "0.1.0"

__all__ = [
    "ABCItem",
    "EOQResult",
    "NewsvendorResult",
    "SafetyStockResult",
    "SimulationResult",
    "abc_classify",
    "compare_policies",
    "eoq",
    "eoq_total_cost",
    "epq",
    "fill_rate",
    "generate_demand",
    "newsvendor",
    "normal_loss",
    "safety_stock",
    "simulate",
]
