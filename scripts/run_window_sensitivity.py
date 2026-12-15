"""Check longer observation and drain windows in independent study roots."""
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import multiprocessing
from pathlib import Path

from analyze_core import CORE, OUTPUT, ROOT
from run_analysis_followups import run_case
from experiments.runner import Study
from experiments.scenarios import catalog, write_json


def main():
    base = json.loads((CORE/'provenance.json').read_text())['settings']
    longer = dict(base, warmup_seconds=600, measurement_seconds=1800)
    drain = dict(base, max_drain_seconds=3600)
    specs = [
        ('longer_observation', longer, ['core_D_three_busy_high','core_C_one_busy_high'], False),
        ('extended_overload_drain', drain, ['extra_overload'], True),
    ]
    supplemental = json.loads((OUTPUT/'followup_batches.json').read_text())['supplemental']
    overload_choice = Path(supplemental['root'])/'tuning/extra_overload/selection.json'
    plans = {}
    with ProcessPoolExecutor(max_workers=3, mp_context=multiprocessing.get_context('fork')) as pool:
        pending = []
        for tag, setting, names, freeze in specs:
            study = Study(setting, ROOT/'study_runs/followups'/tag)
            cases = catalog(setting)
            write_json(study.root/'scenario_catalog.json',cases)
            seed_ids = list(range(1,11))
            plans[tag] = dict(root=str(study.root), scenario_ids=names, evaluation_seeds=seed_ids,
                              evaluation_runs=len(names)*30, tuning_runs=0 if freeze else len(names)*27,
                              frozen_original_split=freeze)
            for name in names:
                split = json.loads(overload_choice.read_text())['ns_green'] if freeze else None
                pending.append(pool.submit(run_case,study,cases[name],seed_ids,split))
        write_json(OUTPUT/'window_batches.json',plans)
        for job in as_completed(pending):
            print('Window sensitivity',job.result(),flush=True)


if __name__=='__main__':
    main()
