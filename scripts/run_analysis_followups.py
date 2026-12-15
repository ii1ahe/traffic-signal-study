"""Run follow-up batches in isolated roots and freeze original splits for replication."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import json
import multiprocessing
from pathlib import Path

from analyze_core import CORE, OUTPUT, PRIMARY, ROOT, CONTROLLERS
from experiments.runner import Study
from experiments.scenarios import catalog, write_json


def run_case(study, scenario, seeds, split=None):
    if split is None:
        split = study.tune(scenario)
    for seed in seeds:
        for controller in CONTROLLERS:
            study.run_one(scenario, seed, controller, ns_green=split if controller=='adjusted' else None)
    return scenario['id']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=6)
    args = parser.parse_args()
    settings = json.loads((CORE/'provenance.json').read_text())['settings']
    cases = catalog(settings)
    with (OUTPUT/'tables/S2_paired_delays.csv').open() as stream:
        primary = [row for row in csv.DictReader(stream)
                   if row['comparison']=='actuated_minus_adjusted' and row['metric']==PRIMARY[1]]
    ambiguous = sorted(r['scenario'] for r in primary if float(r['ci_lower_s'])<=0<=float(r['ci_upper_s']))
    clear_losses = sorted(r['scenario'] for r in primary if float(r['ci_lower_s'])>0)
    boundary_cases = ['core_C_two_opposite_high', 'core_D_two_opposite_high']
    for scenario in boundary_cases:
        chosen = json.loads((CORE/'tuning'/scenario/'selection.json').read_text())
        if chosen['ns_green'] != min(settings['ns_green_candidates']):
            raise ValueError('Expected boundary solution for '+scenario)
    batches = [
        ('supplemental', settings, [s for s in cases if cases[s]['suite']=='extra'], range(1,11), False),
        ('fresh_seeds', settings, ambiguous+clear_losses, range(11,31), True),
        ('wider_split', dict(settings, ns_green_candidates=[18,21]+settings['ns_green_candidates']),
         boundary_cases, range(11,31), False),
    ]
    plans = {}
    with ProcessPoolExecutor(max_workers=args.workers, mp_context=multiprocessing.get_context('fork')) as pool:
        pending = {}
        for name, config, names, seeds, freeze in batches:
            study = Study(config, ROOT/'study_runs/followups'/name)
            write_json(study.root/'scenario_catalog.json', catalog(config))
            plans[name] = dict(root=str(study.root), scenario_ids=names, evaluation_seeds=list(seeds),
                               evaluation_runs=len(names)*len(seeds)*3,
                               tuning_runs=0 if freeze else len(names)*len(config['ns_green_candidates'])*len(config['tuning_seeds']),
                               frozen_original_split=freeze)
            for scenario in names:
                split = json.loads((CORE/'tuning'/scenario/'selection.json').read_text())['ns_green'] if freeze else None
                pending[pool.submit(run_case, study, cases[scenario], list(seeds), split)] = name
        write_json(OUTPUT/'followup_batches.json', plans)
        for future in as_completed(pending):
            print(pending[future], future.result(), flush=True)


if __name__=='__main__':
    main()
