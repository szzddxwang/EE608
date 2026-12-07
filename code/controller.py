"""Battery scheduling with value feedback and a cumulative-cost constraint."""

from dataclasses import dataclass
import numpy as np

STEP = 1 / 60


@dataclass(frozen=True)
class Battery:
    capacity: float = 12.5
    power: float = 5.0
    eta: float = float(np.sqrt(0.85))
    cycling: float = 0.0


@dataclass
class Account:
    energy: float
    reference_energy: float
    savings: float = 0.0
    high_water: float = 0.0


def price_cycle(prices, cfg):
    if cfg.capacity <= 0 or cfg.power <= 0 or not 0 < cfg.eta <= 1 or cfg.cycling < 0:
        raise ValueError("Invalid battery parameters.")
    prices = np.asarray(prices, dtype=float)
    if (
        prices.ndim != 1
        or not prices.size
        or not np.isfinite(prices).all()
        or prices.min() < 0
    ):
        raise ValueError("Prices must be a nonnegative finite time series.")
    if np.ptp(prices) < 1e-12:
        return None
    cheap, peak = (float(prices.min()), float(prices.max()))
    last_expensive = np.flatnonzero(prices > cheap + 1e-12)[-1]
    tail = int(last_expensive + 1)
    if cfg.eta * cfg.power * (len(prices) - tail) * STEP < cfg.capacity - 1e-10:
        raise ValueError(
            "The final cheapest-price period is too short to refill this battery."
        )
    peaks = np.abs(prices[:tail] - peak) < 1e-12
    future_peaks = np.cumsum(peaks[::-1])[::-1] - peaks
    return {
        "cheap": cheap,
        "peak": peak,
        "tail": tail,
        "peaks": peaks,
        "future_peaks": future_peaks,
        "peak_margin": max(0.0, peak - cfg.cycling - (cheap + cfg.cycling) / cfg.eta**2),
    }


def value_feedback(history, prices, cfg, nodes=101):
    """Approximate the convex value function on an energy grid."""
    cycle = price_cycle(prices, cfg)
    if cycle is None:
        return None
    history = np.asarray(history, dtype=float)
    grid = np.linspace(0.0, cfg.capacity, nodes)
    tail = cycle["tail"]
    values = np.empty((tail + 1, nodes))
    # Settle terminal energy at its cheapest-period replacement cost.
    values[-1] = (cycle["cheap"] + cfg.cycling) * (cfg.capacity - grid) / cfg.eta
    targets = np.empty((tail, 2))
    for minute in range(tail - 1, -1, -1):
        price = prices[minute]
        next_value = values[minute + 1]
        charge_cost = next_value + (price + cfg.cycling) * grid / cfg.eta
        discharge_cost = next_value + (price - cfg.cycling) * cfg.eta * grid
        charge_target = grid[np.flatnonzero(charge_cost <= charge_cost.min() + 1e-11)[0]]
        discharge_target = grid[
            np.flatnonzero(discharge_cost <= discharge_cost.min() + 1e-11)[0]
        ]
        targets[minute] = (charge_target, discharge_target)
        charge_energy = np.minimum(
            np.maximum(charge_target - grid, 0.0), cfg.eta * cfg.power * STEP
        )
        available = np.minimum(cfg.power, history[:, minute, None]) * STEP / cfg.eta
        discharge_energy = np.minimum(np.maximum(grid - discharge_target, 0.0), available)
        next_energy = grid + charge_energy - discharge_energy
        stage = price * (
            charge_energy / cfg.eta - cfg.eta * discharge_energy
        ) + cfg.cycling * (charge_energy / cfg.eta + cfg.eta * discharge_energy)
        future = np.interp(next_energy.ravel(), grid, next_value).reshape(next_energy.shape)
        values[minute] = np.mean(stage + future, axis=0)
    return {"targets": targets}


def proposal(energy, load, targets, cfg):
    charge_target, discharge_target = targets
    charge = min(cfg.power, max(0.0, charge_target - energy) / (cfg.eta * STEP))
    discharge = min(cfg.power, load, max(0.0, energy - discharge_target) * cfg.eta / STEP)
    return (charge, discharge)


def _interval(lower, upper, offset, slope):
    """Intersect an interval with offset + slope * action >= 0."""
    if abs(slope) < 1e-14:
        return (lower, upper) if offset >= -1e-10 else None
    crossing = -offset / slope
    if slope > 0:
        lower = max(lower, crossing)
    else:
        upper = min(upper, crossing)
    return (max(0.0, lower), upper) if upper >= max(0.0, lower) - 1e-08 else None


def protect_action(
    energy,
    reference_next,
    load,
    price,
    cycle,
    future_peaks,
    gain,
    floor,
    reference_discharge,
    requested,
    cfg,
    cost_tolerance=0.0,
):
    cheap, margin = cycle["cheap"], cycle["peak_margin"]
    cc = -(price - cheap) * STEP
    dc = (price - cfg.cycling - (cheap + cfg.cycling) / cfg.eta**2) * STEP
    constant = gain - dc * reference_discharge
    output = min(cfg.eta * reference_next, cfg.power * STEP * future_peaks)
    candidates = []
    for charging in [True, False]:
        maximum = (
            min(cfg.power, max(0.0, cfg.capacity - energy) / (cfg.eta * STEP))
            if charging
            else min(cfg.power, load, max(0.0, energy) * cfg.eta / STEP)
        )
        coefficient = cc if charging else dc
        state_slope = cfg.eta * STEP if charging else -STEP / cfg.eta
        interval = _interval(0.0, maximum, constant - floor + cost_tolerance, coefficient)
        if interval is None:
            continue
        offset = constant - floor - margin * (output - cfg.eta * energy) + cost_tolerance
        slope = coefficient + margin * cfg.eta * state_slope
        interval = _interval(*interval, offset, slope)
        if interval is None:
            continue
        requested_power = requested[0] if charging else requested[1]
        power = min(
            maximum, max(0.0, float(np.clip(requested_power, interval[0], max(interval))))
        )
        charge, discharge = (power, 0.0) if charging else (0.0, power)
        distance = (charge - requested[0]) ** 2 + (discharge - requested[1]) ** 2
        next_gain = constant + cc * charge + dc * discharge
        candidates.append((distance, -next_gain, charge, discharge))
    if not candidates and cost_tolerance == 0.0:
        return protect_action(
            energy,
            reference_next,
            load,
            price,
            cycle,
            future_peaks,
            gain,
            floor,
            reference_discharge,
            requested,
            cfg,
            1e-10,
        )
    if not candidates:
        raise RuntimeError("No feasible battery action for the supplied state.")
    _, _, charge, discharge = min(candidates)
    return charge, discharge, constant + cc * charge + dc * discharge


def run_feedback_day(
    load,
    prices,
    cfg=Battery(capacity=12.5, power=5.0, eta=np.sqrt(0.85), cycling=0.0),
    method="ProtectedValue",
    account=None,
    model=None,
    retained=0.5,
    keep=False,
):
    load, prices = (np.asarray(load), np.asarray(prices))
    if account is None:
        account = Account(cfg.capacity, cfg.capacity)
    initial_energy, initial_reference = (account.energy, account.reference_energy)
    initial_savings = account.savings
    cycle = price_cycle(prices, cfg)
    floor = (
        initial_savings if method == "ProtectedGreedy" else retained * account.high_water
    )
    energy, reference_energy, gain, savings = (
        account.energy,
        account.reference_energy,
        account.savings,
        account.savings,
    )
    bill = reference_bill = throughput = reference_throughput = 0.0
    tracks = {k: [] for k in ["charge", "discharge", "soc", "savings"]}
    if keep:
        tracks["soc"].append(energy)
    for minute, actual in enumerate(load):
        price = prices[minute]
        if cycle is None:
            charge = discharge = reference_charge = reference_discharge = 0.0
        elif minute >= cycle["tail"]:
            reference_charge = min(
                cfg.power, max(0.0, cfg.capacity - reference_energy) / (cfg.eta * STEP)
            )
            charge = min(cfg.power, max(0.0, cfg.capacity - energy) / (cfg.eta * STEP))
            reference_discharge = discharge = 0.0
        else:
            reference_charge = 0.0
            reference_discharge = (
                min(cfg.power, actual, max(0.0, reference_energy) * cfg.eta / STEP)
                if cycle["peaks"][minute] and cycle["peak_margin"] > 0
                else 0.0
            )
            reference_next = reference_energy - reference_discharge * STEP / cfg.eta
            if method == "RuleBased":
                requested = (reference_charge, reference_discharge)
            elif method == "ProtectedGreedy":
                requested = (
                    (0.0, min(cfg.power, actual, max(0.0, energy) * cfg.eta / STEP))
                    if price - cfg.cycling
                    > (cycle["cheap"] + cfg.cycling) / cfg.eta**2 + 1e-12
                    else (0.0, 0.0)
                )
            else:
                requested = proposal(energy, actual, model["targets"][minute], cfg)
            if method in ["ProtectedValue", "ProtectedGreedy"]:
                charge, discharge, gain = protect_action(
                    energy,
                    reference_next,
                    actual,
                    price,
                    cycle,
                    int(cycle["future_peaks"][minute]),
                    gain,
                    floor,
                    reference_discharge,
                    requested,
                    cfg,
                )
            else:
                charge, discharge = requested
                gain += (
                    price - cfg.cycling - (cycle["cheap"] + cfg.cycling) / cfg.eta**2
                ) * (discharge - reference_discharge) * STEP - (
                    price - cycle["cheap"]
                ) * charge * STEP
        energy += cfg.eta * charge * STEP - discharge * STEP / cfg.eta
        reference_energy += (
            cfg.eta * reference_charge * STEP - reference_discharge * STEP / cfg.eta
        )
        grid, reference_grid = (
            actual + charge - discharge,
            actual + reference_charge - reference_discharge,
        )
        bill += price * grid * STEP
        reference_bill += price * reference_grid * STEP
        savings += (
            price * (reference_grid - grid)
            + cfg.cycling * (reference_charge + reference_discharge - charge - discharge)
        ) * STEP
        throughput += (charge + discharge) * STEP
        reference_throughput += (reference_charge + reference_discharge) * STEP
        if keep:
            for key, value in zip(
                ["charge", "discharge", "soc", "savings"],
                [charge, discharge, energy, savings],
            ):
                tracks[key].append(value)
    account.energy, account.reference_energy = (energy, reference_energy)
    account.savings, account.high_water = (savings, max(account.high_water, savings))
    cost = bill + cfg.cycling * throughput
    reference_cost = reference_bill + cfg.cycling * reference_throughput
    result = {
        "bill": bill,
        "reference_bill": reference_bill,
        "cost": cost,
        "reference_cost": reference_cost,
        "bill_saving": reference_bill - bill,
        "saving": reference_cost - cost,
        "cycling": cfg.cycling,
        "cumulative_saving": savings,
        "initial_soc": initial_energy,
        "final_soc": energy,
        "initial_reference_soc": initial_reference,
        "final_reference_soc": reference_energy,
        "floor": floor,
        "throughput": throughput,
        "reference_throughput": reference_throughput,
        "minutes": len(load),
        "account": account,
    }
    if keep:
        result["tracks"] = {k: np.asarray(v) for k, v in tracks.items()}
    return result
