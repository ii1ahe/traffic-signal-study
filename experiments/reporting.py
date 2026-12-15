"""CSV reports and paired uncertainty across seeds, never across individual cars."""
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

from .metrics import percentile, save_csv

METRICS = ['mean_time_loss_s', 'mean_total_delay_s', 'mean_waiting_s', 'p95_waiting_s',
           'worst_approach_mean_time_loss_s', 'mean_total_halted', 'max_total_halted',
           'mean_total_pending', 'completion_fraction', 'throughput_vph']

def bootstrap(values):
    if len(values) < 2:
        return None, None
    random_source = random.Random(293)
    means = [mean(random_source.choices(values, k=len(values))) for _ in range(2000)]
    return percentile(means, .025), percentile(means, .975)

def summarize(root):
    root = Path(root)
    results = [json.loads((p.parent/'metrics.json').read_text()) for p in sorted((root/'runs/evaluation').glob('**/complete.json'))]
    if not results:
        raise ValueError('No extracted evaluation results found')
    directory = root/'reports'
    directory.mkdir(exist_ok=True)
    run_rows, group_rows = [], []
    buckets = defaultdict(list)
    pairs = defaultdict(dict)
    for r in results:
        base = {k:r[k] for k in ('scenario','seed','controller','ns_green','demand_sha256')}
        run_rows.append(dict(base, **r['overall']))
        group_rows.extend(dict(base, **g) for g in r['groups'])
        buckets[r['scenario'],r['controller']].append(r)
        pairs[r['scenario'],r['seed']][r['controller']] = r
    save_csv(directory/'run_summary.csv',run_rows)
    save_csv(directory/'group_summary.csv',group_rows)
    aggregate = []
    for (scenario,controller), runs in sorted(buckets.items()):
        for metric in METRICS:
            values=[r['overall'][metric] for r in runs if r['overall']['valid_simulation'] and r['overall'].get(metric) is not None]
            # Worst approach can otherwise hide an unfinished approach.
            if metric in ['worst_approach_mean_time_loss_s']:
                values=[r['overall'][metric] for r in runs if r['overall']['valid_for_complete_delay_comparison'] and r['overall'].get(metric) is not None]
            aggregate.append(dict(scenario=scenario,controller=controller,metric=metric,
                                  runs_total=len(runs),runs_used=len(values),
                                  mean=mean(values) if values else None,
                                  standard_deviation=stdev(values) if len(values)>1 else None))
    save_csv(directory/'controller_summary.csv', aggregate)
    paired_values = defaultdict(list)
    skipped = []
    for (scenario,seed), runs in sorted(pairs.items()):
        for first,second in [('actuated','fixed'),('actuated','adjusted'),('adjusted','fixed')]:
            if first not in runs or second not in runs:
                skipped.append(dict(scenario=scenario,seed=seed,comparison=f'{first}_minus_{second}',reason='missing_controller'))
                continue
            a,b = runs[first],runs[second]
            if a['demand_sha256'] != b['demand_sha256']:
                raise ValueError(f'Unmatched demand in {scenario}, seed {seed}')
            for metric in METRICS:
                x,y = a['overall'].get(metric), b['overall'].get(metric)
                valid = a['overall']['valid_simulation'] and b['overall']['valid_simulation']
                delay_metric = metric in ['mean_time_loss_s','mean_total_delay_s','mean_waiting_s','p95_waiting_s','worst_approach_mean_time_loss_s']
                if delay_metric:
                    valid = valid and a['overall']['valid_for_complete_delay_comparison'] and b['overall']['valid_for_complete_delay_comparison']
                if valid and x is not None and y is not None:
                    paired_values[scenario,first,second,metric].append(x-y)
                else:
                    skipped.append(dict(scenario=scenario,seed=seed,comparison=f'{first}_minus_{second}',reason='invalid_or_incomplete_'+metric))
    compared=[]
    for (scenario,first,second,metric),values in sorted(paired_values.items()):
        lo,hi=bootstrap(values)
        compared.append(dict(scenario=scenario,comparison=f'{first}_minus_{second}',metric=metric,
                             paired_runs=len(values),mean_difference=mean(values),
                             bootstrap_95_lower=lo,bootstrap_95_upper=hi,
                             status='pilot_less_than_10_pairs' if len(values)<10 else 'exploratory_interval'))
    save_csv(directory/'paired_comparisons.csv',compared,
             ['scenario','comparison','metric','paired_runs','mean_difference',
              'bootstrap_95_lower','bootstrap_95_upper','status'])
    save_csv(directory/'excluded_comparisons.csv',skipped,
             ['scenario','seed','comparison','reason'])
    return directory
