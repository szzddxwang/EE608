"""Download the public load records and prepare the study inputs."""

import argparse
import gzip
import io
from pathlib import Path
import re
import shutil
import tarfile
import urllib.request

import numpy as np
import pandas as pd

from data import ROOT

SMART = "https://lass.cs.umass.edu/smarttraces/2017/"
AMPDS = "https://dataverse.harvard.edu/api/access/datafile/2741425?format=original"


def download(url, path):
    if path.exists():
        return path
    partial = path.with_suffix(path.suffix + ".part")
    print("Downloading", path.name, flush=True)
    request = urllib.request.Request(url, headers={"User-Agent": "EE608-data-download"})
    try:
        with urllib.request.urlopen(request, timeout=120) as source, partial.open("wb") as target:
            shutil.copyfileobj(source, target)
        partial.replace(path)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    return path


def complete_days(frame):
    frame = frame.set_index("time")
    dates, loads = [], []
    for date, day in frame.groupby(frame.index.normalize()):
        clock = day.index.hour * 60 + day.index.minute
        if (
            len(day) == 1440
            and np.array_equal(clock, np.arange(1440))
            and not day.index.has_duplicates
            and np.isfinite(day.kw).all()
            and (day.kw >= 0).all()
        ):
            dates.append(str(date.date()))
            loads.append(day.kw.to_numpy())
    return np.asarray(dates), np.asarray(loads, dtype=np.float64)


def apartments(raw):
    output = ROOT / "data/smartstarMinuteDays.npz"
    if output.exists():
        return
    source = download(SMART + "apartment-electrical.tar.gz", raw / "apartment-electrical.tar.gz")
    arrays = {}
    with tarfile.open(source, "r|gz") as archive:
        for member in archive:
            match = re.fullmatch(r"apartment/2016/Apt(\d+)_2016.csv", member.name)
            if not match:
                continue
            frame = pd.read_csv(
                io.BytesIO(archive.extractfile(member).read()),
                header=None, names=["time", "kw"], dtype={"kw": np.float64}, parse_dates=["time"],
            )
            house = f"Smart{int(match.group(1)):03d}"
            arrays[house + "_dates"], arrays[house + "_load"] = complete_days(frame)
            print("Prepared", house, flush=True)
    np.savez_compressed(output, **arrays)


def homes(raw):
    output = ROOT / "data/smartstarHomesMinuteDays.npz"
    if output.exists():
        return
    arrays = {}
    for home in ["HomeA", "HomeB", "HomeC", "HomeD", "HomeF", "HomeG", "HomeH"]:
        source = download(SMART + home + "-electrical.tar.gz", raw / (home + "-electrical.tar.gz"))
        meters, generation = [], False
        with tarfile.open(source, "r|gz") as archive:
            for member in archive:
                match = re.fullmatch(home + r"/2016/" + home + r"-meter(\d+)_2016.csv", member.name)
                if not match:
                    continue
                frame = pd.read_csv(io.BytesIO(archive.extractfile(member).read()), usecols=[0, 1, 2])
                generation |= bool((frame.iloc[:, 2].abs() > 1e-9).any())
                if (frame.iloc[:, 1] > 0).any():
                    meters.append((int(match.group(1)), frame.iloc[:, :2].copy()))
        # Use the first active aggregate meter and exclude homes with generation.
        if generation or not meters:
            continue
        _, frame = min(meters, key=lambda item: item[0])
        frame.columns = ["time", "kw"]
        frame["time"] = pd.to_datetime(frame.time)
        arrays[home + "_dates"], arrays[home + "_load"] = complete_days(frame)
        print("Prepared", home, flush=True)
    np.savez_compressed(output, **arrays)


def canadian(raw, supplied):
    output = ROOT / "data/Canada.csv.gz"
    if output.exists():
        return
    source = Path(supplied) if supplied else download(AMPDS, raw / "Electricity_P.csv")
    columns = pd.read_csv(source, nrows=0).columns
    if not {"UNIX_TS", "WHE"}.issubset(columns):
        raise ValueError("Please use the AMPds2 Electricity_P.csv file with UNIX_TS and WHE columns.")
    with source.open("rb") as stream, gzip.open(output, "wb") as target:
        shutil.copyfileobj(stream, target)
    print("Prepared Canadian load", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Prepare public measured-load data")
    parser.add_argument("--dataset", choices=["ampds", "apartments", "homes", "all"], default="all")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--ampds-file", help="Local Electricity_P.csv if Dataverse blocks downloads")
    args = parser.parse_args()
    (ROOT / "data").mkdir(exist_ok=True)
    args.raw_dir.mkdir(parents=True, exist_ok=True)
    if args.dataset in ["ampds", "all"]:
        canadian(args.raw_dir, args.ampds_file)
    if args.dataset in ["apartments", "all"]:
        apartments(args.raw_dir)
    if args.dataset in ["homes", "all"]:
        homes(args.raw_dir)


if __name__ == "__main__":
    main()
