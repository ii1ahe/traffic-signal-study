"""Execute the predeclared core matrix with isolated scenario workers.

Run from the project root: .venv/bin/python scripts/run_core_batch.py
No experiment parameters are changed by parallel execution.
"""
import argparse
import concurrent.futures
import json
import multiprocessing
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.runner import PROJECT, Study
from experiments.scenarios import catalog, write_json
from experiments.reporting import summarize


def run_scenario(study, scenario):
    started = time.monotonic()
    study.tune(scenario)
    invalid = incomplete = 0
    for seed in range(1, 11):
        for controller in ('fixed', 'adjusted', 'actuated'):
            overall = study.run_one(scenario, seed, controller)['overall']
            invalid += not overall['valid_simulation']
            incomplete += not overall['valid_for_complete_delay_comparison']
    return dict(scenario=scenario['id'], evaluation_runs=30, tuning_runs=27,
                invalid_evaluation_runs=invalid, incomplete_evaluation_runs=incomplete,
                elapsed_seconds=round(time.monotonic()-started, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=6)
    args = parser.parse_args()
    if not 1 <= args.workers <= 12:
        parser.error('workers must be between 1 and 12')
    settings = json.loads((PROJECT/'experiments/settings.json').read_text())
    study = Study(settings, PROJECT/'study_runs')
    scenarios = catalog(settings)
    write_json(study.root/'scenario_catalog.json', scenarios)
    status = dict(study_root=str(study.root), expected_scenarios=60,
                  expected_evaluation_runs=1800, expected_tuning_runs=1620,
                  completed=[], errors=[], state='running', workers=args.workers)
    print('Study root:', study.root, flush=True)
    started = time.monotonic()
    # Linux fork avoids a local forkserver socket and keeps network construction
    # in the parent; each worker writes only its assigned scenario directories.
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers,
            mp_context=multiprocessing.get_context('fork')) as pool:
        jobs = {pool.submit(run_scenario, study, s): s['id']
                for s in scenarios.values() if s['suite']=='core'}
        for job in concurrent.futures.as_completed(jobs):
            name = jobs[job]
            try:
                result = job.result()
                status['completed'].append(result)
                print(f"{len(status['completed'])}/60 {name}: "
                      f"invalid={result['invalid_evaluation_runs']}, "
                      f"incomplete={result['incomplete_evaluation_runs']}", flush=True)
            except Exception as exc:
                status['errors'].append(dict(scenario=name, error=repr(exc)))
                print(f'FAILED {name}: {exc!r}', flush=True)
            status['elapsed_seconds'] = round(time.monotonic()-started, 2)
            write_json(study.root/'batch_status.json', status)
    print('Building reports...', flush=True)
    summarize(study.root)
    status['state'] = 'failed' if status['errors'] else 'complete'
    status['elapsed_seconds'] = round(time.monotonic()-started, 2)
    write_json(study.root/'batch_status.json', status)
    print(f"Batch {status['state']}: {status['elapsed_seconds']} seconds", flush=True)
    return bool(status['errors'])


if __name__=='__main__':
    raise SystemExit(main())
