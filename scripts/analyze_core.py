"""Rebuild the evaluation tables from the frozen, audited core batch."""
import argparse
import csv
import hashlib
import itertools
import json
import math
import random
import statistics as stats
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.metrics import save_csv
from experiments.scenarios import write_json

CORE = ROOT / 'study_runs/86c67c62538ceb20'
OUTPUT = ROOT / 'analysis/core_60'
CONTROLLERS = ('fixed', 'adjusted', 'actuated')
COMPARISONS = (('actuated', 'fixed'), ('actuated', 'adjusted'), ('adjusted', 'fixed'))
SEEDS = tuple(range(1, 11))
RATES = (600, 1600, 2800)
PATTERNS = ('balanced', 'one_busy', 'two_opposite', 'two_adjacent', 'three_busy')
PRIMARY = ('mean_time_loss_s', 'mean_total_delay_s')
METRICS = PRIMARY + (
    'mean_depart_delay_s', 'mean_waiting_s', 'p95_waiting_s', 'mean_duration_s',
    'worst_approach_mean_time_loss_s', 'mean_total_halted', 'max_total_halted',
    'mean_total_pending', 'max_total_pending', 'throughput_vph', 'completion_fraction',
)
GROUP_METRICS = PRIMARY + ('mean_waiting_s', 'p95_waiting_s', 'mean_depart_delay_s')
SOURCE_FILES = (
    'scenario_catalog.json', 'provenance.json', 'reports/run_summary.csv',
    'reports/core_results_readable.csv', 'reports/controller_summary.csv',
    'reports/paired_comparisons.csv', 'reports/group_summary.csv',
    'reports/core_audit.json', 'reports/excluded_comparisons.csv',
)
CONTRASTS = {
    'B_minus_A': {'B': 1, 'A': -1},
    'D_minus_C': {'D': 1, 'C': -1},
    'C_minus_A': {'C': 1, 'A': -1},
    'D_minus_B': {'D': 1, 'B': -1},
    'interaction': {'D': 1, 'C': -1, 'B': -1, 'A': 1},
}
TOL = 1e-8


def require(condition, label):
    if not condition:
        raise ValueError(label)


def agree(left, right):
    return math.isclose(float(left), float(right), abs_tol=TOL, rel_tol=1e-10)


def read_csv(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bootstrap_draws():
    rng = random.Random(293)
    return [rng.choices(range(len(SEEDS)), k=len(SEEDS)) for _ in range(2000)]


DRAWS = bootstrap_draws()


def interval(values):
    # Indexing a seed-level subgroup mean is equivalent to resampling the
    # same seed block across every scenario and then averaging the scenarios.
    resampled = sorted(sum(values[i] for i in draw) / len(draw) for draw in DRAWS)
    return tuple(resampled[math.ceil(q * len(resampled)) - 1] for q in (.025, .975))


def reduction(candidate, baseline):
    return 100 * (baseline - candidate) / baseline if baseline else None


def read_core(root):
    catalog = json.loads((root / 'scenario_catalog.json').read_text())
    provenance = json.loads((root / 'provenance.json').read_text())
    require(frozenset(provenance['settings']['tuning_seeds']).isdisjoint(SEEDS), 'Seed overlap')
    factors = {name: dict(case=entry['case'], pattern=entry['pattern'], volume_vph=entry['rate'])
               for name, entry in catalog.items() if entry['suite'] == 'core'}
    design = {(f['case'], f['pattern'], f['volume_vph']) for f in factors.values()}
    require(len(factors) == 60 and design == set(itertools.product('ABCD', PATTERNS, RATES)), 'Factor matrix')
    rows = read_csv(root / 'reports/run_summary.csv')
    expected = set(itertools.product(factors, SEEDS, CONTROLLERS))
    raw_keys = [(r['scenario'], int(r['seed']), r['controller']) for r in rows]
    require(len(rows) == len(expected) and set(raw_keys) == expected, 'Run coverage')
    audit = json.loads((root / 'reports/core_audit.json').read_text())
    require(audit['evaluation_runs'] == 1800 and audit['matched_controller_triplets'] == 600
            and not audit['invalid_evaluation_runs'] and audit['incomplete_evaluation_runs'] == 0, 'Audit mismatch')
    require(not read_csv(root / 'reports/excluded_comparisons.csv'), 'Source exclusions')
    runs = {}
    for key, row in zip(raw_keys, rows):
        scenario, seed, controller = key
        numeric = {metric: float(row[metric]) for metric in METRICS}
        require(all(math.isfinite(v) and v >= 0 for v in numeric.values()), f'Non-finite/negative metric {key}')
        planned = factors[scenario]['volume_vph'] // 4
        require(int(row['planned']) == int(row['completed']) == planned
                and numeric['completion_fraction'] == 1
                and row['valid_simulation'] == row['valid_for_complete_delay_comparison'] == 'True'
                and all(int(row[k]) == 0 for k in ('collisions', 'teleports', 'unfinished', 'uninserted', 'removed')),
                f'Run eligibility {key}')
        require(agree(numeric[PRIMARY[1]], numeric[PRIMARY[0]] + numeric['mean_depart_delay_s']), f'Total delay {key}')
        receipt = root / 'runs/evaluation' / scenario / str(seed) / controller / 'metrics.json'
        recorded = json.loads(receipt.read_text())
        require((recorded['scenario'], recorded['seed'], recorded['controller']) == key
                and recorded['demand_sha256'] == row['demand_sha256']
                and all(agree(recorded['overall'][m], numeric[m]) for m in METRICS)
                and recorded['overall']['valid_for_complete_delay_comparison'], f'Extracted result mismatch {key}')
        runs[key] = dict(row, **numeric, **factors[scenario])
    for scenario, seed in itertools.product(factors, SEEDS):
        hashes = {runs[scenario, seed, c]['demand_sha256'] for c in CONTROLLERS}
        require(len(hashes) == 1 and len(next(iter(hashes))) == 64, f'Input matching {scenario}, {seed}')
    return factors, runs


def series(runs, scenario, controller, metric):
    return [runs[scenario, seed, controller][metric] for seed in SEEDS]


def difference(runs, scenario, a, b, metric):
    return [x - y for x, y in zip(series(runs, scenario, a, metric), series(runs, scenario, b, metric))]


def label(a, b):
    return a + '_minus_' + b


def build_master(root, factors, runs):
    reference = {r['scenario']: r for r in read_csv(root / 'reports/core_results_readable.csv')}
    controller_reference = read_csv(root / 'reports/controller_summary.csv')
    require(set(reference) == set(factors) and len(controller_reference) == 1800, 'Summary coverage')
    master = {}
    for name, factor in factors.items():
        row = dict(scenario=name, **factor, repetitions_per_controller=len(SEEDS))
        source = reference[name]
        require(all(str(value) == source[key] for key, value in factor.items()), f'Summary factors {name}')
        for controller, metric in itertools.product(CONTROLLERS, METRICS):
            values = series(runs, name, controller, metric)
            row[f'{controller}_{metric}'] = stats.mean(values)
            row[f'{controller}_{metric}_seed_sd'] = stats.stdev(values)
            if f'{controller}_{metric}' in source:
                require(agree(row[f'{controller}_{metric}'], source[f'{controller}_{metric}']), f'Master mean {name}/{controller}/{metric}')
        split = {int(runs[name, seed, 'adjusted']['ns_green']) for seed in SEEDS}
        selection = json.loads((root / 'tuning' / name / 'selection.json').read_text())
        require(split == {selection['ns_green']}, f'Frozen split {name}')
        row['adjusted_ns_green_s'] = split.pop()
        row['adjusted_ew_green_s'] = 84 - row['adjusted_ns_green_s']
        for c in CONTROLLERS:
            require(agree(row[f'{c}_{PRIMARY[0]}_seed_sd'], source[c+'_time_loss_sd_s']), f'Master SD {name}/{c}')
        for a, b in COMPARISONS:
            for metric in PRIMARY:
                row[f'{label(a,b)}_{metric}'] = row[f'{a}_{metric}'] - row[f'{b}_{metric}']
                row[f'{label(a,b)}_{metric}_reduction_percent'] = reduction(row[f'{a}_{metric}'], row[f'{b}_{metric}'])
        master[name] = row
    for row in controller_reference:
        base, metric, controller = master[row['scenario']], row['metric'], row['controller']
        require(int(row['runs_used']) == 10 and agree(base[f'{controller}_{metric}'], row['mean'])
                and agree(base[f'{controller}_{metric}_seed_sd'], row['standard_deviation']), 'Controller summary mismatch')
    return master


def paired(root, master, runs):
    reference = {(r['scenario'], r['comparison'], r['metric']): r
                 for r in read_csv(root / 'reports/paired_comparisons.csv')}
    rows = []
    for name, (a, b), metric in itertools.product(master, COMPARISONS, PRIMARY):
        values = difference(runs, name, a, b, metric)
        low, high = interval(values)
        comparison = label(a, b)
        base = master[name]
        src = reference[name, comparison, metric]
        effect = stats.mean(values)
        require(int(src['paired_runs']) == 10 and all(agree(v, src[k]) for v, k in
                zip((effect, low, high), ('mean_difference', 'bootstrap_95_lower', 'bootstrap_95_upper'))),
                f'Existing paired report mismatch {name}/{comparison}/{metric}')
        rows.append(dict(scenario=name, comparison=comparison, metric=metric, paired_seeds=10,
                         effect_s=effect, reduction_percent=base[f'{comparison}_{metric}_reduction_percent'],
                         ci_lower_s=low, ci_upper_s=high,
                         improved_seeds=sum(v < -TOL for v in values), worsened_seeds=sum(v > TOL for v in values),
                         tied_seeds=sum(abs(v) <= TOL for v in values), seed_sd_s=stats.stdev(values)))
    return rows


def overview(names, runs, master, **group):
    row = dict(**group, scenario_count=len(names), runs_per_controller=10*len(names), seed_blocks=10,
               cohort_trips_per_controller=sum(int(runs[s, r, 'fixed']['planned']) for s,r in itertools.product(names, SEEDS)))
    for controller, metric in itertools.product(CONTROLLERS, METRICS):
        blocks = [stats.mean(runs[s, r, controller][metric] for s in names) for r in SEEDS]
        prefix = f'{controller}_{metric}'
        row[prefix] = stats.mean(blocks)
        require(agree(row[prefix], stats.mean(master[s][prefix] for s in names)), f'Equal weights {group}/{prefix}')
        if metric in PRIMARY:
            row[prefix+'_ci_lower'], row[prefix+'_ci_upper'] = interval(blocks)
    for (a, b), metric in itertools.product(COMPARISONS, PRIMARY):
        blocks = [stats.mean(runs[s, r, a][metric] - runs[s, r, b][metric] for s in names) for r in SEEDS]
        prefix = f'{label(a,b)}_{metric}'
        row[prefix] = stats.mean(blocks)
        require(agree(row[prefix], row[f'{a}_{metric}'] - row[f'{b}_{metric}']), f'Subgroup difference {group}/{prefix}')
        row[prefix+'_ci_lower'], row[prefix+'_ci_upper'] = interval(blocks)
        row[prefix+'_reduction_percent'] = reduction(row[f'{a}_{metric}'], row[f'{b}_{metric}'])
    return row


def contrasts(factors, runs):
    lookup = {(f['case'], f['pattern'], f['volume_vph']): name for name, f in factors.items()}
    out = []
    targets = [(c, (c,)) for c in CONTROLLERS] + [(label(a,b), (a,b)) for a,b in COMPARISONS[:2]]
    for pattern, rate, (target, controllers), metric, (contrast, terms) in itertools.product(
            PATTERNS, RATES, targets, PRIMARY, CONTRASTS.items()):
        case_names = {case: lookup[case, pattern, rate] for case in terms}
        values = []
        for seed in SEEDS:
            weighted = []
            for case, coefficient in terms.items():
                condition = [runs[case_names[case], seed, c][metric] for c in controllers]
                weighted.append(coefficient*(condition[0] - sum(condition[1:])))
            values.append(sum(weighted))
        low, high = interval(values)
        out.append(dict(pattern=pattern, volume_vph=rate, target=target, contrast=contrast, metric=metric,
                        effect_s=stats.mean(values), ci_lower_s=low, ci_upper_s=high,
                        **{f'seed_{seed}_effect_s': v for seed,v in zip(SEEDS,values)}))
    return out


def fairness(root, factors, master, runs):
    rows = read_csv(root / 'reports/group_summary.csv')
    grouped = defaultdict(list)
    seen = set()
    for row in rows:
        scenario, seed, controller = row['scenario'], int(row['seed']), row['controller']
        run = runs[scenario, seed, controller]
        key = (scenario, controller, row['group_type'], row['group'])
        require((*key, seed) not in seen and row['demand_sha256'] == run['demand_sha256'], 'Group matching')
        seen.add((*key, seed))
        grouped[key].append(row)
    require(len(rows) == 34200, 'Group coverage')
    summary = []
    for (scenario, controller, kind, group), values in grouped.items():
        require({int(v['seed']) for v in values} == set(SEEDS), 'Group seeds')
        counts = [int(v['planned']) for v in values]
        row = dict(scenario=scenario, **factors[scenario], controller=controller, group=group,
                   group_type=kind, planned_trips=sum(counts), min_vehicles_per_seed=min(counts),
                   max_vehicles_per_seed=max(counts), nonempty_seeds=sum(n>0 for n in counts))
        for metric in GROUP_METRICS:
            present = [float(v[metric]) for v in values if v[metric] != '']
            require(len(present) == row['nonempty_seeds'], 'Missing or zero-filled group values')
            row[metric] = stats.mean(present) if present else None
        for baseline in ('fixed','adjusted'):
            comparator = {int(v['seed']):v for v in grouped[scenario,baseline,kind,group]}
            require(all(int(v['planned'])==int(comparator[int(v['seed'])]['planned']) for v in values), 'Unequal group cohorts')
            for metric in GROUP_METRICS:
                a, b = row[metric], [float(comparator[int(v['seed'])][metric]) for v in values if v[metric]!='']
                row[f'{metric}_minus_{baseline}'] = a-stats.mean(b) if b else None
        summary.append(row)
    require(sum(r['group_type']=='approach' for r in summary)==720, 'Approach coverage')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=CORE)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    output = args.output
    data, tables = output/'data', output/'tables'
    for path in (data, tables):
        path.mkdir(parents=True, exist_ok=True)
    factors, runs = read_core(args.root)
    master = build_master(args.root, factors, runs)
    pairs = paired(args.root, master, runs)
    save_csv(data/'evaluation_runs.csv', runs.values())
    save_csv(tables/'S1_master_scenarios.csv', master.values(), list(next(iter(master.values()))))
    save_csv(tables/'S2_paired_delays.csv', pairs, list(pairs[0]))
    save_csv(data/'paired_seed_differences.csv', (
        dict(scenario=s, seed=r, comparison=label(a,b), metric=m, effect_s=runs[s,r,a][m]-runs[s,r,b][m])
        for s,r,(a,b),m in itertools.product(factors, SEEDS, COMPARISONS, PRIMARY)))
    for index, (factor, levels, expected) in enumerate(
            [('volume_vph', RATES, 20), ('pattern', PATTERNS, 12), ('case', 'ABCD', 15)], 1):
        grouped = []
        for level in levels:
            names = [s for s, f in factors.items() if f[factor] == level]
            require(len(names) == expected, f'Subgroup size {factor}={level}')
            grouped.append(overview(names, runs, master, **{factor: level}))
            save_csv(tables/f'detail_{factor}_{level}.csv', (master[s] for s in names), list(master[names[0]]))
        save_csv(tables/f'O{index}_{factor}.csv', grouped, list(grouped[0]))
    grouped = fairness(args.root, factors, master, runs)
    save_csv(tables/'S3_approach_fairness.csv', (r for r in grouped if r['group_type']=='approach'), list(grouped[0]))
    save_csv(data/'movement_summaries.csv', (r for r in grouped if r['group_type']!='approach'), list(grouped[0]))
    effects = contrasts(factors, runs)
    save_csv(tables/'S5_factorial_contrasts.csv', (r for r in effects if r['target'] in CONTROLLERS), list(effects[0]))
    save_csv(data/'factorial_controller_advantage.csv', (r for r in effects if r['target'] not in CONTROLLERS), list(effects[0]))
    write_json(data/'grid_summary.json', overview(list(factors), runs, master, scope='all 60 scenarios'))
    write_json(output/'analysis_manifest.json', dict(
        generated_utc=datetime.now(timezone.utc).isoformat(), input_root=str(args.root.resolve()),
        python=sys.version, input_sha256={p:sha(args.root/p) for p in SOURCE_FILES},
        code_sha256={str(Path(__file__).relative_to(ROOT)):sha(Path(__file__))},
        exclusions=[], grouping='Equal scenario and seed weights. One seed block per evaluation seed.',
        bootstrap=dict(resamples=2000, rng_seed=293, percentile='nearest rank', interpretation='exploratory pointwise intervals')))
    write_json(output/'checks.json', dict(
        status='passed', core_runs=len(runs), matched_triplets=len(runs)//3, scenarios=len(factors),
        checks=['complete unique factor grid and coverage', 'matched demand checksums',
                'planned/measured cohorts and audit flags', 'finite nonnegative metrics and additive delay',
                'run CSV agrees with saved metrics', 'existing means and seed SDs reproduced',
                'existing paired means and confidence limits reproduced', 'equal scenario weights',
                'group cohort matching and empty group handling']))
    print(f'Checked {len(runs)} runs and reproduced the existing summaries and paired intervals.')


if __name__ == '__main__':
    main()
