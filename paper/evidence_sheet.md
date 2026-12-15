# Paper evidence sheet

All effects are actuated minus the comparator, in seconds per vehicle. Negative favors actuation. Full precision is retained in evidence.json. No new simulations were run.

| Claim / display | Source and selection |
|---|---|
| 1,800 completed evaluation runs; 60 scenarios; ten seeds | run_summary.csv; all core rows, seeds 1–10; cross-checked core_audit.json |
| Table 1: equally weighted controller means | grid_summary.json; controller × mean_time_loss_s / mean_depart_delay_s / mean_total_delay_s; independently regrouped run_summary.csv |
| Overall effects, intervals, percentage reductions | grid_summary.json; actuated_minus_fixed / actuated_minus_adjusted × mean_total_delay_s; percentage denominator is comparator mean |
| 57/60 and 54/60 lower means | S2_paired_delays.csv; respective comparison; metric mean_total_delay_s; effect_s < 0 |
| Figure 1: twelve means and intervals | O1_volume_vph.csv; three rates × two metrics × two comparisons; mean and _ci_lower/_ci_upper fields |
| Six reversals | S2_paired_delays.csv; actuated_minus_adjusted; mean_total_delay_s; effect_s > 0; all C/D at high rate |
| Figure 2 and +27.29 [10.02, 44.06] | S1_master_scenarios.csv component subtraction and S2_paired_delays.csv; core_C_one_busy_high, actuated_minus_adjusted, mean_total_delay_s |
| Six approach tradeoffs | Favorable 54 IDs from S2; S3_approach_fairness.csv; controller actuated; mean_total_delay_s_minus_adjusted > 0; distinct scenario count |
| North +124.29; overall −3.17 [−19.40, 12.75] | S3 group N, controller actuated, core_C_balanced_high; S2 overall paired total delay |
| Fresh seeds +27.59 [12.54, 41.92] | followup_paired_comparisons.csv; fresh_seeds, core_C_one_busy_high, actuated_minus_adjusted, mean_total_delay_s; eligible_pairs 20 |

Source roots: analysis/core_60/data, analysis/core_60/tables, and data/core_snapshot/reports. Settings: data/core_snapshot/provenance.json. SHA-256 hashes and independent arithmetic checks: evidence_checks.json.

## Six reversal IDs
- core_C_one_busy_high
- core_C_two_adjacent_high
- core_C_two_opposite_high
- core_D_balanced_high
- core_D_one_busy_high
- core_D_two_opposite_high

## Six approach-tradeoff IDs
- core_A_two_adjacent_high
- core_B_two_adjacent_high
- core_C_balanced_high
- core_C_three_busy_high
- core_D_three_busy_high
- core_D_two_adjacent_high

## Reference checks
References were read from primary sources on 23 November 2026. The SUMO 2018 paper supports microscopic simulation and repeated scenarios; it is not evidence for the numerical findings of this study.
- Eclipse SUMO, Traffic Lights: https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html
- Eclipse SUMO, TripInfo: https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html
- Alvarez Lopez et al. (2018), Microscopic Traffic Simulation using SUMO, ITSC, 2575–2582. DOI: 10.1109/ITSC.2018.8569938. Full text: https://elib.dlr.de/127994/1/08569938.pdf
- Metadata cross-check: https://sumo.dlr.de/docs/Publications.html; the DLR landing-page conference-year field is inconsistent, so the actual PDF and IEEE DOI record establish 2018.
