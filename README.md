# EE608 Household Battery Scheduling

Junbo Wang

This project studies when a home battery should charge from the grid and when it should power the home. The experiments use measured household demand to compare a simple tariff rule, value feedback, and two methods that protect part of the savings already earned.

## Download and run

Download [EE608-with-data.zip](https://github.com/szzddxwang/EE608/releases/download/project-data-v1/EE608-with-data.zip) from GitHub Releases. It contains the code and all three prepared data files used in the project, so you can run the experiments right after installing the dependencies. The package is about 280 MB. See `DATA-SOURCES.md` inside the ZIP for the original sources and file checksums.

Please unzip the package and run these commands from the `EE608` folder. The experiments used Python 3.13.7.

```bash
python -m pip install -r requirements.txt
python code/main.py
```

The default command runs the Canadian annual study. Use `--study all` to run every experiment. It can take several hours.

```bash
python code/main.py --study all
```

For a single study, use `--study` with `annual`, `households`, `full`, `sensitivity`, `homes`, or `resolution`. Use `--study figures` to redraw plots from existing results. Tables go in `results/`, and plots go in `figures/`.

### If you cloned the code

Copy the `data/` folder from the ZIP into the repository. You can also run `python code/prepare_data.py` to download and prepare the original inputs. If the AMPds2 download fails, download `Electricity_P.csv` and give its path to the script. [AMPds2 dataset on Harvard Dataverse](https://doi.org/10.7910/DVN/FIE0S4)

```bash
python code/prepare_data.py --ampds-file "path/to/Electricity_P.csv"
```

## Programs

- `main.py` runs the selected study.
- `controller.py` handles charging, discharging, and the savings rules.
- `data.py` loads demand, sets the tariff periods, and uses earlier days to build the load history.
- `experiments.py` runs the comparisons and parameter studies.
- `plots.py` summarizes the results and draws the figures.
- `prepare_data.py` downloads and prepares the input files.

## Data and assumptions

The annual study uses one Canadian household from AMPds2. The other household tests use 2016 records from UMass Smart*. Both datasets are available under CC BY 4.0. For Smart*, the preparation script keeps complete 1,440-minute days with valid demand readings and excludes additional home channels with recorded generation. [AMPds2 paper](https://doi.org/10.1038/sdata.2016.37), [UMass Smart* data](https://traces.cs.umass.edu/docs/traces/smartstar/)

The reported bills are simulated energy charges. The experiments apply Ontario rates effective November 1, 2026, to the earlier demand records. [Ontario Energy Board rates used in the project](https://www.oeb.ca/newsroom/2026/ontario-energy-board-announces-changes-electricity-prices-households-small-businesses)

The battery charges from the grid and serves household demand. The model assumes constant efficiency, known current demand, and enough time to refill before the operating day ends. Value feedback uses a finite grid of battery energy levels.
