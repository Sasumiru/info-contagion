# Information Contagion in EU Banking

This is the code for my MSc dissertation at Heriot-Watt University, *Information Contagion in EU Banking: A Sector-Exposure Similarity Network Approach*.

It builds a network of 107 EU and EEA banks. Two banks are linked by how similar their corporate lending is across sectors. Each bank is then shocked in turn, and the code tracks how far the bad news spreads.

## Data

The input files go in the `data/` folder.

| File | Where to get it |
|---|---|
| `tr_cre.csv` | Download it from the [EBA EU-wide Transparency Exercise](https://www.eba.europa.eu/risk-and-data-analysis/risk-analysis/eu-wide-transparency-exercise) (June 2025). It is too big for GitHub. |
| `tr_oth.csv` | Download it from the same page (June 2025). It is also too big for GitHub. |
| `TR_Metadata.xlsx` | Already included |
| `SDD.xlsx` | Already included |

## What you need

- Python 3.11
- pandas, numpy, networkx, scipy, matplotlib, scikit-learn and openpyxl


## How to run it

Run the scripts from the main folder, in this order. Everything is saved to `output/`.

```
python datacleaner.py
python networkconstruction.py
python multiround.py
python analysis.py
python extrachecks.py
```

| Order | Script | What it does | Main output |
|---|---|---|---|
| 1 | `datacleaner.py` | Cleans the EBA files. It turns each bank's lending into sector shares and works out how similar every pair of banks is | `bank_sector_shares.csv`, `similarity_matrix.csv`, `bank_metadata.csv` |
| 2 | `networkconstruction.py` | Builds the strong-link network. It then works out the four centrality measures for each bank | `network_metrics.csv` |
| 3 | `multiround.py` | Runs the simulation, with each bank as the trigger once. It also runs the robustness checks and the linear, convex and single-round versions | `reach_exposure_main.csv`, `cascade_rounds_main.csv`, `robustness/`, `variants/` |
| 4 | `analysis.py` | Works out the correlations for each research question. It also makes Figures 4.1 to 4.3 | `rq1_summary.csv`, `rq2_comparisons.csv`, `rq3_correlations.csv`, `figures/` |
| 5 | `extrachecks.py` | Runs the extra checks, like typicality and the 84-bank results. It adds these to the results report | `extra_checks.csv`, `results_report.md` |
| – | `attacksim.py` | This is not run on its own. It only holds the three mapping functions (logistic, linear and convex) that `multiround.py` uses | – |

## Note

Some files use the word "exposure", for example `reach_exposure_main.csv`. This is the same thing that is called **vulnerability** in the dissertation.
