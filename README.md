# Vehicle Delay Under Fixed and Actuated Signal Control in SUMO

**Study authors:** Davud Hashimov (Purdue University) and Ilaha Gadirli (Azerbaijan State University of Economics).

[Read the five-page study](paper/traffic_signal_study.pdf) · [Full findings report](analysis/core_60/findings_report.pdf) · [Scenario results](analysis/core_60/tables/S1_master_scenarios.csv)

We modeled a four-way intersection in Eclipse SUMO to compare equal-split fixed timing, adjusted fixed timing, and detector-based actuated timing. We ran each control method on the same vehicle schedules for 60 scenarios with ten matched seeds, for a total of 1,800 evaluation runs.

Across the equally weighted scenarios, actuated timing reduced mean total delay by 7.86 seconds per vehicle (10.46%) compared with adjusted fixed timing. It had lower mean total delay in 54 of 60 scenarios. The six exceptions all involved turning traffic at the highest scheduled arrival rate. In those cases, extra waiting to enter the simulated road outweighed reductions in delays inside it.

The study covers one synthetic intersection. Total delay here combines SUMO's in-network time loss and the wait to enter the simulated road.

![Paired changes in delay at each scheduled arrival rate](paper/figures/figure_1_arrival_rates.png)

| Files | Contents |
| --- | --- |
| [Paper](paper/) | Final PDF, editable manuscript, figures, and a [numerical evidence sheet](paper/evidence_sheet.md). |
| [Analysis results](analysis/core_60/) | Summary tables, figures, full findings report, and follow-up comparisons. |
| [Core data snapshot](data/core_snapshot/) | Scenario catalog, settings, tuned split selections, extracted metrics for all 1,800 runs, and source report tables. |
| [Simulation](experiments/) and [intersection inputs](intersection/) | SUMO demand generation, signal timing, and vehicle metrics. |
| [Scripts](scripts/) and [tests](tests/) | Simulation batches, analysis, plots, and tests. |

## Reproduce the main analysis

From the repository root, run the following with Python 3. The snapshot contains the inputs required to recompute the core tables without running SUMO.

```sh
python3 scripts/analyze_core.py --root data/core_snapshot --output reproduced/core_60
```

Compare the output with the [published tables](analysis/core_60/tables/) and [overall summary](analysis/core_60/data/grid_summary.json). The [analysis plan](analysis_plan.md) explains the matched comparisons and follow-up checks. The saved follow-up summaries are under [analysis/core_60/data](analysis/core_60/data/).

## Run the simulations

The batch runner uses Linux multiprocessing. Set up Eclipse SUMO 1.28.0 with the pinned dependencies, then run a single scenario or the full batch.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt

python -m experiments run --scenarios core_A_balanced_low --seeds 1
python -m unittest discover -s tests -v
python scripts/run_core_batch.py
```

The full batch also runs 1,620 simulations to choose the adjusted fixed timings on separate seeds. To audit the new batch and reproduce the core tables from it:

```sh
run_dir=$(python -m experiments path)
python scripts/audit_core_results.py --root "$run_dir"
python scripts/analyze_core.py --root "$run_dir" --output reproduced/core_60
```

The [project recap](project_recap.md) documents the demand patterns, timing settings, and metrics. Raw simulator outputs are generated locally under `study_runs/`.
