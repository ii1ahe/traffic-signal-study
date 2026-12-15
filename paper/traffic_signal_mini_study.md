# Vehicle Delay Under Fixed and Actuated Signal Control in SUMO

Davud Hashimov¹ and Ilaha Gadirli²

¹ Student, Purdue University, United States

² Student, UNEC, Azerbaijan

## Abstract

Signals that respond to traffic may reduce waiting, but their evaluation should also count vehicles waiting to enter the modeled road. We compared equal-split fixed, adjusted fixed, and detector-based actuated signals at one simulated intersection in SUMO, using 60 scenarios and ten matched traffic seeds per scenario. Across equally weighted scenarios, actuation reduced mean total delay by 7.86 seconds per vehicle (10.46%) compared with adjusted fixed timing, with lower means in 54 of 60 scenarios. The six exceptions all involved turning traffic at 2,800 scheduled vehicles per hour, where increased entry delay outweighed lower in-network timeLoss. These results support including entry delay and approach-level outcomes when evaluating signal control, because an improvement in one measure may hide a disadvantage elsewhere.

## 1. Introduction and research questions

Traffic signals decide which vehicles can move through an intersection and which must wait. Fixed-time signals repeat a preset schedule. Actuated signals respond to vehicle detections and can change the length of a green phase within set limits [1]. A shorter queue inside a simulated road is useful, but it does not tell the whole story if other vehicles are still waiting to enter that road. This makes the definition of delay an important part of the comparison.

SUMO models individual vehicles and supports repeated experiments with different traffic inputs [2]. We used it to compare three signal plans at a simple four-way intersection. Equal green times provide a clear starting point. However, a fixed plan adjusted to the traffic scenario gives actuation a stronger comparison. The purpose was to understand where actuation helps and where its advantage becomes smaller or reverses. This study also provides a baseline for our longer-term interest in camera-based traffic control. The present experiments test detector-based rules; cameras and reinforcement learning are future work.

Our main question was: when does actuation reduce total vehicle delay compared with both fixed plans, and how are the benefits distributed across approaches? We asked three related questions: how large are the overall differences; under which traffic conditions do they narrow or reverse, especially when entry delay is counted; and can a lower intersection average leave one incoming direction worse off?

<!-- pagebreak -->

## 2. Methods

We used Eclipse SUMO 1.28.0 to model a synthetic four-way intersection with four 250 m arms. Each arm had one incoming and one outgoing lane, with a speed limit of 13.89 m/s, approximately 50 km/h. Straight and turning vehicles shared the incoming lane. An approach means one incoming direction. Scheduled arrival rates were 600, 1,600, and 2,800 vehicles/hour across the entire intersection. These were input demands, not measured numbers passing through the junction.

The 60 scenarios combined three rates, five directional patterns, and four speed-and-route cases. Case A used the same desired speed and straight routes; B varied desired speeds with straight routes; C used the same desired speed with turns; and D varied both. Turning probabilities were assumed to be 70% straight, 15% left, and 15% right. Directional patterns were balanced, one busy, two opposite busy, two adjacent busy, and three busy. Arrival times were sampled uniformly within each input period, with fixed vehicle counts. Each seed generated a traffic realization reused across all three controllers, including arrivals, routes, and desired speeds. Actual speeds still followed the vehicle interaction model.

The equal-split plan used a 90 s cycle: 42 s green per axis and two 3 s yellows. Adjusted fixed timing retained that cycle and phase order but selected a green split from nine candidates using three separate preparation seeds. Selection prioritized completing the scheduled trips, then reducing accrued delay. The chosen split stayed fixed during evaluation. Actuation used SUMO’s gap-based control, which responds to gaps between vehicle detections [1], with greens bounded by 5–50 s and 3 s yellows. There were 60 scenarios × 3 controllers × 10 evaluation seeds = 1,800 evaluation runs. The 1,620 preparation runs were used only to select adjusted splits.

After a 300 s warm-up, we followed vehicles scheduled to enter during the next 900 s, allowing up to 1,800 additional seconds for completion. All core evaluation cohorts finished. SUMO’s timeLoss measures time lost from traveling below ideal speed inside the network; departDelay measures the difference between scheduled and actual entry [3]. We defined total delay as their sum, including full trips beyond the arrival window. Run-level vehicle means were averaged across ten seeds, then equally across scenarios. Controller differences used matched scenario–seed pairs. Exploratory, pointwise 95% bootstrap intervals used 2,000 resamples of the ten matched seed blocks, keeping the same sampled seed IDs across scenarios in pooled comparisons. These intervals were not adjusted for multiple comparisons. Detailed simulation settings, analysis code, and supporting results are available upon request.

<!-- pagebreak -->

## 3. Results

Table 1 shows the overall comparison. Actuation reduced mean total delay by 21.03 s/vehicle against equal-split timing (95% interval: −22.54 to −19.13), a 23.81% reduction. Against adjusted timing, the reduction was 7.86 s/vehicle (−9.00 to −6.39), or 10.46%. The table weights scenarios equally, rather than pooling all individual vehicles into one overall average. Total delay was lower in 57 of 60 scenarios against equal-split timing and 54 of 60 against adjusted timing. These counts describe the direction of ten-seed scenario means, rather than individual runs or statistically established differences. Actuation therefore had the lowest overall mean, while adjusted timing reduced the size of its advantage.

Table 1. Mean delay across the 60 equally weighted scenarios (seconds per vehicle). Each scenario mean includes ten seeds. Components are rounded independently, so displayed sums may differ by 0.01 s.

| Controller | In-network timeLoss | Entry delay | Total delay |
|---|---:|---:|---:|
| Equal-split fixed | 37.04 | 51.32 | 88.35 |
| Adjusted fixed | 34.42 | 40.76 | 75.18 |
| Actuated | 23.50 | 43.82 | 67.32 |

Against adjusted timing, the mean total-delay differences were −9.77, −13.10, and −0.71 s/vehicle at increasing arrival rates (Figure 1). At 2,800 vehicles/hour, the interval crossed zero (−3.36 to +2.54), although in-network timeLoss remained 10.04 s/vehicle lower. All six total-delay increases against adjusted timing occurred at this rate with turning traffic, despite lower timeLoss. The high-rate average combines straight-only and turning cases. Actuation’s total-delay advantage therefore became uncertain at the highest tested rate, with reversals concentrated in turning scenarios.

![Paired delay differences by scheduled arrival rate](figures/figure_1_arrival_rates.png)

Figure 1. Each rate pools 20 equally weighted scenarios with ten matched seeds each. Points show actuated-minus-comparator means; bars are pointwise 95% intervals from 2,000 matched seed-block bootstrap resamples. Negative values favor actuation. Panels share the same vertical scale. An interval crossing zero does not establish equivalence.

<!-- pagebreak -->

In the high-rate case with identical desired speeds, turns, and one busy west approach, actuation reduced timeLoss by 17.51 s/vehicle but increased entry delay by 44.80 s/vehicle (Figure 2). Total delay was therefore 27.29 s/vehicle higher than with adjusted timing (10.02 to 44.06). The west approach supplied 40% of arrivals and each other approach supplied 20%. This decomposition shows that extra waiting before entry was enough to reverse the comparison. It does not establish which detector or turning behavior caused the difference.

![Components of one high-demand reversal](figures/figure_2_delay_components.png)

Figure 2. Actuated minus adjusted fixed timing in case C with one busy west approach and 2,800 scheduled vehicles/hour. Bars show mean differences in seconds per vehicle over ten matched seeds. Desired speeds were identical; turning probabilities were 70% straight, 15% left, and 15% right. The total-delay interval is reported in the text.

Among the 54 scenarios with lower total delay against adjusted timing, six had at least one approach with higher total delay. In balanced case C at the high rate, the intersection average was 3.17 s/vehicle lower, while the north approach average was 124.29 s/vehicle higher. The overall interval crossed zero (−19.40 to +12.75), so this example does not establish an overall advantage. It illustrates why the intersection average alone cannot describe how the outcome is distributed across incoming directions.

## 4. Discussion and limitations

Actuation usually reduced total delay in this experiment, but the choice of measure changed the answer in some busy turning scenarios. TimeLoss covers vehicles after they enter the network. A signal can perform better on that measure while vehicles experience more delay before entry. Adding departDelay made this difference visible. This combined measure is specific to our study and should not be treated as a direct measurement of real-world stop-line control delay. It also includes insertion timing effects, not only congestion.

<!-- pagebreak -->

The Figure 2 scenario was checked using twenty fresh seeds while retaining the original adjusted split. Actuation again increased total delay, by 27.59 s/vehicle (12.54 to 41.92). This check was selected after examining the core results, so it supports that particular exception rather than providing an independent test of the whole grid. The present comparison does not isolate the effect of detector placement or shared-lane turning conflicts; those need controlled follow-up experiments.

The study covers one synthetic intersection with shared turn lanes, assumed traffic proportions, and simplified driver behavior. It was not calibrated against field observations. The adjusted plan was selected from a limited split search, so it is not a globally optimal fixed controller. Only three arrival rates were tested in the core grid. Intervals describe variation across simulated traffic realizations, not uncertainty about an entire city. The results therefore identify conditions worth investigating, but they do not predict savings for Baku, Istanbul, or another real network.

## 5. Conclusion

Actuation reduced total delay in most tested scenarios, including 54 of 60 comparisons with adjusted fixed timing. Its advantage narrowed at the highest arrival rate, where six turning scenarios favored adjusted timing once entry delay was included. Approach-level results also showed that a better intersection average can conceal worse outcomes for some vehicles. The next study can use these baselines to examine how detection errors and processing latency affect control decisions, before adding a reinforcement-learning policy.

## AI usage statement

We defined the research questions, designed the methodology, specified the synthetic intersection and signal configurations, and selected the variables, scenarios, and performance measures. We used ChatGPT to help write and run simulation and analysis scripts, turn SUMO outputs into summary statistics, and prepare tables and figures. ChatGPT also assisted with drafting the manuscript and checking the analysis. We are responsible for interpreting the results and for the study’s conclusions.

## References

[1] Eclipse SUMO. “Traffic Lights.” SUMO Documentation. [Online documentation](https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html).

[2] P. Alvarez Lopez, M. Behrisch, L. Bieker-Walz, J. Erdmann, Y.-P. Flötteröd, R. Hilbrich, L. Lücken, J. Rummel, P. Wagner, and E. Wießner. “Microscopic Traffic Simulation using SUMO.” 2018 21st International Conference on Intelligent Transportation Systems (ITSC), pp. 2575–2582, 2018. [doi:10.1109/ITSC.2018.8569938](https://doi.org/10.1109/ITSC.2018.8569938).

[3] Eclipse SUMO. “TripInfo.” SUMO Documentation. [Output definitions](https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html).
