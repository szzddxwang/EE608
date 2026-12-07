"""Run the household, annual and system-sensitivity experiments."""

import time
import numpy as np
import pandas as pd

from controller import Account, Battery, run_feedback_day, value_feedback
from data import (
    ROOT,
    apartment_profiles,
    energy_prices,
    home_profiles,
    operating_examples,
    select_weeks,
    year_examples,
)

METHODS = ["RuleBased", "ValueFeedback", "ProtectedValue", "ProtectedGreedy"]


def configuration(capacity=12.5, power=None, cycling=0.0):
    return Battery(
        capacity,
        (5.0 if capacity == 12.5 else 2.0) if power is None else power,
        float(np.sqrt(0.85)),
        cycling,
    )


def save(rows, name):
    folder = ROOT / "results"
    folder.mkdir(exist_ok=True)
    temporary = folder / (name + ".tmp")
    pd.DataFrame(rows).to_csv(temporary, index=False)
    deadline = time.monotonic() + 10
    while True:
        try:
            temporary.replace(folder / name)
            break
        except PermissionError:
            if time.monotonic() >= deadline:
                raise PermissionError(f"Please close {name} and run the study again.") from None
            time.sleep(0.1)


def episode(examples, plan, cfg, house, number, initial=None, methods=METHODS, sample=None):
    initial = cfg.capacity if initial is None else initial
    states = {method: Account(initial, initial) for method in methods}
    rows = []
    for index, example in enumerate(examples):
        prices = energy_prices(example["timestamps"], plan)
        model = value_feedback(example["history"], prices, cfg)
        for method, state in states.items():
            keep = sample is not None and index == len(examples) // 2
            result = run_feedback_day(
                example["actual"], prices, cfg, method, state, model, keep=keep
            )
            rows.append(
                {
                    "house": house,
                    "capacity": cfg.capacity,
                    "power": cfg.power,
                    "plan": plan,
                    "episode": number,
                    "date": example["date"],
                    "method": method,
                    **{
                        key: value
                        for key, value in result.items()
                        if key not in ["account", "tracks"]
                    },
                }
            )
            if keep:
                sample["load"], sample["prices"] = example["actual"], prices
                for key, values in result["tracks"].items():
                    sample[method + "_" + key] = values
    return rows


def annual(full=False):
    examples = year_examples()
    rows = []
    for plan in ["TOU", "ULO"]:
        for capacity in [12.5, 6.0]:
            cfg = configuration(capacity)
            rows.extend(
                episode(
                    examples,
                    plan,
                    cfg,
                    "Canada2013",
                    0,
                    initial=capacity if full else capacity / 2,
                )
            )
            print("Annual study:", plan, capacity, "full" if full else "half", flush=True)
    save(rows, "SteadyAnnual.csv" if full else "Annual.csv")


def households(profiles=None, name="Households.csv", methods=METHODS):
    profiles = apartment_profiles() if profiles is None else profiles
    rows, sample = [], {}
    for index, (house, (dates, loads)) in enumerate(profiles.items(), 1):
        examples = operating_examples(dates, loads)
        indexed = {example["date"]: example for example in examples}
        for plan in ["TOU", "ULO"]:
            for capacity in [12.5, 6.0]:
                for number, week in enumerate(select_weeks(examples)):
                    selected = [indexed[date] for date in week]
                    keep = (
                        sample
                        if house == "Smart001"
                        and plan == "ULO"
                        and capacity == 12.5
                        and number == 0
                        else None
                    )
                    rows.extend(
                        episode(
                            selected,
                            plan,
                            configuration(capacity),
                            house,
                            number,
                            methods=methods,
                            sample=keep,
                        )
                    )
        if index % 5 == 0 or len(profiles) < 5:
            print("Households:", index, "/", len(profiles), flush=True)
    save(rows, name)
    if sample:
        np.savez_compressed(ROOT / "results/Example.npz", **sample)


def full_households():
    cfg = configuration()
    rows, weekly_rows = [], []
    for index, (house, (dates, loads)) in enumerate(apartment_profiles().items(), 1):
        examples = operating_examples(dates, loads)
        for plan in ["TOU", "ULO"]:
            states, weekly = None, None
            previous, segment, day = None, -1, 0
            for example in examples:
                if previous is None or pd.Timestamp(example["date"]) - pd.Timestamp(
                    previous
                ) != pd.Timedelta(days=1):
                    segment += 1
                    day = 0
                    states = {
                        method: Account(cfg.capacity, cfg.capacity) for method in METHODS
                    }
                    weekly = Account(cfg.capacity, cfg.capacity)
                if day % 7 == 0:
                    weekly.savings = weekly.high_water = 0.0
                prices = energy_prices(example["timestamps"], plan)
                model = value_feedback(example["history"], prices, cfg)
                for method, state in states.items():
                    result = run_feedback_day(
                        example["actual"], prices, cfg, method, state, model
                    )
                    rows.append(
                        {
                            "house": house,
                            "capacity": cfg.capacity,
                            "plan": plan,
                            "episode": segment,
                            "date": example["date"],
                            "method": method,
                            **{
                                key: value
                                for key, value in result.items()
                                if key != "account"
                            },
                        }
                    )
                result = run_feedback_day(
                    example["actual"], prices, cfg, "ProtectedValue", weekly, model
                )
                weekly_rows.append(
                    {
                        "house": house,
                        "capacity": cfg.capacity,
                        "plan": plan,
                        "episode": segment,
                        "budget_period": day // 7,
                        "date": example["date"],
                        "method": "WeeklyReset",
                        **{key: value for key, value in result.items() if key != "account"},
                    }
                )
                previous, day = example["date"], day + 1
        save(rows, "FullHouseholds.csv")
        save(weekly_rows, "WeeklyReset.csv")
        print("Continuous study:", index, "/", 114, flush=True)


def sensitivity():
    examples = year_examples()
    rows = []
    for capacity in [6.0, 12.5]:
        for power in [2.0, 5.0]:
            for plan in ["TOU", "ULO"]:
                cfg = configuration(capacity, power)
                rows.extend(
                    episode(
                        examples,
                        plan,
                        cfg,
                        "Canada2013",
                        0,
                        methods=["RuleBased", "ProtectedValue"],
                    )
                )
    save(rows, "Hardware.csv")
    rows = []
    for cycling in [0.005, 0.01, 0.02, 0.05]:
        for plan in ["TOU", "ULO"]:
            cfg = configuration(cycling=cycling)
            rows.extend(
                episode(examples, plan, cfg, "Canada2013", 0, initial=cfg.capacity / 2)
            )
    save(rows, "Wear.csv")
    rows = []
    cfg = configuration()
    for plan in ["TOU", "ULO"]:
        states = {
            fraction: Account(cfg.capacity / 2, cfg.capacity / 2)
            for fraction in [0.0, 0.5, 1.0]
        }
        for example in examples:
            prices = energy_prices(example["timestamps"], plan)
            model = value_feedback(example["history"], prices, cfg)
            for fraction, state in states.items():
                result = run_feedback_day(
                    example["actual"],
                    prices,
                    cfg,
                    "ProtectedValue",
                    state,
                    model,
                    retained=fraction,
                )
                rows.append(
                    {
                        "plan": plan,
                        "retained": fraction,
                        "date": example["date"],
                        **{key: value for key, value in result.items() if key != "account"},
                    }
                )
    save(rows, "Retention.csv")
    print("System and throughput sensitivities completed", flush=True)


def homes():
    households(
        home_profiles(), "Homes.csv", ["RuleBased", "ValueFeedback", "ProtectedValue"]
    )


def resolution():
    """Compare energy grids on the first seven measured operating days."""
    examples = year_examples()[:7]
    cfg = configuration()
    rows = []
    for nodes in [51, 101, 201, 401]:
        for plan in ["TOU", "ULO"]:
            states = {
                method: Account(cfg.capacity, cfg.capacity)
                for method in ["ValueFeedback", "ProtectedValue"]
            }
            totals = {method: [0.0, 0.0] for method in states}
            model_seconds = 0.0
            for example in examples:
                prices = energy_prices(example["timestamps"], plan)
                # Time value calculations without including data loading.
                started = time.process_time()
                for _ in range(3):
                    model = value_feedback(example["history"], prices, cfg, nodes=nodes)
                model_seconds += (time.process_time() - started) / 3
                for method, state in states.items():
                    result = run_feedback_day(
                        example["actual"], prices, cfg, method, state, model
                    )
                    totals[method][0] += result["bill"]
                    totals[method][1] += result["reference_bill"]
            for method, (bill, reference) in totals.items():
                rows.append(
                    {
                        "nodes": nodes,
                        "plan": plan,
                        "method": method,
                        "first_date": examples[0]["date"],
                        "last_date": examples[-1]["date"],
                        "days": len(examples),
                        "bill": bill,
                        "reference_bill": reference,
                        "saving": reference - bill,
                        "model_ms_per_day": 1000 * model_seconds / len(examples),
                    }
                )
    save(rows, "Resolution.csv")
    print("Energy-grid study completed", flush=True)
