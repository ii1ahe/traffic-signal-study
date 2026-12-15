# Traffic-signal study: recap and reproducible experiment plan

For the next stage, see the [complete evaluation and follow-up plan](analysis_plan.md), including research questions, subgroup tables, figures, statistical comparisons, and further tests.

## 1. What this project is trying to establish

**Main question:** At a simulated four-way intersection, under which traffic conditions does vehicle-actuated control reduce delay compared with both an equal-split fixed-time signal and a fixed-time signal adjusted using separate preparation data? Does an overall improvement come at the expense of one approach or the longest-waiting drivers?

An **approach** means a road bringing vehicles into the intersection: west (W), east (E), north (N), or south (S). A **controller** decides when signal phases change. A **phase** is one combination of green, yellow, and red indications for the different movements.

The current study establishes a reproducible baseline for the longer-term idea of camera-based, reinforcement-learning traffic control. **These experiments do not yet implement AI, reinforcement learning, cameras, vehicle tracking, or edge hardware.** SUMO's actuated controller uses simulated vehicle detectors and rules. It does not learn a policy.

This is a synthetic single-intersection study. It can demonstrate experimental design, coding, analysis, and understanding of limitations for a research application. It cannot establish that a controller will work better across Baku or Istanbul without local observations, calibration, and a larger road network. No claim of research novelty follows from building this framework.

## 2. What we have already done

1. Installed Eclipse SUMO 1.28.0 in the project's `.venv`. SUMO simulates individual vehicles and their interaction with roads, other vehicles, and traffic lights.
2. Created node and edge XML files. Nodes describe junction locations; edges describe directed road sections, lanes, and speed limits.
3. Used `netconvert` to turn those descriptions into a `.net.xml` road network, including connections and signal-controlled movements.
4. Created routes and flows, then loaded the network and traffic through a `.sumocfg` configuration file.
5. Ran fixed-time, actuated, and manually adjusted fixed-time demonstrations and saved vehicle trip information.
6. Compared mean `timeLoss`. In the earlier busy-west demonstration, the results you supplied were 28.98 seconds for fixed time and 24.46 seconds for actuated control, with 450 completed vehicles each. That is about a 15.6% reduction in that particular demonstration, not a general conclusion.
7. Verified the manually adjusted `EW46` program was active. Its north–south green was 38 seconds, followed by 3 seconds yellow; east–west green was 46 seconds, followed by 3 seconds yellow.

The earlier cases were useful learning exercises. A single busy direction and a single run cannot answer the broader study question. The framework below adds controlled comparisons, multiple demand patterns, repeated random inputs, and checks for unfinished traffic. The original `intersection/` files and previous documents are preserved.

## 3. Questions, tests, and evidence

| Study question | Comparison to make | Main evidence |
|---|---|---|
| Q1. Does actuated control reduce typical delay? | Three controllers on exactly the same traffic input | Mean `timeLoss`; mean `timeLoss + departDelay`; paired differences across runs |
| Q2. Does its advantage remain against an adjusted fixed-time plan? | Actuated versus a plan selected using independent preparation seeds | Same delay metrics; disclose chosen green split and tuning procedure |
| Q3. How do speed variation, turns, demand level, and directional imbalance change performance? | Cases A–D, five approach patterns, and three demand levels | Changes in controller differences, queues, and completion rates |
| Q4. What happens during unusual or changing demand? | Surge, directional shift, sparse/empty demand, overload, and arrival-pattern tests | Throughput, queues, pending demand, completion, and surge recovery |
| Q5. Are benefits distributed fairly? | Per-approach and per-movement outcomes | Worst approach's mean `timeLoss`, per-group delay, and 95th-percentile waiting time |

The objectives are to create matched inputs, run all three controllers, extract auditable measurements, quantify variation between repeated runs, and explain when a conclusion is supported or limited. A result showing little improvement or an actuated disadvantage is still a useful finding.

## 4. Controllers and common road layout

All controllers use the same geometry: a central intersection with four 250-metre arms, one incoming and one outgoing lane per arm, and an edge speed limit of 13.89 m/s (approximately 50 km/h). Vehicles share each incoming lane for straight, left, and right movements; there are no dedicated turn lanes. This makes turning traffic capable of blocking following vehicles.

| Controller name in commands | Behavior |
|---|---|
| `fixed` | North–south green 42 s, yellow 3 s, east–west green 42 s, yellow 3 s. The cycle repeats every 90 s. |
| `adjusted` | Same phase sequence and 90-s cycle, but the two green durations are selected separately for each scenario using preparation runs. They remain constant throughout evaluation. |
| `actuated` | SUMO gap-based actuation with automatically generated detectors. Green can last from 5 to 50 s; yellow lasts 3 s. Phase timing responds to detector activity. |

Capital `G` in a signal state means priority green; lowercase `g` means permissive green, where a vehicle may have to yield. Left-turn conflicts therefore matter. The framework checks that the generated phase ordering still matches the intended north–south and east–west movements and that both networks have identical geometry and connections.

The generated layout has no explicit all-red clearance phase and does not model pedestrians, buses, bicycles, lane-changing between multiple incoming lanes, nearby intersections, or camera errors. This is a simulation comparison, not a deployable signal design.

### How adjusted fixed-time control is selected

The candidates for north–south green are **24, 30, 36, 38, 42, 46, 48, 54, and 60 seconds**. East–west receives `84 - north_south_green` seconds. The remaining six seconds are the two yellow phases.

Each candidate runs on preparation seeds **10001, 10002, and 10003**. The selection rule first minimizes the average number of measurement-cohort vehicles that have not completed by the simulation horizon. Among equal values, it minimizes average accrued `timeLoss + departDelay`. Exact ties prefer a split closest to 42/42, then the smaller north–south value. For incomplete trips, the accrued delay is only a lower bound, so tuning under extreme congestion also has limitations.

The chosen split is saved, then evaluated on different seeds, initially **1–10**. An evaluation seed cannot be a preparation seed. For time-varying scenarios, preparation uses the same scenario structure but different random traffic; the selected fixed plan does not change during the evaluation run.

This is a **limited search over green splits**, not a claim of globally optimal fixed-time control. Cycle length and phase order are not optimized. Actuated parameters are held at the documented settings rather than separately tuned. Report this difference when interpreting results.

## 5. Core test matrix

### Factor 1: desired speed and turning movements

| Case | Desired speed | Routes | Purpose |
|---|---|---|---|
| A | Same for every car | Straight only | Controlled reference |
| B | Varies between cars | Straight only | Isolate speed variation |
| C | Same for every car | Straight, left, and right | Isolate turning traffic |
| D | Varies between cars | Straight, left, and right | Combined effects |

**Desired speed** is how fast a driver would like to travel when unobstructed. It is not a command to force the actual speed: vehicles still brake, queue, yield, and slow at turns.

For B and D, each vehicle receives a saved speed factor drawn from a normal distribution with mean 1.0 and standard deviation 0.1, rejecting draws outside 0.8–1.2. The factor multiplies the road speed limit, giving approximately 40–60 km/h desired speeds on the incoming roads. Factors are stored to four decimal places to match SUMO's representation. A and C use factor 1.0. These are assumed driver preferences, not measured local speeds; the upper range includes preferences above the posted limit.

For C and D, each vehicle independently draws its movement with probabilities **70% straight, 15% left, and 15% right**. Actual counts fluctuate and are saved. A and B are straight only. No trips make U-turns.

The car-following model is SUMO's Krauss model, which controls acceleration and safe following. All vehicles have length 5 m, minimum gap 2.5 m, acceleration 2.6 m/s², comfortable deceleration 4.5 m/s², emergency deceleration 9 m/s², and desired following time 1 s. Additional driver noise is set to zero (`sigma=0`), and implicit random speed variation is disabled (`speedDev=0`). Thus the experiment isolates explicitly generated differences; it does not represent every source of real driving variability.

### Factor 2: where traffic comes from

The percentages below apply to total planned demand. Counts are allocated as closely as possible while preserving the exact total, so rounding can slightly alter small samples.

| Pattern ID | West | East | North | South | Why include it? |
|---|---:|---:|---:|---:|---|
| `balanced` | 25% | 25% | 25% | 25% | Equal demand from every approach |
| `one_busy` | 40% | 20% | 20% | 20% | One dominant approach |
| `two_opposite` | 35% | 35% | 15% | 15% | Two busy approaches served by the same green phase |
| `two_adjacent` | 35% | 15% | 35% | 15% | Two busy approaches requiring different green phases |
| `three_busy` | 30% | 30% | 30% | 10% | Three busy approaches and one quieter approach |

At a given demand level, total traffic is held constant across these patterns. This separates **imbalance** from **total volume**. The implementation uses these particular orientations, not every rotation; initial signal phase and finite observation windows can affect orientation comparisons.

### Factor 3: how much traffic arrives

| Level | Total planned vehicles/hour, all approaches combined | Planned measurement-cohort vehicles in 900 s |
|---|---:|---:|
| `low` | 600 | 150 |
| `medium` | 1,600 | 400 |
| `high` | 2,800 | 700 |

These are **provisional experimental settings**, not measured local flow rates or verified capacity categories. Pilot runs should show whether they cover useful operating conditions. Four equally busy approaches are meaningful: balanced traffic at 2,800 veh/h can behave very differently from balanced traffic at 600 veh/h because queues and capacity constraints are nonlinear.

There are **4 cases × 5 patterns × 3 levels = 60 core scenarios**. With three controllers and ten evaluation seeds, that is **1,800 evaluation simulations**, plus **1,620 preparation simulations** (60 × 9 candidate plans × 3 seeds).

### What “random arrivals” means here

All core A–D cases use random scheduled departure times. For each demand segment, the generator first fixes the number of vehicles from the requested hourly rate and segment duration. It then draws uniform random departure times within that segment and assigns the required approach counts in shuffled order. The gaps between vehicles vary.

This is random timing **conditioned on a fixed total count**; it is not a model in which the total number itself follows an unconstrained Poisson distribution. It deliberately keeps demand totals controlled. A “period” is an interarrival gap; under this random model the realized gaps are not constant. An approach with rate q veh/h has a nominal mean gap of `3600/q` seconds.

For the same scenario and seed, every controller reads the exact same saved route file. For A–D with matching pattern, volume, and seed, the scheduled departures and approaches are identical; B/D share speed draws, and C/D share turning draws. A **seed** is a number that reproduces the random choices. Multiple seeds create repeated independent input realizations.

## 6. Supplemental sensitivity and stress tests

These nine tests use case D and balanced medium demand unless specified otherwise. Compare them with `core_D_balanced_medium`, retaining the same seeds where possible.

| Scenario ID | Change | Question |
|---|---|---|
| `extra_left_heavy` | 60% straight, 30% left, 10% right | Does increased left-turn demand change controller performance? |
| `extra_right_heavy` | 60% straight, 10% left, 30% right | Is performance sensitive to the assumed turn proportions? |
| `extra_surge` | Demand rises to 1.75× baseline in the middle third of the measurement window, then returns | How much backlog forms, and does it recover? |
| `extra_direction_shift` | West-heavy demand shifts to north-heavy halfway through measurement, at unchanged total rate | How well does a controller handle changing directional demand? |
| `extra_sparse` | 120 veh/h total | Does actuation avoid unnecessary waiting with very little traffic? |
| `extra_empty_south` | Shares W/E/N/S = 40/30/30/0%, at unchanged total rate | What happens when one approach has no demand? |
| `extra_overload` | 6,000 veh/h total | What happens under deliberately extreme demand? |
| `extra_regular_arrivals` | Even spacing separately on each approach | How sensitive are results to arrival regularity? |
| `extra_grouped_arrivals` | Compress each 30-s interval's arrivals into its first 10 s | How sensitive are results to bursts or groups of arrivals? |

The grouped test is a synthetic burst pattern, not a calibrated model of platoons released by an upstream signal. The regular-arrival streams start together at segment boundaries, so their synchronization is also an assumption.

Ten evaluation seeds add **270 evaluation runs** and **243 preparation runs**. The complete core-plus-extra plan contains **2,070 evaluation runs and 1,863 preparation runs**. Short verification runs described below are separate and do not count toward this evidence.

## 7. Simulation timing and which vehicles count

Default timing is:

1. **Warm-up: 0–300 s.** Traffic starts from an empty network. These vehicles create initial traffic conditions but are excluded from the primary trip cohort.
2. **Measurement: 300–1,200 s.** Vehicles scheduled to enter during these 900 seconds form the measurement cohort, even if congestion delays their actual entry. Queue and throughput observations use this same clock window.
3. **Drain: 1,200–3,000 s.** No more vehicles are scheduled. Existing demand has up to 1,800 additional seconds to complete. This lets trips scheduled near the end of measurement finish.

A **cohort** is a defined group of vehicles followed through their trips. Selecting by scheduled departure, rather than actual departure, prevents the analysis from silently excluding cars held outside the network by congestion.

Trip-cohort delay includes a vehicle's entire simulated journey, including delay after 1,200 s. Queue and throughput metrics cover only the shared measurement window and include any warm-up vehicles still present. These metrics answer related but different questions.

Five minutes of warm-up and fifteen minutes of measurement are starting assumptions, not a demonstrated steady-state condition. Check queue time series and test longer windows before making strong claims, particularly near capacity. The 1-s simulation step is enforced because the extractor expects one queue sample per second.

Congestion-based teleporting is disabled. A teleport is SUMO moving a stuck vehicle out of a traffic situation; that would distort these measurements. Runs with collisions, teleports, or unexpected removals are flagged invalid. SUMO's end-of-simulation marking on unfinished vehicles is treated as censoring, not a collision or successful arrival.

## 8. Measurements and how to interpret them

| Metric | Meaning and unit | Use |
|---|---|---|
| `mean_time_loss_s` | Mean SUMO `timeLoss`, seconds/vehicle: time lost by travelling below the vehicle's ideal speed | Primary trip-delay comparison; includes slowing as well as stopping, not just red-light delay |
| `mean_depart_delay_s` | Mean difference between scheduled and actual entry, seconds | Reveals insertion delays outside the simulated road |
| `mean_total_delay_s` | Mean `timeLoss + departDelay`, seconds/vehicle | Companion primary measure so blocked entry is not ignored |
| `mean_waiting_s` | Mean accumulated time spent essentially stopped during the trip | Stopped-vehicle experience; does not include time waiting to enter |
| `p95_waiting_s` | Waiting-time threshold at or below which at least 95% of cohort vehicles fall, using nearest-rank calculation | Long-wait experience; does not describe the single worst vehicle |
| `mean_duration_s` | Mean actual entry-to-arrival travel time, seconds | Supporting description; routes may differ in length |
| `mean_total_halted`, `max_total_halted` | Mean and maximum count of vehicles moving at ≤0.1 m/s on the four incoming lanes | Queue proxy during measurement; counts cars, not metres |
| `mean_total_pending`, `max_total_pending` | Mean and maximum scheduled-but-not-entered vehicle counts | Detects demand held outside the network |
| `throughput_vph` | All arrivals at route destinations during measurement, scaled to vehicles/hour | Completed service over a common clock window; not stop-line detector flow |
| `completion_fraction` | Fraction of the measurement cohort completed by the final horizon | Whether a complete-cohort delay estimate is available |
| `pending_at_measurement_end`, `active_at_measurement_end` | Vehicles awaiting entry or still travelling at the measurement cutoff | Backlog at a common time |
| Per-approach and per-movement metrics | Delay and completion for W/E/N/S and straight/left/right | Checks who benefits and who loses |
| `worst_approach_mean_time_loss_s` | Largest approach-specific mean delay among approaches with demand | Detects an approach being disadvantaged; reported only for fully completed valid cohorts |
| `phase_changes_in_measurement` | Signal-state switches logged during measurement | Diagnostic for controller behavior; includes yellow transitions |

Waiting time and `timeLoss` overlap; **do not add them together**. Departure delay is separate from `timeLoss`, which is why their sum is useful. Because ideal speed depends on desired speed, use matched controller comparisons within each speed case; do not interpret every cross-case `timeLoss` change as a pure change in physical travel time.

Halted queues exclude vehicles on internal junction lanes and outgoing roads. Pending demand is therefore reported separately, and the queue proxy is not a complete physical jam-length measurement. Vehicle IDs, lane IDs, and speeds are available in the saved FCD output; FCD means floating-car data, a per-time-step record of simulated vehicles. This framework restricts FCD to those fields to reduce output size.

### Unfinished traffic: avoid a misleading average

If any measurement-cohort vehicles have not completed by the final horizon, the complete-cohort delay averages are **null** in JSON and blank in CSV. The framework still records:

- completed, unfinished, uninserted, and removed counts;
- throughput, queues, and pending demand;
- `completed_only_mean_time_loss_s`, explicitly labelled as a diagnostic that can be biased;
- `mean_accrued_delay_lower_bound_s`, the delay accumulated so far, including pending entry time.

An overloaded controller must not look better simply because its slowest vehicles never finished. A lower bound is not a final travel-delay estimate. Comparisons excluded for incomplete or invalid data appear in `excluded_comparisons.csv`.

### Surge recovery

For `extra_surge`, backlog is incoming halted vehicles plus pending entry demand. The code computes a 60-s rolling mean and takes the 95th percentile of the available pre-surge rolling means as a reference threshold. After the surge ends and a full post-surge rolling window is available, recovery is confirmed when that mean stays at or below the threshold for 60 consecutive observations.

`recovery_seconds` measures time from surge end to that confirmation, including the confirmation period. If this never occurs before measurement ends, recovery is reported as not observed, not zero. This is an explicit operational definition, not a universal traffic-engineering recovery standard. The short software-validation settings use 10-s windows instead.

## 9. How conclusions will be drawn

For each scenario and seed, compare controllers using the identical traffic file. The reports calculate `actuated - fixed`, `actuated - adjusted`, and `adjusted - fixed`.

- A negative difference is favorable for delay or queue metrics.
- A positive difference is favorable for completion fraction or throughput.
- Inspect per-approach results before calling an overall reduction beneficial.
- Use throughput, backlog, and censoring evidence when full-cohort delay is unavailable.
- An adjusted plan can perform worse on evaluation inputs than on preparation inputs. Report this rather than retuning on the evaluation runs.

The CSV reports give controller means and standard deviations across valid repetitions. They also give paired mean differences and exploratory 95% bootstrap intervals, obtained by resampling the **run-level paired differences** 2,000 times. Individual cars are not treated as independent experimental replications. Fewer than ten pairs are explicitly marked as pilot results; ten is a starting replication count, not a guarantee of adequate precision. These intervals do not correct for the many simultaneous comparisons across scenarios.

The framework reports each scenario separately. It does not automatically fit a factorial statistical model or make a pooled claim about all traffic. To isolate speed effects, compare the paired controller advantage in B versus A, or D versus C; for turning effects compare C versus A, or D versus B. If making formal claims about these interactions, analyze matched seed-level differences and their uncertainty rather than merely comparing two means or whether separate intervals overlap.

The assumed turn shares, speeds, vehicle behavior, and volumes make the study reproducible. They do not make it locally validated. The left/right sensitivity cases test part of that uncertainty. For a real intersection, collect arrival counts over time, observed turns, speeds, lane geometry, signal timing, and queue/travel-time observations, then calibrate and validate against separate observations.

## 10. Files created and their roles

| File | Purpose |
|---|---|
| `project_recap.md` | This plan, explanations, commands, and limitations |
| `requirements.txt` | SUMO package versions used |
| `experiments/settings.json` | Default study durations, demand levels, speed/turn assumptions, and tuning choices |
| `experiments/validation_settings.json` | Short durations and fewer tuning candidates for software checks only |
| `experiments/scenarios.py` | Defines scenarios and generates saved, matched traffic inputs |
| `experiments/runner.py` | Builds isolated networks, chooses adjusted plans, runs SUMO, and records provenance |
| `experiments/metrics.py` | Reads raw outputs, accounts for every planned vehicle, and calculates measurements |
| `experiments/reporting.py` | Creates CSV summaries and paired comparisons |
| `experiments/__main__.py` | Command-line interface for generating, running, extracting, and reporting |
| `experiments/commands.sh` | Saved shortcuts for common commands |
| `tests/test_experiments.py` | Automated input, metric, and actual-SUMO integration checks |

Each settings/code/SUMO/source-network combination gets a separate fingerprint directory under `study_runs/`. A fingerprint is a short identifier calculated from those inputs. This helps keep results from different experiment versions apart.

Inside a study directory:

```text
provenance.json                         settings, version, source-file hashes
scenario_catalog.json                   all scenario definitions
networks/                               generated controller networks and build logs
demand/evaluation/<scenario>/<seed>/     traffic.rou.xml and demand.json
demand/tuning/<scenario>/<seed>/         separate preparation inputs
tuning/<scenario>/                      candidate scores and selected green split
runs/evaluation/<scenario>/<seed>/<controller>/
    run.sumocfg, signal.add.xml          executable simulation configuration
    run.json, command.json, replay.sh    inputs, exact command, debug replay
    sumo.log                            simulator messages
    tripinfo.xml.gz                     completed and unfinished trip data
    statistics.xml, summary.xml.gz      simulation totals and time-step summaries
    fcd.xml.gz, phases.xml              vehicle observations and signal switches
    vehicles.csv.gz, queues.csv.gz      extracted row-level data
    metrics.json, complete.json         calculated results and integrity receipt
runs/tuning/                            analogous preparation simulation outputs
reports/                                analysis CSVs
```

Files ending `.gz` are compressed to reduce disk usage. Each controller uses the same route-file checksum within a scenario/seed. Cached runs verify recorded inputs and output hashes before reuse. Do not edit generated inputs or raw results in place. Change settings or code and use the newly generated study directory instead; an explicitly different `--output` directory can also start a fresh batch.

`replay.sh` is a debugging record that reruns SUMO in its existing result directory and overwrites raw outputs. Prefer the normal CLI and a fresh output directory for new experiments. Saved configurations contain absolute paths, so moving the project may require generating a fresh batch.

## 11. Commands to execute and retrieve data

Run commands from the project root, not `intersection/`:

```bash
cd "$HOME/Desktop/Purdue SURF"
source .venv/bin/activate
```

SUMO is already installed in this environment. For a fresh environment, the dependency command is:

```bash
python -m pip install -r requirements.txt
```

### A. Inspect the available cases and verify the code

```bash
python -m experiments --help
python -m experiments list --suite core
python -m experiments list --suite extra
bash experiments/commands.sh test
```

### B. Short software checks

```bash
bash experiments/commands.sh smoke
```

This runs six representative scenarios, two evaluation seeds, and all three controllers, with separate short preparation runs. It exercises A–D, turns, overload, and a surge. It uses `validation_settings.json` and saves under `study_runs/validation/`. Its short timings are for checking code, not for drawing the study's conclusions.

### C. Generate inputs without running simulations

```bash
python -m experiments generate --scenarios core_D_balanced_medium --seeds 1 2 3
```

This prints the study location and saves traffic inputs for inspection.

### D. Start with a full-duration pilot

```bash
bash experiments/commands.sh pilot
```

This runs `core_D_balanced_medium` for seeds 1–3 using the default study timing and all three controllers. Choosing the adjusted plan happens automatically. Repeating the command reuses verified completed runs rather than creating duplicate observations.

For a different individual case:

```bash
python -m experiments run --scenarios core_D_one_busy_medium --seeds 1 2 3
```

For only fixed and actuated controllers during debugging:

```bash
python -m experiments run --scenarios core_A_balanced_low --seeds 1 --controllers fixed actuated
```

### E. Run the study batches

After reviewing the pilot demand levels, queues, durations, and assumptions:

```bash
bash experiments/commands.sh core
bash experiments/commands.sh extra
```

These commands run ten evaluation seeds per case and save the preparation runs too. FCD output grows with vehicles and simulated time; inspect the pilot's disk use before a large batch. The commands resume from verified completed runs after interruption. A partially written run without a completion receipt is rerun.

### F. Rebuild reports or re-extract raw data

For the current default-settings study:

```bash
STUDY_RUN_DIR="$(python -m experiments path)"
python -m experiments summarize --root "$STUDY_RUN_DIR"
python -m experiments extract --root "$STUDY_RUN_DIR"
```

`summarize` reads saved metrics and rewrites reports. `extract` reads raw trip/FCD/statistics/phase outputs, recalculates measurements, then rewrites reports. The shortcut below performs extraction and reporting:

```bash
bash experiments/commands.sh report
```

For the short validation batch, use its settings and output location:

```bash
VALIDATION_RUN_DIR="$(python -m experiments path --settings experiments/validation_settings.json --output study_runs/validation)"
python -m experiments summarize --root "$VALIDATION_RUN_DIR"
```

If code/settings changed after an older study, use that study's original printed directory with `--root`; `path` identifies the current combination. Avoid overwriting published analyses using a changed extractor without documenting the change.

### G. Open or print the measurements

Open the CSVs in LibreOffice Calc or read them in Python:

| Report | What to look for |
|---|---|
| `reports/run_summary.csv` | One row per evaluation run; check validity/completion before delays |
| `reports/controller_summary.csv` | Mean and standard deviation across usable repetitions; compare `runs_used` with `runs_total` |
| `reports/paired_comparisons.csv` | Matched controller differences and exploratory uncertainty intervals |
| `reports/group_summary.csv` | Individual approach and movement results |
| `reports/excluded_comparisons.csv` | Missing controllers or incomplete/invalid comparisons |

To print the primary measurements from the current study:

```bash
STUDY_RUN_DIR="$(python -m experiments path)"
python - "$STUDY_RUN_DIR" <<'PY'
import csv
import sys
from pathlib import Path

report = Path(sys.argv[1]) / 'reports' / 'run_summary.csv'
with report.open(newline='') as f:
    for row in csv.DictReader(f):
        print(row['scenario'], 'seed=' + row['seed'], row['controller'],
              'completed=' + row['completed'] + '/' + row['planned'],
              'mean timeLoss=' + (row['mean_time_loss_s'] or 'unavailable'),
              'mean total delay=' + (row['mean_total_delay_s'] or 'unavailable'),
              'valid=' + row['valid_simulation'])
PY
```

To inspect the first five vehicle records in one pilot run:

```bash
python - "$STUDY_RUN_DIR" <<'PY'
import csv
import gzip
import itertools
import sys
from pathlib import Path

file = (Path(sys.argv[1]) / 'runs/evaluation/core_D_balanced_medium'
        / '1/actuated/vehicles.csv.gz')
with gzip.open(file, 'rt', newline='') as f:
    for row in itertools.islice(csv.DictReader(f), 5):
        print(row)
PY
```

## 12. Verification completed on 2026-11-21

The implementation was checked with the installed Eclipse SUMO 1.28.0:

- **16 automated tests passed**, including exact input pairing across A–D, reproducible seeds, demand totals, route/speed settings, empty approaches, regular arrivals, incomplete-trip accounting, rejection of overlapping preparation/evaluation seeds, cached-file modification detection, and actual runs of all three controllers.
- **57 short evaluation simulations and 78 preparation simulations** completed across 13 scenarios, covering all nine supplemental tests and representative A–D cases. These used the deliberately short validation settings. All passed collision/teleport/removal validity checks. The six overload evaluations correctly retained unfinished vehicles and withheld full-cohort delay averages.
- **Nine full-duration pilot evaluations and 27 preparation simulations** completed for `core_D_balanced_medium`: three evaluation seeds and all three controllers. All 400 measurement-cohort vehicles completed in each evaluation run. This validates one scenario at the default durations; it does not validate every proposed demand level scientifically.
- Recorded raw-output checksums were audited, and the extraction/reporting command was exercised against saved outputs. The shell command file passed a syntax check.

Saved evidence:

- [Machine-readable validation record](experiments/validation_report.json).
- [Default-duration study reports](data/core_snapshot/reports/) (expanded from the pilot to the full core batch below).
- [Short software-validation results](experiments/validation_report.json).

### Full core batch executed on 2026-11-21–22

The **60-scenario core study has now been executed** with all three controllers and evaluation seeds 1–10: **1,800 evaluation simulations**, plus **1,620 independent timing-preparation simulations**. The earlier matching pilot runs were reused after integrity verification. The ten-seed supplemental study remains separate and has not been executed; its earlier short runs were software checks.

Results are saved in `study_runs/86c67c62538ceb20/`. Start with:

- [Readable HTML comparison table](data/core_snapshot/reports/core_results.html): all 60 scenarios, three-controller mean delays and standard deviations, adjusted splits, and actuated percentage reductions.
- [One-row-per-scenario CSV](data/core_snapshot/reports/core_results_readable.csv): delays, waiting, queues, throughput, completion, and split timings. Open in LibreOffice Calc.
- [Every evaluation run](data/core_snapshot/reports/run_summary.csv): all 1,800 rows.
- [Paired differences and exploratory intervals](data/core_snapshot/reports/paired_comparisons.csv).
- [Per-approach and per-movement results](data/core_snapshot/reports/group_summary.csv).
- [Independent audit record](data/core_snapshot/reports/core_audit.json) and [simulator warnings](data/core_snapshot/reports/simulator_warnings.csv).

The batch was executed using six scenario workers, with each worker writing to its own scenario directories. The simulation settings and traffic inputs were the same as those used by the sequential command. A snapshot of the executed code is saved under `source_snapshot/`; test and execution logs are in `reports/`.

**Final audit outcome:** all 3,420 runs passed the technical checks. There were zero invalid evaluation or preparation runs, zero unfinished evaluation cohorts, and zero simulator warning lines. All 600 scenario/seed controller triplets used matching traffic inputs, and all 780 saved preparation/evaluation demand inputs were regenerated successfully. The readable table contains 60 scenarios; detailed reports contain 1,800 evaluation rows and 34,200 approach/movement group rows.

To reproduce the batch execution and audit:

```bash
.venv/bin/python scripts/run_core_batch.py
.venv/bin/python scripts/audit_core_results.py --root study_runs/86c67c62538ceb20
```

The audit verifies source/output hashes, regenerates every traffic input, recalculates raw trip counts and delay/waiting metrics, checks throughput and saved queue summaries, independently recounts FCD queues for seed 1 actuated in all 60 scenarios, checks actual phase durations, checks matching A–D inputs and controller triplets, verifies separate-seed adjusted timing selection, and checks paired differences in the CSV report. A completed technical audit confirms consistency of this simulation pipeline; real-world applicability still depends on the calibration limitations described above.

## 13. Technical references

- [SUMO traffic-light simulation](https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html): phase states and actuated control.
- [SUMO trip-information output](https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html): `timeLoss`, waiting time, departure delay, and unfinished trips.
- [SUMO randomness](https://sumo.dlr.de/docs/Simulation/Randomness.html): seeds, stochastic vehicle behavior, and speed variation.
- [SUMO statistics output](https://sumo.dlr.de/docs/Simulation/Output/StatisticOutput.html): simulation totals, collisions, and teleports.
- [SUMO traffic-light output](https://sumo.dlr.de/docs/Simulation/Output/Traffic_Lights.html): saving active signal states.
- [FHWA microsimulation guidance: calibration](https://ops.fhwa.dot.gov/publications/fhwahop18036/chapter5.htm): why observed traffic data matters for practical applicability.
- [FHWA microsimulation guidance: alternatives analysis](https://ops.fhwa.dot.gov/publications/fhwahop18036/chapter6.htm): repeated runs and uncertainty in simulation comparisons.
