"""Validate and summarize follow-ups separately from the core results."""
import gzip
import itertools
import json
import math
import random
import statistics as stats
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from analyze_core import (CORE, OUTPUT, PRIMARY, COMPARISONS, CONTROLLERS, TOL,
                          agree, label, read_csv, require, sha)
from experiments.metrics import save_csv
from experiments.scenarios import write_json

SUPPORT = ('mean_total_halted','mean_total_pending','throughput_vph','completion_fraction',
           'mean_depart_delay_s','mean_accrued_delay_lower_bound_s','p95_waiting_s')


def load_run(root, scenario, seed, controller, role='evaluation'):
    directory = root/'runs'/role/scenario/str(seed)/controller
    receipt = json.loads((directory/'complete.json').read_text())
    request = json.loads((directory/'run.json').read_text())
    for name, expected in receipt['file_sha256'].items():
        require(sha(directory/name)==expected, f'Changed output {directory/name}')
    manifest = Path(request['demand_manifest'])
    require(sha(manifest)==request['manifest_sha256']
            and sha(manifest.with_name('traffic.rou.xml'))==request['demand_sha256'], f'Changed input {directory}')
    metrics = json.loads((directory/'metrics.json').read_text())
    require(receipt['returncode']==0 and (metrics['scenario'],metrics['seed'],metrics['role'])==(scenario,seed,role),
            f'Invalid receipt {directory}')
    overall = metrics['overall']
    require(overall['valid_simulation'] == receipt['valid'], f'Validity mismatch {directory}')
    require(overall['planned']==sum(overall[k] for k in ('completed','unfinished','uninserted','removed')),
            f'Trip accounting {directory}')
    require(overall['valid_for_complete_delay_comparison']==(overall['valid_simulation']
            and overall['planned']==overall['completed'] and overall['planned']>0), f'Eligibility {directory}')
    require(not overall['valid_for_complete_delay_comparison'] or agree(overall[PRIMARY[1]],overall[PRIMARY[0]]+overall['mean_depart_delay_s']),
            f'Additive delay {directory}')
    require(overall['completed']==overall['planned'] or all(overall[m] is None for m in PRIMARY), f'Censored delay {directory}')
    return metrics, request


def bootstrap(values):
    if len(values)<2:
        return None,None
    rng=random.Random(293)
    draws=sorted(stats.mean(rng.choices(values,k=len(values))) for _ in range(2000))
    return tuple(draws[math.ceil(q*2000)-1] for q in (.025,.975))


def raw_trip_check(root, scenario, seed, controller, metrics, request):
    directory=root/'runs/evaluation'/scenario/str(seed)/controller
    with gzip.open(directory/'tripinfo.xml.gz') as stream:
        trips={t.get('id'):t for t in ET.parse(stream).getroot().findall('tripinfo')}
    cars=json.loads(Path(request['demand_manifest']).read_text())['vehicles']
    arrivals=[trips[c['id']] for c in cars if c['cohort'] and c['id'] in trips and float(trips[c['id']].get('arrival'))>=0
              and not trips[c['id']].get('vaporized')]
    overall=metrics['overall']
    require(len(arrivals)==overall['completed'], f'Raw completion count {directory}')
    if overall['valid_for_complete_delay_comparison']:
        require(agree(stats.mean(float(t.get('timeLoss')) for t in arrivals),overall[PRIMARY[0]])
                and agree(stats.mean(float(t.get('timeLoss'))+float(t.get('departDelay')) for t in arrivals),overall[PRIMARY[1]]),
                f'Raw delay mismatch {directory}')


def mean_or_blank(values):
    return stats.mean(values) if values else None


def main():
    plans={}
    for name in ('followup_batches.json','window_batches.json'):
        plans.update(json.loads((OUTPUT/name).read_text()))
    checked,tuned={},0
    run_data={}
    rows,paired=[],[]
    for batch, plan in plans.items():
        root=Path(plan['root'])
        seeds=plan['evaluation_seeds']
        scenarios=plan['scenario_ids']
        config=json.loads((root/'provenance.json').read_text())['settings']
        require(set(seeds).isdisjoint(config['tuning_seeds']), f'Overlapping seeds {batch}')
        require(len(list((root/'runs/evaluation').glob('*/*/*/complete.json')))==plan['evaluation_runs'], f'Evaluation coverage {batch}')
        require(len(list((root/'runs/tuning').glob('*/*/*/complete.json')))==plan['tuning_runs'], f'Tuning coverage {batch}')
        for scenario in scenarios:
            if plan['frozen_original_split']:
                split_root=CORE if batch=='fresh_seeds' else Path(plans['supplemental']['root'])
                split=json.loads((split_root/'tuning'/scenario/'selection.json').read_text())['ns_green']
            else:
                candidates=[]
                for ns in config['ns_green_candidates']:
                    group=[]
                    for seed in config['tuning_seeds']:
                        metrics,request=load_run(root,scenario,seed,'adjusted_ns'+str(ns),'tuning')
                        require(metrics['ns_green']==ns and request['settings']==config,'Invalid tuning configuration')
                        group.append(metrics['overall'])
                        tuned+=1
                    if all(r['valid_simulation'] for r in group):
                        candidates.append((stats.mean(r['planned']-r['completed'] for r in group),
                                           stats.mean(r['mean_accrued_delay_lower_bound_s'] for r in group),abs(ns-42),ns))
                split=min(candidates)[-1]
                require(split==json.loads((root/'tuning'/scenario/'selection.json').read_text())['ns_green'], 'Tuning selection mismatch')
            for seed in seeds:
                hashes=set()
                for controller in CONTROLLERS:
                    metrics,request=load_run(root,scenario,seed,controller)
                    require(request['settings']==config and (controller!='adjusted' or metrics['ns_green']==split),
                            'Frozen timing or settings mismatch')
                    hashes.add(metrics['demand_sha256'])
                    if seed==seeds[0]:
                        raw_trip_check(root,scenario,seed,controller,metrics,request)
                    run_data[batch,scenario,seed,controller]=metrics
                require(len(hashes)==1, 'Mismatched paired requests')
            for controller in CONTROLLERS:
                material=[run_data[batch,scenario,seed,controller]['overall'] for seed in seeds]
                valid=[r for r in material if r['valid_simulation']]
                eligible=[r for r in valid if r['valid_for_complete_delay_comparison']]
                summary=dict(batch=batch,scenario=scenario,controller=controller,n_runs=len(material),valid_runs=len(valid),
                             full_cohort_runs=len(eligible),adjusted_ns_green_s=split if controller=='adjusted' else None,
                             total_planned=sum(r['planned'] for r in material),total_completed=sum(r['completed'] for r in material),
                             total_pending_at_horizon=sum(r['uninserted'] for r in material),
                             total_active_at_horizon=sum(r['unfinished'] for r in material))
                for metric in PRIMARY+SUPPORT:
                    summary[metric]=mean_or_blank([r[metric] for r in (eligible if metric in PRIMARY else valid) if r.get(metric) is not None])
                summary['recovery_observed_runs']=sum(r.get('recovery_status')=='observed' for r in valid) if scenario=='extra_surge' else None
                summary['recovery_seconds_when_observed']=mean_or_blank([r['recovery_seconds'] for r in valid if r.get('recovery_status')=='observed'])
                rows.append(summary)
            for a,b in COMPARISONS:
                for metric in PRIMARY+SUPPORT:
                    values=[]
                    for seed in seeds:
                        x,y=(run_data[batch,scenario,seed,c]['overall'] for c in (a,b))
                        if not (x['valid_simulation'] and y['valid_simulation']):
                            continue
                        if metric in PRIMARY and not (x['valid_for_complete_delay_comparison'] and y['valid_for_complete_delay_comparison']):
                            continue
                        if x.get(metric) is not None and y.get(metric) is not None:
                            values.append(x[metric]-y[metric])
                    lo,hi=bootstrap(values)
                    paired.append(dict(batch=batch,scenario=scenario,comparison=label(a,b),metric=metric,
                                       eligible_pairs=len(values),planned_pairs=len(seeds),effect=mean_or_blank(values),ci_lower=lo,ci_upper=hi,
                                       negative=sum(v<-TOL for v in values),positive=sum(v>TOL for v in values)))
        checked[batch]=dict(evaluation_runs=plan['evaluation_runs'],preparation_runs=plan['tuning_runs'])
    for (batch,scenario,seed,controller),r in run_data.items():
        if batch=='wider_split' and controller!='adjusted':
            old=run_data['fresh_seeds',scenario,seed,controller]
            require(r['demand_sha256']==old['demand_sha256'] and r['overall']==old['overall'], 'Fixed/actuated comparison changed under split search')
        if batch=='extended_overload_drain':
            old=run_data['supplemental',scenario,seed,controller]
            require(r['demand_sha256']==old['demand_sha256'], 'Drain demand changed')
            require(all(agree(r['overall'][m],old['overall'][m]) for m in
                        ('throughput_vph','mean_total_halted','mean_total_pending')), 'Drain changed the measurement window')
    for batch, counts in checked.items():
        records=[r for (b,*_),r in run_data.items() if b==batch]
        counts['invalid_evaluations']=sum(not r['overall']['valid_simulation'] for r in records)
        counts['incomplete_cohorts']=sum(r['overall']['completed']<r['overall']['planned'] for r in records)
    save_csv(OUTPUT/'data/followup_controller_summary.csv',rows)
    save_csv(OUTPUT/'data/followup_paired_comparisons.csv',paired)
    save_csv(OUTPUT/'data/followup_runs.csv',
             (dict(batch=b,scenario=s,seed=r,controller=c,**m['overall']) for (b,s,r,c),m in run_data.items()))
    write_json(OUTPUT/'data/followup_checks.json', checked)
    print(json.dumps(checked,indent=2))


if __name__=='__main__':
    main()
