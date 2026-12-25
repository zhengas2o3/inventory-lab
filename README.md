# inventory-lab

![Python](https://img.shields.io/badge/python-%3E%3D3.9-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

Inventory models and replenishment-policy simulation in pure Python
(standard library only, zero third-party dependencies): EOQ/EPQ lot sizing,
the newsvendor single-period model, safety stock and reorder points, ABC
classification, and a discrete-time simulator that compares base-stock,
(s, S) and (r, Q) policies on identical seeded demand.

## Features

- **EOQ** — optimal order quantity, cycle length, and the ordering/holding
  cost split; **EPQ** variant for finite production rates, where stock peaks
  at `Q(1 - d/p)` instead of `Q`.
- **Newsvendor** — critical-fractile quantity for normal demand, with
  expected sales, shortage and leftover from the normal loss function, and
  expected profit including salvage value.
- **Safety stock** — reorder point for a target cycle service level,
  combining demand and lead-time variability
  (`Var = L·σ_d² + d²·σ_L²`), expected shortage per cycle, and the (r, Q)
  fill rate (type-2 service level).
- **ABC analysis** — rank items by annual usage value and classify them
  A/B/C with configurable cumulative cutoffs.
- **Policy simulation** — base-stock, (s, S) and (r, Q) policies over
  constant/Poisson/normal demand with a fixed lead time, lost sales or
  backorders, and holding/shortage/ordering costs. `compare` runs all three
  on the *same* demand series so the comparison is fair.
- Text or `--json` output for every subcommand; seeded demand generation so
  every experiment is reproducible.

## Installation

```bash
git clone https://github.com/zhengas2o3/inventory-lab.git
cd inventory-lab
pip install .          # optional; or just run from the checkout
```

Requires Python ≥ 3.9. No third-party packages.

## Quickstart

```bash
python3 -m inventory_lab demo
```

```
inventory-lab demo (synthetic numbers)

Economic order quantity (EOQ)
  order quantity       848.53
  orders per year      14.14
  cycle length (days)  25.8
  max inventory        848.53
  average inventory    424.26
  ordering cost / yr   1,060.66
  holding cost / yr    1,060.66
  purchase cost / yr   120,000.00
  total cost / yr      122,121.32

Newsvendor (single period, normal demand)
  critical fractile    0.6667
  z                    0.4307
  order quantity       217.23
  expected sales       191.20
  expected shortage    8.80
  expected leftover    26.03
  expected profit      5,345.52
  in-stock probability 0.6667

Safety stock for 95.0% cycle service level
  z                         1.6449
  lead-time demand mean     250.00
  lead-time demand sd       56.75
  safety stock              93.34
  reorder point             343.34
  expected shortage / cycle 1.19
  fill rate at Q=     500    0.9976

Policy comparison on identical demand (365 periods, poisson mean 20, seed 42, lead time 3)
policy       fill rate  orders  avg stock  stockouts  total cost  cost/period
r-q             99.92%      74      59.60          1    2,967.65         8.13
s-s             99.21%      120      30.21         13    3,841.35        10.52
base-stock     100.00%      365      29.76          0    9,668.20        26.49
Cheapest: r-q
```

Individual models:

```bash
# EPQ: produce at 20,000/yr against demand of 10,000/yr
python3 -m inventory_lab eoq --demand 10000 --order-cost 50 \
    --holding-cost 2 --production-rate 20000

# ABC classification (NAME:ANNUAL_DEMAND:UNIT_COST)
python3 -m inventory_lab abc --item widget:1000:50 --item gadget:400:10 \
    --item screw:5000:0.2

# Simulate one policy, JSON out
python3 -m inventory_lab simulate --policy s-s --s 60 --big-s 110 \
    --lead-time 3 --initial 80 --order-cost 25 --json
```

As a library:

```python
from inventory_lab import eoq, newsvendor, safety_stock, simulate, generate_demand

print(eoq(12000, 75, 2.5).order_quantity)            # 848.53
print(newsvendor(200, 40, 50, 20, 5).order_quantity) # 217.23
print(safety_stock(50, 12, 5, 0.95, 1).reorder_point)  # 343.34

demand = generate_demand("poisson", 20, 365, seed=42)
result = simulate(demand, "s-s", {"s": 60, "S": 110}, lead_time=3,
                  initial_inventory=80, order_cost=25.0)
print(result.fill_rate, result.total_cost)
```

## Model notes

- Period sequence in the simulator: arrivals → demand → policy review.
  An order placed at the end of period *t* arrives at the start of period
  *t + lead_time* (lead time 0 arrives next period). Shortage cost is charged
  per unit not filled immediately; unfilled demand is lost unless
  `--backorders` is given.
- The newsvendor and safety-stock models assume normally distributed demand;
  expected shortages use the standard normal loss function
  `L(z) = φ(z) − z(1 − Φ(z))`.
- ABC classes use the convention that the item crossing a cutoff still
  belongs to the higher class.

## Project structure

```
inventory-lab/
├── inventory_lab/
│   ├── __init__.py     # public API
│   ├── __main__.py     # python -m inventory_lab
│   ├── core.py         # EOQ/EPQ, newsvendor, safety stock, ABC
│   ├── simulate.py     # demand generation + policy simulation
│   └── cli.py          # argparse CLI (eoq/newsvendor/safety-stock/abc/simulate/compare/demo)
├── tests/
│   └── test_inventory_lab.py
├── pyproject.toml
├── LICENSE
└── README.md
```

## Tests

```bash
python3 -m unittest discover -s tests
```

39 tests, including hand-computed textbook reference values (EOQ/EPQ optima,
critical fractile 2/3, lead-time-demand variance) and hand-traced simulation
runs for each policy.

## Roadmap

- Quantity-discount EOQ and joint replenishment
- (r, Q) parameter optimisation against a fill-rate target
- Stochastic lead times and multi-echelon (serial) simulation
- Perishable inventory with fixed shelf life

## License

MIT — see [LICENSE](LICENSE).
