# EE608 Household Battery Scheduling

Junbo Wang

This project studies when a home battery should charge from the grid and when it should power the home. The experiments use measured household demand to compare a simple tariff rule, value feedback, and two methods that protect part of the savings already earned.

## Download and run

Download [EE608-with-data.zip](https://github.com/szzddxwang/EE608/releases/latest/download/EE608-with-data.zip) from GitHub Releases. It contains the code and all three prepared data files used in the project, so you can run the experiments right after installing the dependencies. The package is about 280 MB.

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

## Programs

- `main.py` runs the selected study.
- `controller.py` handles charging, discharging, and the savings rules.
- `data.py` loads demand, sets the tariff periods, and uses earlier days to build the load history.
- `experiments.py` runs the comparisons and parameter studies.
- `plots.py` summarizes the results and draws the figures.
- `prepare_data.py` downloads and prepares the input files.

## Data credits

- [AMPds2 electricity data](https://doi.org/10.7910/DVN/FIE0S4) by Makonin et al. The ZIP includes the full electricity table in gzip format. [Source paper](https://doi.org/10.1038/sdata.2016.37) · [License](https://creativecommons.org/licenses/by/4.0/)
- [UMass Smart*](https://traces.cs.umass.edu/docs/traces/smartstar/) by Barker et al. The ZIP includes the complete 2016 days used in the project. [License](https://creativecommons.org/licenses/by/4.0/)
