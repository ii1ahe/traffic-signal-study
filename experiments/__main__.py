"""Run with: python -m experiments --help."""
import argparse
import json
from pathlib import Path

from .metrics import extract
from .reporting import summarize
from .runner import PROJECT, Study, validate_settings
from .scenarios import catalog, write_json

def main():
    parser=argparse.ArgumentParser(description='Matched SUMO signal experiments; original tutorial files are preserved.')
    sub=parser.add_subparsers(dest='command',required=True)
    for name in ('list','path','generate','run','tune'):
        p=sub.add_parser(name)
        p.add_argument('--settings',type=Path,default=PROJECT/'experiments/settings.json')
        p.add_argument('--output',type=Path,default=PROJECT/'study_runs')
        if name not in ('path',):
            p.add_argument('--suite',choices=['core','extra','all'])
            p.add_argument('--scenarios',nargs='+')
        if name in ('generate','run'):
            p.add_argument('--seeds',nargs='+',type=int,default=[1])
        if name=='run':
            p.add_argument('--controllers',nargs='+',choices=['fixed','adjusted','actuated'],default=['fixed','adjusted','actuated'])
    for name in ('extract','summarize'):
        p=sub.add_parser(name)
        p.add_argument('--root',type=Path,required=True,help='The fingerprint directory printed by run/path')
    args=parser.parse_args()
    if args.command in ('extract','summarize'):
        if args.command=='extract':
            paths=sorted((args.root/'runs').glob('**/complete.json'))
            if not paths:
                raise ValueError('No completed runs at this root')
            for p in paths:
                extract(p.parent)
            print(f'Re-extracted {len(paths)} runs')
        print(summarize(args.root))
        return
    settings=json.loads(args.settings.read_text())
    validate_settings(settings)
    scenarios=catalog(settings)
    if args.command=='path':
        print(Study(settings,args.output).root)
        return
    if args.scenarios and args.suite:
        raise ValueError('Choose either --scenarios or --suite')
    if args.command in ('run','tune','generate') and not (args.scenarios or args.suite):
        raise ValueError('Specify --scenarios NAME ... or --suite core/extra/all')
    selected=args.scenarios or [k for k,s in scenarios.items() if not args.suite or args.suite=='all' or s['suite']==args.suite]
    for name in selected:
        if name not in scenarios:
            raise ValueError(f'Unknown scenario {name}; use list')
    if args.command=='list':
        for name in selected:
            s=scenarios[name]
            print(f"{name:42} {s['rate']:6} veh/h  arrivals={s['arrival']}")
        print(f'{len(selected)} scenarios')
        return
    if hasattr(args,'seeds'):
        if len(set(args.seeds))!=len(args.seeds) or any(s<0 or s>=2**31 for s in args.seeds):
            raise ValueError('Use distinct seeds in [0, 2^31)')
        if set(args.seeds)&set(settings['tuning_seeds']):
            raise ValueError('Evaluation and tuning seeds must be disjoint')
    study=Study(settings,args.output)
    write_json(study.root/'scenario_catalog.json',scenarios)
    print(f'Study root: {study.root}',flush=True)
    for name in selected:
        scenario=scenarios[name]
        if args.command=='tune':
            print(name,'chosen NS green',study.tune(scenario),flush=True)
            continue
        for seed in args.seeds:
            if args.command=='generate':
                print(study.demand(scenario,seed,'evaluation'),flush=True)
                continue
            for controller in args.controllers:
                print(f'Running {name} seed={seed} {controller}',flush=True)
                metrics=study.run_one(scenario,seed,controller)['overall']
                print(f"  completed {metrics['completed']}/{metrics['planned']} measured vehicles; mean timeLoss={metrics['mean_time_loss_s']}; valid={metrics['valid_simulation']}",flush=True)
    if args.command=='run':
        print('Reports:',summarize(study.root))

if __name__=='__main__':
    try:
        main()
    except (ValueError,RuntimeError,FileNotFoundError) as exc:
        raise SystemExit(str(exc))
