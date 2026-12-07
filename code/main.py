"""Run the project simulations and produce the result tables and figures."""

import argparse
from experiments import annual, full_households, homes, households, resolution, sensitivity
from plots import make_results


def main():
    parser = argparse.ArgumentParser(description="Household battery scheduling")
    parser.add_argument(
        "--study",
        choices=["annual", "households", "full", "sensitivity", "homes", "resolution", "figures", "all"],
        default="annual",
    )
    args = parser.parse_args()
    if args.study in ["annual", "all"]:
        annual()
        annual(full=True)
    if args.study in ["households", "all"]:
        households()
    if args.study in ["full", "all"]:
        full_households()
    if args.study in ["sensitivity", "all"]:
        sensitivity()
    if args.study in ["homes", "all"]:
        homes()
    if args.study in ["resolution", "all"]:
        resolution()
    make_results()


if __name__ == "__main__":
    main()
