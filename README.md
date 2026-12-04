# Do egg prices track grocery inflation?

This project asks whether eggs—or another individual grocery product—closely track inflation across groceries overall. It retrieves monthly U.S. Bureau of Labor Statistics (BLS) data, explores price histories, prepares missing observations, and compares individual product inflation with **CPI-U food-at-home inflation**.

The analysis is in [data_exploration.ipynb](data_exploration.ipynb). The [initial research plan](RESEARCH_PLAN.md) explains the broader questions; the implemented cleaning rules reflect subsequent decisions described below.

**Data are not included in this repository.** Download them yourself using the retrieval script. Raw downloads, prepared tables, generated charts, and local environments are excluded by `.gitignore`. The shared notebook has its outputs cleared; running it regenerates its tables and figures.

## Reproduce the analysis

The original environment used **CPython 3.14.0 on macOS**, recorded in [.python-version](.python-version). Run these commands from the repository root after cloning or downloading it:

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-exploration.txt
.venv/bin/python src/retrieve_data.py --download
.venv/bin/python src/prepare_analysis.py
.venv/bin/python src/run_notebook.py
```

Use Python 3.14.0 to match the original interpreter. The commands use the virtual environment directly, so activation is optional. Package installation and the initial BLS download require internet access; preparation and notebook execution use local files.

The final command executes every notebook cell, saves its outputs, and exports the charts. Alternatively, open the notebook in a notebook editor, select `.venv/bin/python` as the kernel, and run all cells in order **after retrieving the data**. The command-line runner creates a temporary kernel definition, so no global kernel registration is required.

The exact installed packages are pinned in [requirements-exploration.txt](requirements-exploration.txt). These pins reflect the original macOS environment. If they cannot be installed on your platform, [requirements-exploration.in](requirements-exploration.in) lists the top-level packages for a platform-specific installation; resolved versions can differ. On Windows, use `py -3.14 -m venv .venv` to create the environment and `.venv\Scripts\python.exe` in place of `.venv/bin/python` in the remaining commands.

`requirements.txt` describes retrieval only: the retrieval script itself uses Python's standard library. Use `requirements-exploration.txt` for the complete workflow.

## What gets generated

| Local path | Contents |
| --- | --- |
| `data/raw/bls/<timestamp>/` | Original API responses, request bodies, a series-configuration snapshot, and a provenance manifest with timestamps and hashes |
| `data/processed/` | Monthly source values in wide and long formats, series metadata, coverage counts, and a retrieval summary |
| `data/analysis/` | Retained and interpolated grocery prices, exclusion and interpolation audits, related CPI indexes, and a preparation manifest |
| `figures/mae_ranking.png` | Historical tracking-error ranking |
| `figures/bananas_eggs_inflation.png` | Two stacked panels: bananas versus grocery CPI above, eggs versus grocery CPI below |

All of these paths are ignored by Git. Your local data remain available after preparation, and source observations are preserved separately from interpolated prices.

The notebook keeps the calculated inflation rates and MAE results in memory. Its executed outputs display those results; it does not export a separate MAE results CSV.

## Data and configuration

[config/series.json](config/series.json) specifies **35 grocery products, 35 related item CPI indexes, and two benchmarks**: food-at-home CPI and all-items CPI. The inventory covers all six major food-at-home groups and is a curated selection rather than a complete food catalog. Some related CPI categories cover more products than their corresponding average-price series.

All series are monthly, not seasonally adjusted, U.S. city averages. Requests cover **1999–2026**, with 1999 retained as a source-data lead-in year. The retrieval endpoint is the latest published month available within those configured years, which can differ across series.

The Python retrieval script calls the [BLS Public Data API](https://www.bls.gov/developers/api_signature_v2.htm) without an API key, splitting the configured inventory into batches of at most 25 series and ten years per request. The current configuration makes nine requests. Each successful download creates a new timestamped snapshot and rebuilds `data/processed/`.

Edit `start_year`, `end_year`, or the series inventory in `config/series.json` to change retrieval. Edit [config/preparation.json](config/preparation.json) to change the preparation window or missingness cutoff. The current preparation starts in January 2000 and ends at the latest saved month.

Definition and methodology references:

- [BLS average-price inventory](https://www.bls.gov/cpi/additional-resources/average-price-publication-list.htm)
- [BLS average-price methodology and product definitions](https://www.bls.gov/cpi/factsheets/average-prices.htm)
- [BLS CPI series definitions](https://download.bls.gov/pub/time.series/cu/cu.series)
- [BLS guidance on calculating percentage changes](https://www.bls.gov/cpi/factsheets/calculating-percent-changes.htm)

## Analysis choices

1. **Filter before filling.** Count both explicit source-missing values and months without returned observations as missing. Exclude grocery products with **more than 20% missing** over the configured preparation window. Products with exactly 20% missing remain eligible.
2. **Interpolate interior product prices.** Use linear interpolation at equal monthly intervals for retained products. Leave leading and trailing gaps missing. Preserve observed prices, original missingness states, footnotes, and flags identifying each interpolated value. CPI indexes are not interpolated.
3. **Calculate annual inflation.** Use `100 × (level[t] / level[t−12] − 1)` for each retained product and both CPI benchmarks. Missing endpoints produce missing rates. The prepared sample begins in January 2000, so annual rates first become available in January 2001; the raw 1999 lead-in is not incorporated into this prepared sample.
4. **Compare with grocery inflation.** For each product, calculate the mean absolute error (MAE) between its annual inflation rate and food-at-home CPI inflation. Every product uses the same months where all retained product rates and the benchmark are available. MAE is measured in **percentage points**; lower means closer tracking.

The notebook's `START`, `END`, and `GROCERY_GROUP` controls affect displays. They do not change the preparation window or the full-history MAE ranking. The ranking includes rates derived from interpolated prices and reports their counts. All-items CPI is displayed for context; food-at-home CPI is the ranking target.

## Reference results and reproducibility limits

The December 4, 2026 run retrieved data through October 2026. The 20% rule retained 27 products, excluded eight, filled 220 interior prices, and left nine edge prices missing. The MAE comparison used 304 common months between January 2001 and May 2026, excluding October 2025 because the CPI comparison was unavailable.

| Product | Historical rank among 27 products | MAE, percentage points |
| --- | ---: | ---: |
| Bananas | 1 | 3.462 |
| Eggs | 27 | 20.516 |

These are retrospective results for the products and preparation choices tested. They do not establish future performance. Period stability, interpolation sensitivity, uncertainty estimates, and held-out evaluation remain future work.

**A fresh download reproduces the workflow, but may produce different numbers.** BLS can revise observations, and later releases within the configured years can extend the sample. Since the original data snapshot is excluded from Git, it cannot be reconstructed exactly from the repository alone.

After making your own download, you can reproduce that local snapshot offline. Find its path in `data/processed/retrieval_summary.json`, then substitute it below:

```bash
.venv/bin/python src/retrieve_data.py --snapshot data/raw/bls/YOUR_SNAPSHOT_DIRECTORY
.venv/bin/python src/prepare_analysis.py
.venv/bin/python src/run_notebook.py
```

The retrieval manifest records request and response hashes; the preparation manifest records configuration, input, output, and script hashes. Keep the relevant local snapshot to reproduce your own run.

## Checks

```bash
.venv/bin/python -m unittest discover -s tests -v
```

These checks cover the missingness cutoff, monthly interpolation, unchanged observations, and missing edge values. Notebook execution also checks source provenance, inflation calculations, common comparison months, and MAE scores.

## Repository contents

| File or directory | Purpose |
| --- | --- |
| `data_exploration.ipynb` | Exploration, preparation, inflation calculations, MAE ranking, and charts |
| `src/retrieve_data.py` | Download BLS data or rebuild source tables from a local snapshot |
| `src/prepare_analysis.py` | Filter and interpolate grocery prices with an audit trail |
| `src/run_notebook.py` | Execute the notebook with the invoking Python interpreter |
| `config/` | Versioned retrieval inventory and preparation settings |
| `tests/` | Preparation checks |
| `RESEARCH_PLAN.md` | Initial research plan |
| `DATA_GUIDE.txt` | Detailed notes for the original local run; snapshot paths mentioned there are not included in Git |

Before committing an executed notebook, clear its outputs so source tables and embedded charts are not included in the shared notebook. Regenerating outputs locally does not change the `.gitignore` rules: the notebook source itself remains a versioned file.
