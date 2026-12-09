# EE608 Household Battery Scheduling

Junbo Wang

This project studies when a home battery should charge from the grid and when it should power the home. The experiments use measured household demand to compare a simple tariff rule, value feedback, and two methods that protect part of the savings already earned.

## Run the project

Please run these commands from the repository folder. The experiments used Python 3.13.7.

```bash
python -m pip install -r requirements.txt
python code/prepare_data.py
python code/main.py
```

The first run downloads about 700 MB of input data. The preparation script reuses files already in `data/`. The default command runs the Canadian annual study. To run all the experiments, use the command below. It can take several hours.

```bash
python code/main.py --study all
```

For a single study, use `--study` with `annual`, `households`, `full`, `sensitivity`, `homes`, or `resolution`. Use `--study figures` to redraw plots from existing results. Tables go in `results/`, and plots go in `figures/`.

If the automatic AMPds2 download fails, download `Electricity_P.csv` and give its path to the preparation script. [AMPds2 dataset on Harvard Dataverse](https://doi.org/10.7910/DVN/FIE0S4)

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
