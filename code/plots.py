"""Summarize simulation costs and draw the project figures."""

import json
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from data import ROOT, energy_prices, year_examples

LABELS = {
    "RuleBased": "Tariff rule",
    "ValueFeedback": "Value feedback",
    "ProtectedValue": "Protected value",
    "ProtectedGreedy": "Protected greedy",
}
COLORS = {
    "RuleBased": "#777777",
    "ValueFeedback": "#d38a22",
    "ProtectedValue": "#2366a8",
    "ProtectedGreedy": "#47916a",
}


def save_figure(fig, name):
    folder = ROOT / "figures"
    folder.mkdir(exist_ok=True)
    fig.tight_layout()
    for suffix in ["png", "pdf"]:
        fig.savefig(folder / (name + "." + suffix), dpi=300, bbox_inches="tight")
    plt.close(fig)


def read(name):
    path = ROOT / "results" / name
    return pd.read_csv(path) if path.exists() else None


def grouped(frame, keys):
    totals = frame.groupby(keys, as_index=False)[["bill", "reference_bill"]].sum()
    totals["saving"] = totals.reference_bill - totals.bill
    totals["reduction_percent"] = 100 * totals.saving / totals.reference_bill
    return totals


def make_results():
    plt.rcParams.update(
        {"font.size": 12, "axes.spines.top": False, "axes.spines.right": False}
    )
    output = ROOT / "results"
    output.mkdir(exist_ok=True)
    summary = {}
    external = read("Households.csv")
    if external is not None:
        totals = grouped(external, ["capacity", "plan", "house", "method"])
        totals.to_csv(output / "HouseholdTotals.csv", index=False)
        summary["households"] = []
        for keys, group in totals.groupby(["capacity", "plan", "method"]):
            summary["households"].append(
                {
                    "capacity": keys[0],
                    "plan": keys[1],
                    "method": keys[2],
                    "mean_percent": group.reduction_percent.mean(),
                    "median_percent": group.reduction_percent.median(),
                    "mean_saving_CAD": group.saving.mean(),
                    "lower_cost_households": int((group.saving > 1e-7).sum()),
                    "higher_cost_households": int((group.saving < -1e-7).sum()),
                }
            )
        fig, axes = plt.subplots(2, 2, figsize=(10, 6), sharex="col")
        methods = ["ProtectedGreedy", "ProtectedValue", "ValueFeedback"]
        for row, capacity in enumerate([12.5, 6.0]):
            for col, plan in enumerate(["TOU", "ULO"]):
                ax = axes[row, col]
                data = [
                    totals.query(
                        "capacity==@capacity and plan==@plan and method==@method"
                    ).reduction_percent.to_numpy()
                    for method in methods
                ]
                boxes = ax.boxplot(
                    data,
                    vert=False,
                    patch_artist=True,
                    tick_labels=[LABELS[method] for method in methods],
                )
                for box, method in zip(boxes["boxes"], methods):
                    box.set_facecolor(COLORS[method])
                    box.set_alpha(0.55)
                ax.axvline(0, color="0.5", lw=0.8)
                ax.grid(axis="x", alpha=0.2)
                ax.set_title(f"{plan}, {capacity:g} kWh / {5 if capacity==12.5 else 2} kW")
                ax.set_xlabel("Household cost reduction (%)")
        save_figure(fig, "ExternalSavings")
    annual = read("Annual.csv")
    if annual is not None:
        totals = grouped(annual, ["plan", "capacity", "method"])
        totals.to_csv(output / "AnnualTotals.csv", index=False)
        summary["annual"] = totals.to_dict(orient="records")
        methods = ["RuleBased", "ProtectedGreedy", "ProtectedValue", "ValueFeedback"]
        names = ["Tariff rule", "Protected\ngreedy", "Protected\nvalue", "Value\nfeedback"]
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
        for ax, plan in zip(axes, ["TOU", "ULO"]):
            values = [
                totals.query(
                    "capacity==12.5 and plan==@plan and method==@method"
                ).bill.iloc[0]
                for method in methods
            ]
            ax.bar(np.arange(4), values, color=[COLORS[method] for method in methods])
            ax.set_xticks(np.arange(4), names, rotation=30, ha="right")
            ax.set_title(plan)
            ax.set_ylabel("Annual energy cost (CAD)")
            ax.set_ylim(0, max(values) * 1.14)
            for index, value in enumerate(values):
                ax.text(index, value + 8, f"{value:.2f}", ha="center", fontsize=9)
        save_figure(fig, "AnnualCosts")
    wear = read("Wear.csv")
    if wear is not None:
        totals = wear.groupby(["cycling", "plan", "method"], as_index=False)[
            ["cost", "reference_cost"]
        ].sum()
        totals["saving"] = totals.reference_cost - totals.cost
        totals.to_csv(output / "WearTotals.csv", index=False)
        summary["wear"] = totals.to_dict(orient="records")
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.3), sharey=True)
        for ax, plan in zip(axes, ["TOU", "ULO"]):
            for method in ["ProtectedGreedy", "ProtectedValue", "ValueFeedback"]:
                values = totals.query("plan==@plan and method==@method").sort_values(
                    "cycling"
                )
                ax.plot(
                    values.cycling,
                    values.saving,
                    "-o",
                    label=LABELS[method],
                    color=COLORS[method],
                )
            ax.axhline(0, color="0.4", lw=0.8)
            ax.set_title(plan)
            ax.set_xlabel("Assumed throughput cost (CAD/kWh)")
            ax.grid(alpha=0.2)
        axes[0].set_ylabel("Annual total-cost saving vs rule (CAD)")
        axes[1].legend(fontsize=10)
        save_figure(fig, "WearSensitivity")
    for filename, keys, label in [
        ("FullHouseholds.csv", ["plan", "house", "method"], "continuous"),
        ("WeeklyReset.csv", ["plan", "house", "method"], "weekly"),
        ("Homes.csv", ["house", "capacity", "plan", "method"], "homes"),
        ("Hardware.csv", ["capacity", "power", "plan", "method"], "hardware"),
        ("SteadyAnnual.csv", ["plan", "capacity", "method"], "steady"),
    ]:
        frame = read(filename)
        if frame is not None:
            totals = grouped(frame, keys)
            totals.to_csv(output / (label.title() + "Totals.csv"), index=False)
            summary[label] = totals.to_dict(orient="records")
    steady = read("SteadyAnnual.csv")
    retention = read("Retention.csv")
    if retention is not None:
        totals = retention.groupby(["plan", "retained"], as_index=False)[
            ["bill", "saving"]
        ].sum()
        totals.to_csv(output / "RetentionTotals.csv", index=False)
        summary["retention"] = totals.to_dict(orient="records")
    if steady is not None:
        cases = grouped(steady, ["plan", "capacity", "method"])
        examples = year_examples()
        finance = []
        for plan in ["TOU", "ULO"]:
            no_battery = sum(
                energy_prices(example["timestamps"], plan) @ example["actual"] / 60
                for example in examples
            )
            for method in ["RuleBased", "ProtectedValue"]:
                cost = cases.query(
                    "plan==@plan and capacity==12.5 and method==@method"
                ).bill.iloc[0]
                for rate in [0.03, 0.05, 0.08]:
                    annuity = (1 - (1 + rate) ** -15) / rate
                    saving = no_battery - cost
                    finance.append(
                        {
                            "plan": plan,
                            "method": method,
                            "discount_rate": rate,
                            "annual_saving_CAD": saving,
                            "break_even_capital_CAD": saving
                            * annuity
                            / (1 + 0.04 * annuity),
                        }
                    )
        pd.DataFrame(finance).to_csv(output / "Investment.csv", index=False)
        summary["investment"] = finance
    path = output / "Example.npz"
    if path.exists():
        arrays = np.load(path)
        hour = np.arange(len(arrays["load"])) / 60 + 7
        fig, axes = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
        axes[0].plot(hour, arrays["load"], color="0.3", lw=1, label="Measured load")
        axes[0].set_ylabel("Load (kW)")
        axes[0].legend(fontsize=10)
        for method in ["RuleBased", "ValueFeedback", "ProtectedValue"]:
            axes[1].plot(
                np.r_[hour, hour[-1] + 1 / 60],
                arrays[method + "_soc"],
                label=LABELS[method],
                color=COLORS[method],
            )
        axes[1].set_ylabel("Stored energy (kWh)")
        axes[1].legend(ncol=3, fontsize=9)
        for method in ["ValueFeedback", "ProtectedValue"]:
            axes[2].plot(
                hour,
                arrays[method + "_savings"],
                label=LABELS[method],
                color=COLORS[method],
            )
        axes[2].axhline(0, color="0.5", lw=0.8)
        axes[2].set_ylabel("Cumulative saving (CAD)")
        axes[2].legend(fontsize=10)
        axes[2].set_xlabel("Operating-day local hour (24 = midnight)")
        for ax in axes:
            ax.grid(alpha=0.2)
        save_figure(fig, "FeedbackExample")
    (output / "Summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Result tables and figures saved.", flush=True)
