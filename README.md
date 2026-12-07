# EE608

Household battery scheduling with value feedback and a cumulative-cost constraint.

Author: Junbo Wang

## Setup

Please run the commands from the repository folder. Python 3.13.7 was used for the reported simulations.

```text
python -m pip install -r requirements.txt
python code/prepare_data.py
python code/main.py
```

The preparation step downloads the public measured-load records. It needs about 650 MB of downloads and additional space for the prepared arrays. Existing inputs are reused. If Harvard Dataverse blocks an automated download, please download `Electricity_P.csv` from [AMPds2](https://doi.org/10.7910/DVN/FIE0S4), then run:

```text
python code/prepare_data.py --ampds-file "path/to/Electricity_P.csv"
```

The default simulation runs the Canadian annual study. To run every experiment, please use:

```text
python code/main.py --study all
```

The complete study can take several hours. Individual options are `annual`, `households`, `full`, `sensitivity`, `homes`, and `resolution`. The `figures` option redraws figures from existing results. Tables are saved under `results/` and plots under `figures/`.

## Programs

- `main.py` selects and runs the experiments.
- `controller.py` implements the tariff rule, value feedback, and the two protected controllers.
- `data.py` loads demand and builds histories using earlier dates only. It also defines tariff periods and holiday rules.
- `experiments.py` runs the annual, household, and parameter studies.
- `plots.py` produces the result summaries and plots.
- `prepare_data.py` downloads the source records and prepares complete minute profiles.

## Data and assumptions

[AMPds2](https://doi.org/10.1038/sdata.2016.37) provides the Canadian household record. [UMass Smart*](https://traces.cs.umass.edu/docs/traces/smartstar/) provides the 2016 apartment and additional home records. Both datasets are available under CC BY 4.0. Smart* preparation retains ordered, complete 1,440-minute days with finite nonnegative demand. Missing minutes are excluded. Home channels with recorded generation are excluded.

The simulations apply [Ontario energy prices effective November 1, 2026](https://www.oeb.ca/newsroom/2026/ontario-energy-board-announces-changes-electricity-prices-households-small-businesses) to historical load profiles. These are tariff-transfer scenarios, not historical bills. The model uses no solar generation or export, constant efficiency, ideal current-load measurements, and a sufficient final cheap-price period for refill. The value calculation uses a finite energy grid. It does not establish a globally optimal stochastic policy.
