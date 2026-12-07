"""Load the supplied minute data and build past-only operating-day histories."""

from pathlib import Path
from functools import lru_cache
from datetime import date, timedelta
from dateutil.easter import easter
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def ontario_holidays(year):

    def monday(month, which):
        first = date(year, month, 1)
        return first + timedelta(days=(7 - first.weekday()) % 7 + 7 * (which - 1))

    holidays = {
        date(year, 1, 1),
        monday(2, 3),
        easter(year) - timedelta(days=2),
        date(year, 5, 24) - timedelta(days=date(year, 5, 24).weekday()),
        date(year, 7, 1),
        monday(8, 1),
        monday(9, 1),
        monday(10, 2),
        date(year, 12, 25),
        date(year, 12, 26),
    }
    observed = set(holidays)
    for day in sorted(holidays):
        if day.weekday() >= 5:
            substitute = day + timedelta(days=1)
            while substitute.weekday() >= 5 or substitute in observed:
                substitute += timedelta(days=1)
            observed.add(substitute)
    return observed


def energy_prices(timestamps, plan="ULO", delivery_per_kwh=0.0):
    times = pd.DatetimeIndex(timestamps)
    hours = times.hour.to_numpy()
    holidays = set().union(*(ontario_holidays(year) for year in np.unique(times.year)))
    rest_day = np.array([t.weekday() >= 5 or t.date() in holidays for t in times])
    if plan == "ULO":
        rates = np.full(len(times), 0.146)
        rates[rest_day] = 0.091
        rates[~rest_day & (hours >= 16) & (hours < 21)] = 0.377
        rates[(hours >= 23) | (hours < 7)] = 0.037
    elif plan == "TOU":
        rates = np.full(len(times), 0.091)
        daytime = ~rest_day & (hours >= 7) & (hours < 19)
        rates[daytime] = 0.146
        summer = (times.month.to_numpy() >= 5) & (times.month.to_numpy() <= 10)
        summer_peak = summer & (hours >= 11) & (hours < 17)
        winter_peak = ~summer & ((hours >= 7) & (hours < 11) | (hours >= 17) & (hours < 19))
        rates[daytime & (summer_peak | winter_peak)] = 0.189
    else:
        raise ValueError(plan)
    return rates + delivery_per_kwh


def full_canadian_days():
    source = pd.read_csv(ROOT / "data/Canada.csv.gz", usecols=["UNIX_TS", "WHE"])
    timestamps = pd.to_datetime(source.UNIX_TS, unit="s", utc=True).dt.tz_convert(
        "America/Vancouver"
    )
    frame = pd.DataFrame(
        {"load": source.WHE.to_numpy(dtype=float) / 1000},
        index=pd.DatetimeIndex(timestamps),
    )
    labels = (frame.index.tz_localize(None) - pd.Timedelta(hours=7)).normalize()
    days = []
    for label, group in frame.groupby(labels):
        start = pd.Timestamp(label + pd.Timedelta(hours=7)).tz_localize("America/Vancouver")
        stop = pd.Timestamp(label + pd.Timedelta(days=1, hours=7)).tz_localize(
            "America/Vancouver"
        )
        expected = int((stop - start).total_seconds() / 60)
        if (
            len(group) != expected
            or group.index[0] != start
            or group.index[-1] != stop - pd.Timedelta(minutes=1)
        ):
            continue
        clock = (group.index.hour.to_numpy() - 7) % 24 * 60 + group.index.minute.to_numpy()
        template = (
            pd.Series(group.load.to_numpy(), index=clock)
            .groupby(level=0)
            .mean()
            .reindex(np.arange(1440))
        )
        template = template.interpolate(limit_direction="both").to_numpy()
        days.append(
            {
                "date": str(label.date()),
                "actual": group.load.to_numpy(),
                "timestamps": group.index,
                "clock": clock,
                "template": template,
            }
        )
    return days


def example_for_day(days, index):
    day = days[index]
    current = pd.Timestamp(day["date"])
    candidates = [
        d
        for d in days[:index]
        if (pd.Timestamp(d["date"]).weekday() >= 5) == (current.weekday() >= 5)
    ]
    candidates = candidates[-12:]
    return {
        "date": day["date"],
        "actual": day["actual"],
        "history": np.array([d["template"][day["clock"]] for d in candidates]),
    }


@lru_cache(maxsize=1)
def apartment_profiles():
    source = np.load(ROOT / "data/smartstarMinuteDays.npz")
    return {
        key[:-6]: (source[key], source[key[:-6] + "_load"])
        for key in sorted(source.files)
        if key.endswith("_dates")
    }


def operating_examples(dates, loads):
    dates = pd.to_datetime(dates)
    examples = []
    for i in range(30, len(dates) - 1):
        if dates[i + 1] - dates[i] != pd.Timedelta(days=1):
            continue
        same = np.flatnonzero(
            (np.arange(len(dates)) < i)
            & ((dates.dayofweek >= 5) == (dates[i].dayofweek >= 5))
        )
        past = same[-12:] if len(same) >= 6 else np.arange(max(0, i - 12), i)
        actual = np.r_[loads[i, 420:], loads[i + 1, :420]].astype(float)
        history = np.concatenate([loads[past, 420:], loads[past, :420]], axis=1).astype(
            float
        )
        examples.append(
            {
                "date": str(dates[i].date()),
                "actual": actual,
                "history": history,
                "history_dates": dates[past].strftime("%Y-%m-%d").tolist(),
                "timestamps": pd.date_range(
                    dates[i] + pd.Timedelta(hours=7), periods=1440, freq="min"
                ),
            }
        )
    return examples


def select_weeks(examples, count=4):
    available = {e["date"] for e in examples}
    starts = [
        e["date"]
        for e in examples
        if all(
            (
                str((pd.Timestamp(e["date"]) + pd.Timedelta(days=k)).date()) in available
                for k in range(7)
            )
        )
    ]
    if not starts:
        return []
    chosen = []
    for position in (
        np.linspace(0, len(starts) - 1, min(count, len(starts))).round().astype(int)
    ):
        candidates = sorted(
            starts,
            key=lambda date: abs(
                (pd.Timestamp(date) - pd.Timestamp(starts[position])).days
            ),
        )
        selected = next(
            (
                date
                for date in candidates
                if all(
                    (
                        abs((pd.Timestamp(date) - pd.Timestamp(old)).days) >= 7
                        for old in chosen
                    )
                )
            ),
            None,
        )
        if selected is not None:
            chosen.append(selected)
    return [
        [str((pd.Timestamp(start) + pd.Timedelta(days=k)).date()) for k in range(7)]
        for start in sorted(chosen)
    ]


@lru_cache(maxsize=1)
def year_examples():
    days = full_canadian_days()
    examples = []
    for index, day in enumerate(days):
        if day["date"].startswith("2013-"):
            example = example_for_day(days, index)
            example["timestamps"] = day["timestamps"]
            examples.append(example)
    return examples


def home_profiles():
    source = np.load(ROOT / "data/smartstarHomesMinuteDays.npz")
    return {
        key[:-6]: (source[key], source[key[:-6] + "_load"])
        for key in sorted(source.files)
        if key.endswith("_dates")
    }
