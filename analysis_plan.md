# Traffic-signal study: complete evaluation and follow-up plan

The evaluation has been carried out. See the [findings report](analysis/core_60/findings_report.html), [all analysis tables](analysis/core_60/tables.html), and [verification record](analysis/core_60/checks.json). The original plan below records the intended workflow.

**Prepared:** 2026-11-22  
**Current experiment:** `study_runs/86c67c62538ceb20/`  
**Purpose:** turn the completed simulations into clear, reproducible findings about when actuated traffic signals improve delay, how they compare with adjusted fixed-time signals, and who benefits.

This is a plan for the next stage. The core simulations and their technical audit are complete; the grouped analysis, new figures, interpretation, and follow-up experiments described here remain to be performed. Because the data already exists and some results have been viewed, this is an **exploratory analysis plan**, not a preregistration made before collecting data.

## 1. Study scope and current evidence

The current study uses one synthetic four-way intersection with one incoming lane per approach. An **approach** is the road bringing vehicles from west, east, north, or south. A **scenario** is a specified combination of speeds, turning movements, directional demand, and total arrival rate. A **seed** reproduces the random traffic inputs for one repetition.

| Controller | Operation |
|---|---|
| Fixed | Repeating 90-second cycle: north–south green 42 s, yellow 3 s, east–west green 42 s, yellow 3 s. |
| Adjusted fixed-time | Same cycle and phase order; green split selected from nine candidates using three separate preparation seeds. The split is frozen during evaluation. |
| Actuated | SUMO detector-based control: green duration responds to vehicle activity within 5–50 s limits; yellow remains 3 s. |

The actuated controller uses rules and simulated detectors. Camera perception, reinforcement learning, edge-device performance, and deployment in Baku or Istanbul are later research stages.

### Completed core matrix

| Factor | Levels |
|---|---|
| Speed/turn case | A: same desired speeds, straight only; B: varied desired speeds, straight only; C: same desired speeds with turns; D: varied desired speeds with turns. |
| Directional distribution | Balanced; one busy approach; two opposite busy approaches; two adjacent busy approaches; three busy approaches. |
| Total arrival rate | Low: 600; medium: 1,600; high: 2,800 vehicles/hour across all approaches. |
| Evaluation repetitions | Seeds 1–10 for each scenario, using identical saved traffic across controllers. |

There are **4 × 5 × 3 = 60 scenarios**, **1,800 evaluation runs**, and **1,620 timing-preparation runs**. Preparation seeds 10001–10003 are excluded from evaluation. All core cases use random scheduled arrival times conditioned on controlled vehicle counts; they do not use a fixed interarrival gap.

The existing audit checked all 3,420 runs. It reports zero invalid simulations, zero unfinished evaluation cohorts, and zero simulator warning lines. This establishes technical consistency of the saved simulations. It does not establish calibration to a particular real intersection.

### Source files to use

All paths below are relative to the project root:

| Source | Role |
|---|---|
| `study_runs/86c67c62538ceb20/reports/run_summary.csv` | Main analysis input: one row per evaluation run. |
| `study_runs/86c67c62538ceb20/reports/core_results_readable.csv` | Existing ten-seed means for the 60 scenarios. Useful for cross-checking the analysis. |
| `study_runs/86c67c62538ceb20/reports/paired_comparisons.csv` | Existing paired differences and exploratory intervals. |
| `study_runs/86c67c62538ceb20/reports/group_summary.csv` | Approach, movement, and approach-by-movement measurements. |
| `study_runs/86c67c62538ceb20/reports/core_audit.json` | Technical audit outcome. |
| `study_runs/86c67c62538ceb20/scenario_catalog.json` | Explicit factor labels for joining and grouping. |
| `study_runs/86c67c62538ceb20/tuning/` | Candidate scores and selected fixed-time splits. |
| `study_runs/86c67c62538ceb20/runs/evaluation/` | Raw trips, queue histories, signal phases, logs, and configurations. |
| `study_runs/86c67c62538ceb20/source_snapshot/` | Code and settings used for the completed batch. |

Use evaluation runs for controller-performance findings. Preparation runs select adjusted timing; they must not be added as extra evaluation repetitions. Short runs under `study_runs/validation/` are software checks and must not be pooled into the study.

## 2. Questions the analysis must answer

| ID | Question | Required comparison | Evidence |
|---|---|---|---|
| Q1 | Does actuation improve average delay over the original fixed signal? | Actuated versus fixed within the same scenario and seed. | Seconds and percentage differences in timeLoss and total delay. |
| Q2 | Does that improvement remain against an adjusted fixed-time signal? | Actuated versus adjusted; also adjusted versus fixed. | Paired differences, variation, selected green splits. |
| Q3 | How does total arrival rate affect performance? | Low → medium → high while holding A–D case and directional pattern fixed. | Delay curves, queue and pending-demand changes, controller advantage. |
| Q4 | How does directional imbalance affect performance? | Five distributions at the same total rate and A–D case. | Conditional comparisons; distinguish adjacent from opposite busy approaches. |
| Q5 | What changes when desired speeds vary? | B−A and D−C with pattern, rate, seed, and controller matched. | Delay changes and changes in the actuated advantage. |
| Q6 | What changes when turning traffic is introduced? | C−A and D−B with the other factors matched. | Delay changes, movement-specific outcomes, queues. |
| Q7 | Do speed variation and turns interact? | Compare the speed effect with and without turns. | `(D−C) − (B−A)` for matched conditions. |
| Q8 | Are results consistent across repeated traffic inputs? | Ten seed-level outcomes and controller differences per scenario. | Spread, sign consistency, intervals, flagged observations. |
| Q9 | Does an overall benefit leave an approach or movement worse off? | Per-approach and per-movement controller differences. | Worst-approach mean delay, stopped waiting, upper-tail waiting. |
| Q10 | What simulated behavior plausibly explains the differences? | Selected queue histories, phase logs, and SUMO replays. | Queue accumulation, unused green, green duration, blocking and yielding. |
| Q11 | How robust are findings to assumptions and time-varying demand? | Supplemental and sensitivity experiments after core analysis. | Whether conclusions persist, weaken, or reverse. |

Answer Q1–Q9 using the completed core dataset. Q10 needs targeted inspection of existing histories. A full answer to Q11 needs additional simulations.

## 3. Metrics and interpretation rules

### Main delay measures

Report **both** of these throughout the analysis:

1. **Mean timeLoss, seconds/vehicle:** SUMO's time lost while travelling below a vehicle's ideal speed. It includes slowing for turns, interactions, and stopping. It excludes waiting to enter the network.
2. **Mean total delay, seconds/vehicle:** `timeLoss + departDelay`. Departure delay is the time between scheduled and actual entry. This measure helps expose congestion that holds vehicles outside the simulated roads.

TimeLoss is the main visual outcome requested for this analysis. Total delay is the companion outcome required before interpreting a controller as broadly better. If their rankings differ, investigate entry queues and report the disagreement.

### Supporting measures

| Measure | What it adds | Important distinction |
|---|---|---|
| Mean departure delay | Demand held outside the road network. | Report alongside incoming-road queues. |
| Mean stopped waiting | Time vehicles spend essentially stationary during their trips. | Overlaps with timeLoss; do not add the two. |
| P95 stopped waiting | The waiting-time threshold covering at least 95% of cohort vehicles in one run. | An average of run-level P95s is not a pooled vehicle-level P95. Label it accordingly. |
| Mean/max incoming halted count | Queue proxy, in vehicles, during measurement. | Excludes internal/outgoing lanes and external pending demand. |
| Mean/max pending count | Scheduled vehicles awaiting entry. | Helps detect congestion hidden outside the road boundary. |
| Throughput | Route completions during the common measurement window, scaled to vehicles/hour. | Includes warm-up vehicles still present; differs from the scheduled-entry trip cohort. |
| Completion fraction | Share of measurement-cohort trips completed by the final horizon. | Averages of completed trips alone can be biased if this falls below 100%. |
| Worst-approach mean timeLoss | Largest approach mean within a run. | Average the run-level maxima; do not confuse this with the maximum of ten-seed approach means. |
| Mean trip duration | Entry-to-arrival travel time. | Turning routes and desired speeds affect interpretation. |

Default timing is 300 s warm-up, 900 s measurement, and up to 1,800 s drain. Trip outcomes follow vehicles **scheduled** during `[300, 1200)` until completion or the final horizon. Queue and throughput metrics cover `[300, 1200)` on the simulation clock.

For any future incomplete runs, retain their counts and backlog measurements. Withhold complete-cohort delay comparisons where required. Never replace a missing delay with zero or interpret an accrued lower bound as a completed-trip delay.

## 4. Step-by-step workflow

### Step 1 — Preserve and document the analysis input

1. Use the fingerprinted study directory above as the frozen source.
2. Save new analysis outputs under `analysis/core_60/`, leaving the simulation outputs intact.
3. Record input checksums, analysis-code version, package versions, date, grouping rules, and any exclusions.
4. Keep full numeric precision during calculations. Round display values to two decimals; retain precision in machine-readable data.

**Output:** an analysis manifest and a clean run-level dataset.

### Step 2 — Confirm coverage and joins

Check these before calculating new averages:

- Exactly 1,800 distinct `(scenario, seed, controller)` rows.
- Exactly 60 core scenarios, three controllers, and ten evaluation seeds per scenario.
- Exactly 600 matched three-controller scenario/seed sets.
- No duplicate factor labels or missing scenario-catalog joins.
- Expected measurement-cohort counts: 150, 400, or 700 at low, medium, or high demand.
- Identical demand checksums within each controller triplet.
- Validity and completion flags agree with the audit and raw records where checked.
- Delay, waiting, queue, and throughput values are finite and nonnegative.
- `mean_total_delay = mean_timeLoss + mean_departDelay` within numerical tolerance.

The original audit has already passed. These are checks on the new analysis pipeline so that a join or grouping error does not corrupt valid source data.

**Output:** a coverage/check summary. Stop affected calculations and correct a failed check before interpreting them.

### Step 3 — Reproduce the existing scenario summaries

For each scenario and controller, average the ten valid run-level metric values. Calculate the sample standard deviation across the ten seeds. Compare those calculations with the existing readable CSV.

**Standard deviation** describes repetition-to-repetition variation. It is not a confidence interval and does not describe variation among all individual cars.

**Output:** a 60-row master scenario table and agreement checks against existing results.

### Step 4 — Calculate matched controller differences

For metric `Y`, scenario `s`, and evaluation seed `r`:

```text
actuated advantage expressed as a difference:
d[s,r] = Y[actuated,s,r] - Y[comparison,s,r]

mean difference = average of the ten matched d[s,r] values

percentage reduction = 100 × (mean comparison - mean actuated) / mean comparison
```

A negative difference means lower actuated delay; a positive percentage reduction means lower actuated delay. Reverse the interpretation for throughput, where a larger value is generally favorable. If the percentage denominator is zero, report the percentage as unavailable.

Calculate actuated−fixed, actuated−adjusted, and adjusted−fixed. Report absolute seconds as well as percentages. A large percentage change on a tiny baseline can be a small practical benefit.

**Output:** matched comparisons and exploratory uncertainty intervals for both main delay metrics.

### Step 5 — Create the requested subgroup summaries

Produce independent views grouped by arrival rate, directional distribution, and A–D case. These views overlap: the same scenario appears in several tables. They are not extra experiments or independent evidence.

Use equal scenario weights when summarizing the tested grid. For a subgroup `G`:

```text
subgroup controller mean = average of its scenario means over scenarios in G
subgroup paired difference = average of matched scenario-level differences in G
```

Do not pool every vehicle across low/medium/high cases to produce the main subgroup means: that would give higher-volume scenarios more weight. A separately labelled vehicle-weighted summary may be useful later, but answers a different question.

For subgroup percentage reduction, calculate the reduction from the two equally weighted subgroup controller means. Do not silently substitute the average of scenario percentages. If both are presented, label the formulas separately.

### Step 6 — Examine conditional effects and interactions

An arrival-rate overview averages across speed/turn cases and distributions. Follow it with comparisons that hold those other factors fixed.

- Plot arrival-rate effects separately for each A–D case and each directional pattern.
- Compare directional patterns at each fixed rate and A–D case.
- Calculate B−A, D−C, C−A, and D−B at matched seeds, rates, patterns, and controllers.
- Calculate the interaction `(D−C) − (B−A)`. Zero means the speed effect is additive with respect to turns on this outcome scale; deviations suggest a combined effect.
- Repeat these contrasts on the controller difference `d`, where useful. This asks whether a factor changes **actuation's relative benefit**, rather than only increasing delay for every controller.

A **contrast** is a specified difference between conditions. An **interaction** means the effect of one factor depends on another factor. Do not infer an interaction merely because one comparison's interval excludes zero and another's does not; calculate the contrast directly.

### Step 7 — Check fairness and long waiting

For every scenario, compare the four approaches under each controller. Also inspect straight, left, and right movements where present.

Ask whether overall improvements coexist with worse mean timeLoss on a particular approach, greater worst-approach delay, or increased P95 stopped waiting. Report tradeoffs explicitly. Compare the same approach across controllers before interpreting differences between approaches with different loads.

An absent movement is an empty group, not a zero-delay observation. Sparse movement groups should display vehicle counts and be interpreted cautiously. The current P95 describes stopped waiting, not time waiting outside the network; use departure-delay evidence alongside it.

**Output:** fairness table, vehicle-count context, and a list of scenarios needing closer inspection.

### Step 8 — Screen unusual results and investigate mechanisms

Use two distinct checks:

1. **Unusual repetitions:** inspect the ten paired seed differences for each scenario. Flag values beyond `Q1 − 1.5 × IQR` or `Q3 + 1.5 × IQR`, where Q1/Q3 are the lower/upper quartiles and IQR is their difference. Use one documented quantile convention, such as linear interpolation. With ten seeds, this is only a screening rule.
2. **Unusual conditions:** inspect scenarios with large delays, strong controller disagreements, steep volume-related changes, or poor fairness. These may be meaningful effects of demand and turns.

Flagged observations remain in the primary analysis. Exclude only a documented technical failure, with a recorded reason and its consequences for matching. If excluding a run, remove the affected pair from that comparison; never replace it with another favorable seed.

Select at least three representative scenarios using a stated rule: the largest actuated reduction in total delay versus adjusted, the smallest absolute difference, and the largest increase if one exists. If no disadvantage exists, use the smallest benefit and state that fact. Prioritize cases supported across seeds; inspect both a typical seed and any flagged seed.

For each selected case, inspect incoming queues plus pending demand, green durations and switches, and movements that block following vehicles. If replaying SUMO, use a copy or fresh diagnostic directory; the saved `replay.sh` overwrites outputs in its existing run directory.

Label explanations from histories as observed simulated behavior. Label explanations not directly established by those histories as hypotheses requiring further testing.

### Step 9 — Perform robustness checks as needed

Use the triggers and follow-up tests in Section 8. Keep new batches identifiable by their settings and code fingerprint. Do not change core assumptions retrospectively to improve a preferred controller's ranking.

### Step 10 — Write the findings and answer the questions

For each finding, record:

```text
Question ID:
Conditions tested:
Controller comparison and metric:
Mean effect in seconds and percentage:
Number of matched repetitions and uncertainty:
Consistency across scenarios/seeds:
Fairness or queue tradeoffs:
Observed behavior or proposed explanation:
Limitations and required follow-up:
```

Separate descriptions of the tested grid from claims about all intersections. A group average is an average over our chosen conditions, not an estimate of how often those conditions occur in a city.

## 5. Statistical uncertainty and practical importance

### Within one scenario

Use the ten paired seed differences as the units of resampling. The existing reports use a **bootstrap**: repeatedly sample those ten differences with replacement, calculate a mean each time, and use the resulting distribution for an exploratory 95% interval. Preserve the existing 2,000-resample method and random seed 293 for reproducibility, or clearly version any changed method.

Do not treat hundreds of cars in one run as hundreds of independent experiment repetitions. The simulator's traffic interactions connect their outcomes.

### Across a subgroup or in a factorial contrast

The same seed streams were reused across scenarios to match inputs. Preserve this dependence: sample seed IDs with replacement, using the **same sampled seed IDs across all scenarios, controllers, and conditions** needed for a subgroup or contrast. Recalculate the equally weighted group statistic for each resample. This is a seed-block bootstrap.

Its interval describes sensitivity to the modeled random inputs on the fixed scenario grid. It does not quantify uncertainty about real-city turning proportions, geometry, or traffic volumes. There are still only ten seed blocks, so interpret precision cautiously.

### Interpretation rules

- Report effect sizes and intervals together. An interval crossing zero means the direction is uncertain at that precision; it does not demonstrate equivalence.
- An interval excluding zero is exploratory evidence under the model assumptions, not proof of practical superiority.
- Report whether the same direction occurs in, for example, 8/10 or 10/10 paired runs. This is a descriptive consistency count, not a significance test.
- There are many comparisons. Do not present unadjusted intervals as simultaneous 95% guarantees across all scenarios.
- Avoid introducing dozens of p-values for the first report. Formal confirmatory testing, if later needed, should specify a small set of contrasts and a multiple-comparison procedure before using fresh evaluation data.
- Judge practical relevance using seconds saved, percentage change, queues, and fairness together. Do not invent a universal cutoff for a meaningful improvement.
- Keep variability across scenarios separate from variation across repetitions. A spread of 20 scenario means is not a ten-seed uncertainty interval.

## 6. Tables to produce

### Three overview tables

Each table should include the three controllers' equally weighted means for both delay measures, supporting metrics, matched differences, percentage reductions, usable scenario/run counts, and clearly labelled uncertainty where calculated.

| Table | Group categories | Scenarios per category | Expected category count |
|---|---|---:|---:|
| O1: arrival-rate overview | Low, medium, high | 20 | 3 |
| O2: directional-pattern overview | Five patterns | 12 | 5 |
| O3: A–D overview | A, B, C, D | 15 | 4 |

For supporting metrics include stopped waiting, run-level P95 waiting, halted/pending counts, throughput, and completion. Columns may be separated into metric sections for readability.

### Twelve detailed subgroup tables

| Table family | Number of tables | Scenario rows per table | What varies within it |
|---|---:|---:|---|
| One table for each rate | 3 | 20 | Four A–D cases × five patterns. |
| One table for each pattern | 5 | 12 | Four A–D cases × three rates. |
| One table for each A–D case | 4 | 15 | Five patterns × three rates. |
| **Total** | **12** | **180 displayed scenario rows across overlapping views** | The same 60 scenarios are reused. |

Use a wide format with controller metrics side by side. Show selected adjusted NS/EW greens and mean ± seed standard deviation for delay. Use the shared master dataset to generate all views, rather than manually calculating each table.

### Five supporting tables

| Table | Contents |
|---|---|
| S1: master scenario table | All 60 scenarios, factor labels, three-controller metrics, green splits, and coverage. Reuse/check the existing master. |
| S2: paired-delay comparison table | 60 scenarios × three comparisons × two main delay metrics = 360 rows, including seconds, percentage reduction, interval, and sign-consistency count. |
| S3: approach fairness table | 60 scenarios × three controllers × four approaches = 720 ten-seed summary rows, with counts and delay/waiting metrics. Movement details remain available separately. |
| S4: flagged-result register | Unusual seed results or conditions, investigation, cause/evidence, and inclusion/exclusion decision. Row count depends on findings. |
| S5: factorial-contrast table | B−A, D−C, C−A, D−B, and the interaction, at each pattern/rate/controller for both delay metrics. This gives 450 rows before any additional controller-advantage contrasts. |

**Planned core package: 20 logical tables** = 3 overviews + 12 detailed subgroup views + 5 supporting tables. Some reuse existing data. CSV, spreadsheet, and HTML exports of the same table do not count as different analyses. Individual approach/movement raw reports are source/support files outside this count.

## 7. Graphs to produce

### Initial seven-figure set for timeLoss

| Figure | Design | X-axis | Y-axis | Interpretation |
|---|---|---|---|---|
| F1 | Arrival-rate overview with one series per controller | Actual total rates: 600, 1,600, 2,800 veh/h | Equally weighted subgroup mean timeLoss | Overall response to demand over the tested grid. |
| F2 | Grouped dot plot by directional pattern | Five named patterns | Mean timeLoss | Compare categories without implying a continuous sequence. |
| F3 | Grouped dot plot by A–D case | A, B, C, D | Mean timeLoss | Overall speed/turn sensitivity. |
| F4 | Five-panel figure for case A | Arrival rate in each panel | Mean timeLoss | One panel per directional pattern, three controller lines. |
| F5 | Five-panel figure for case B | Arrival rate | Mean timeLoss | Same layout. |
| F6 | Five-panel figure for case C | Arrival rate | Mean timeLoss | Same layout. |
| F7 | Five-panel figure for case D | Arrival rate | Mean timeLoss | Same layout. |

The four detailed figures contain **20 panels** total. F1–F3 may show faint individual scenario means to reveal heterogeneity, alongside the subgroup summaries. Label their seed-block intervals separately from the spread of those points.

In detailed panels, show the ten seed-level observations or a clearly described uncertainty interval. Do not use connected lines for the five directional categories or A–D labels. Arrival rate is numeric, so lines there are appropriate, but three sampled rates do not demonstrate a smooth law or a precise capacity threshold.

### Companion and diagnostic figures

- Repeat F1–F7 for **total delay** before final interpretation: **14 main figures** across the two outcomes. They can be exported as two seven-figure sections of one report.
- Add a heatmap or dot plot of paired controller differences if the main figures make the advantages hard to see; identify the extra figure separately.
- Add queue/phase time-series figures for the selected representative scenarios. Their count depends on the investigation, so they are outside the fixed 14-figure count.
- Add dedicated fairness or outlier plots when they answer a specific question. Avoid automatically repeating every graph for every metric.

All figures need a descriptive title, metric/units, controller legend, factor definitions, repetition counts, and a caption explaining weights and error bars. Use consistent controller colors and consistent scales for direct comparisons. If a shared scale hides small effects, add a clearly labelled supplementary zoom rather than clipping large observations. Bar charts should start at zero; dot/line plots may use a disclosed restricted scale.

Use Matplotlib to save PDF/SVG for scalable report figures and PNG for previews. Keep the exact plotted data in CSV beside each figure. Use Calc to inspect/group the data; use one saved Python pipeline for the final batch of outputs.

## 8. Further tests and when they are needed

### Nine already-coded supplemental scenarios

These have only been exercised at short validation durations so far. Run them at the default study durations with ten evaluation seeds and separate preparation seeds when extending the study. All use case D and medium balanced demand unless stated otherwise.

| Test | Change | Question and main evidence |
|---|---|---|
| Left-heavy turns | 60% straight / 30% left / 10% right. | Sensitivity to left-turn blocking; delay and movement results. |
| Right-heavy turns | 60% straight / 10% left / 30% right. | Whether conclusions depend on assumed turn proportions. |
| Surge | Demand ×1.75 in the middle third of measurement. | Queue buildup, pending demand, and operationally defined recovery. |
| Direction shift | West-heavy → north-heavy halfway through measurement, constant total rate. | Adaptation to shifting demand with a frozen fixed-time plan. |
| Sparse arrivals | 120 veh/h total. | Delay and unnecessary green under very low demand. |
| Empty south approach | W/E/N/S shares 40/30/30/0 at unchanged total volume. | Response to absent demand and fairness on active approaches. |
| Overload | 6,000 veh/h total. | Completion, throughput, pending demand, and censoring; full-cohort delay may be unavailable. |
| Regular arrivals | Even gaps separately on each approach. | Sensitivity to interarrival timing. |
| Grouped arrivals | Each 30-second interval compressed into its first 10 seconds. | Response to synthetic arrival bursts. |

This adds 270 evaluations and 243 preparation runs. Do not add them to the balanced 60-scenario overview averages. Compare each against the appropriate baseline and state which factors changed. Surge changes total demand as well as timing; grouped arrivals are not a calibrated upstream signal model.

For surge recovery, retain the existing definition: a 60-second rolling mean of halted plus pending demand returns to a pre-surge reference threshold for 60 consecutive observations. Report non-recovery before measurement ends as unobserved, not as zero seconds.

### Targeted robustness tests after reviewing the core analysis

| Trigger | Follow-up | What to preserve/check |
|---|---|---|
| Paired differences change sign often or intervals are too broad to support a useful interpretation. | Additional evaluation seeds, for example 11–30, for the affected comparisons. | Add the same seeds for all controllers; freeze the existing timing selection; keep original and expanded analyses identifiable. |
| Queues show an initialization trend or findings depend on early cycles. | Longer warm-up and/or longer measurement on representative cases. | Same demand model and controllers; document changed counts and windows. Do not claim identical traffic schedules unless explicitly preserved. |
| Persistent unfinished demand in stress tests. | Longer drain as a sensitivity check. | Same scheduled traffic, longer horizon; retain the original censored outcome too. |
| Direction or initial phase seems influential. | Rotate heavy-direction patterns and vary common starting offsets. | Apply equivalent conditions across controllers and retune fixed splits using separate preparation data where necessary. |
| Chosen green is at a candidate boundary or performance depends strongly on tuning. | Inspect candidate curves and test a broader split/cycle search as a new experiment. | Independent preparation; preserve the original comparator and disclose the larger optimization effort. |
| Claims depend on assumed speeds or turn proportions. | Additional documented speed/turn distributions. | Change one factor at a time or specify a small factorial extension; pair controllers within each new case. |
| Proposed conclusions concern an actual intersection. | Collect local geometry, signal timing, arrival/turn counts, speeds, and queue/travel-time observations. | Calibrate with one set of observations and validate on separate observations before transfer claims. |

Selecting follow-up scenarios after seeing results makes those analyses targeted and exploratory. For a later confirmatory claim, state the expected effect and comparison before running fresh evaluation inputs.

## 9. Questions for interpreting every table or graph

1. What factors are fixed, and what factor is changing?
2. Is this a marginal average across other conditions, or a conditional comparison?
3. Are units seconds/vehicle, vehicles, vehicles/hour, or percent?
4. Are scenario weights equal? Is a percentage a reduction of means or an average of reductions?
5. How many valid scenarios, seeds, and vehicles contributed?
6. Does the actuated advantage remain against adjusted fixed timing?
7. Is the effect consistent across seeds and across the cases within this subgroup?
8. Do timeLoss and total delay tell the same story?
9. Does an approach or movement lose while the overall mean improves?
10. Do unusual observations reflect an error, random variation, or a meaningful congestion condition?
11. Is the proposed explanation visible in queue and signal histories?
12. What can this synthetic experiment establish, and what still needs sensitivity tests or observed data?

## 10. Deliverables and completion checklist

Organize the next stage as:

```text
analysis/core_60/
    analysis_manifest.json
    checks.json
    tables/                    20 logical table datasets and readable exports
    figures/time_loss/         F1–F7, PDF/SVG and preview PNG
    figures/total_delay/       F1–F7 for the companion metric
    figures/diagnostics/       selected queues, phases, fairness, or flagged cases
    plotted_data/              numeric values behind each figure
    findings_report.html      questions, methods, findings, figures, limitations
    findings_report.pdf       shareable version if produced
```

Save reusable analysis code under `scripts/` or a dedicated analysis-code directory. These are planned outputs; creating this document does not create the analysis tables or graphs.

- [ ] Input provenance, coverage, and numeric checks pass.
- [ ] Scenario means reproduce the existing summaries.
- [ ] All subgroup counts and equal-weight calculations are checked independently.
- [ ] Paired comparisons preserve seed/controller matching.
- [ ] Uncertainty definitions and percentage formulas are labelled.
- [ ] Twenty table datasets and fourteen main figures are produced or any reduction is documented.
- [ ] Plotted values agree with saved tables and axes/legends are inspected visually.
- [ ] Flagged results are investigated with no unexplained deletions.
- [ ] Overall delay findings include fairness and entry-delay checks.
- [ ] Q1–Q9 have explicit answers with numerical evidence; Q10 has selected history/replay evidence.
- [ ] Q11 is answered only to the extent follow-up experiments were performed; pending tests are identified.
- [ ] Reported limitations cover synthetic demand, shared turn lanes, driver assumptions, limited fixed-time tuning, short windows, and absence of local validation.
- [ ] Every finding can be traced to a table, figure, source dataset, and analysis command.

The next concrete task is **Steps 1–5: build and verify the analysis dataset, paired comparisons, and subgroup tables**, then create the figures and investigate the patterns they reveal.

## 11. Existing project commands and reference material

From the project root:

```bash
cd "$HOME/Desktop/Purdue SURF"
source .venv/bin/activate

# Existing technical tests:
bash experiments/commands.sh test

# Reproduce the completed core audit and its existing readable table:
python scripts/audit_core_results.py --root study_runs/86c67c62538ceb20

# Existing report summaries from saved metrics:
python -m experiments summarize --root study_runs/86c67c62538ceb20

# Future full-duration supplemental batch; runs simulations:
bash experiments/commands.sh extra
```

The audit/report commands above reproduce existing outputs. They do not yet implement the new subgroup/figure pipeline in this plan. Re-running the core study is unnecessary for the initial analysis.

- [Project recap, simulation definitions, commands, and technical references](project_recap.md).
- [Existing readable core results](data/core_snapshot/reports/core_results.html).
- [Completed technical audit](data/core_snapshot/reports/core_audit.json).
