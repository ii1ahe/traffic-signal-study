"""Verify delivered tables, plotted values, and key claims against the source runs."""
import csv
import itertools
import json
import math
import platform
import re
import subprocess
from collections import Counter, defaultdict
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from analyze_core import CORE, OUTPUT, ROOT, SOURCE_FILES, CONTROLLERS, PRIMARY, RATES, PATTERNS, read_csv, require, agree, sha
from experiments.scenarios import write_json

ZERO=Decimal(0)


class ReportLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references=[]
        self.details=0

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=='details':
            self.details+=1
        for name in ('href','src'):
            if name in attrs and not attrs[name].startswith('#'):
                self.references.append(attrs[name])


def verify():
    manifest_path=OUTPUT/'analysis_manifest.json'
    manifest=json.loads(manifest_path.read_text())
    require(manifest['input_sha256']=={p:sha(CORE/p) for p in SOURCE_FILES}, 'Frozen input changed')
    source={(r['scenario'],r['controller'],int(r['seed'])):r for r in read_csv(CORE/'reports/run_summary.csv')}
    master={r['scenario']:r for r in read_csv(OUTPUT/'tables/S1_master_scenarios.csv')}
    categories={'volume_vph':tuple(map(str,RATES)),'pattern':PATTERNS,'case':tuple('ABCD')}
    tdir=OUTPUT/'tables'
    require(len(source)==1800 and len(master)==60 and len(list(tdir.glob('*.csv')))==20,'Core table coverage')
    for factor,levels in categories.items():
        overview={x[factor]:x for x in read_csv(next(tdir.glob('O?_'+factor+'.csv')))}
        for level in levels:
            names={s for s,r in master.items() if r[factor]==level}
            detail=read_csv(tdir/f'detail_{factor}_{level}.csv')
            require(len(detail)==len(names)==int(overview[level]['scenario_count'])
                    and {d['scenario'] for d in detail}==names, 'Subgroup membership '+level)
            for controller,metric in itertools.product(CONTROLLERS,PRIMARY):
                values=[Decimal(row[metric]) for (name,c,_),row in source.items() if name in names and c==controller]
                expected=sum(values,ZERO)/len(values)
                require(agree(expected,overview[level][controller+'_'+metric]), 'Independent regrouping '+level)
    paired=read_csv(tdir/'S2_paired_delays.csv')
    require(len(paired)==360, 'Paired table coverage')
    for row in paired:
        a,b=row['comparison'].split('_minus_')
        key=row['scenario']; metric=row['metric']
        candidate=[Decimal(source[key,a,i][metric]) for i in range(1,11)]
        base=[Decimal(source[key,b,i][metric]) for i in range(1,11)]
        diffs=[x-y for x,y in zip(candidate,base)]
        require(agree(sum(diffs,ZERO)/10,row['effect_s']) and agree(-100*sum(diffs,ZERO)/sum(base,ZERO),row['reduction_percent']),
                'Paired mean or denominator')
        require(sum(d<Decimal('-1e-8') for d in diffs)==int(row['improved_seeds']), 'Seed consistency count')
    above=defaultdict(set)
    for row in paired:
        if float(row['effect_s'])>1e-8:
            above[row['comparison'],row['metric']].add(row['scenario'])
    losses=above['actuated_minus_adjusted',PRIMARY[1]]
    require(len(losses)==6 and not above['actuated_minus_adjusted',PRIMARY[0]]
            and all(master[s]['case'] in 'CD' and master[s]['volume_vph']=='2800' for s in losses)
            and all(float(master[s]['actuated_mean_depart_delay_s'])>float(master[s]['adjusted_mean_depart_delay_s']) for s in losses),
            'Main conclusion disagrees with run data')
    require(Counter(r['adjusted_ns_green_s'] for r in master.values())['24']==13, 'Boundary count')
    contrast_rows=read_csv(tdir/'S5_factorial_contrasts.csv')
    require(len(contrast_rows)==450, 'Contrast coverage')
    by_factor={(x['case'],x['pattern'],x['volume_vph']):s for s,x in master.items()}
    terms={'B_minus_A':('BA',1,-1),'D_minus_C':('DC',1,-1),'C_minus_A':('CA',1,-1),
           'D_minus_B':('DB',1,-1),'interaction':('DCBA',1,-1,-1,1)}
    extra_contrasts=read_csv(OUTPUT/'data/factorial_controller_advantage.csv')
    require(len(extra_contrasts)==300,'Controller advantage contrast coverage')
    for row in contrast_rows+extra_contrasts:
        cases,*weights=terms[row['contrast']]
        targets=row['target'].split('_minus_')
        values=[]
        for seed in range(1,11):
            effect=ZERO
            for case,coefficient in zip(cases,weights):
                scenario=by_factor[case,row['pattern'],row['volume_vph']]
                left=Decimal(source[scenario,targets[0],seed][row['metric']])
                right=Decimal(source[scenario,targets[1],seed][row['metric']]) if len(targets)==2 else ZERO
                effect+=(left-right)*coefficient
            require(agree(effect,row[f'seed_{seed}_effect_s']),'Factorial contrast seed mismatch')
            values.append(effect)
        require(agree(sum(values,ZERO)/10,row['effect_s']),'Factorial contrast average mismatch')
    fair=read_csv(tdir/'S3_approach_fairness.csv')
    raw_groups=defaultdict(list)
    for r in read_csv(CORE/'reports/group_summary.csv'):
        if r['group_type']=='approach':
            raw_groups[r['scenario'],r['controller'],r['group']].append(r)
    require(len(fair)==len(raw_groups)==720,'Fairness table coverage')
    for row in fair:
        key=(row['scenario'],row['controller'],row['group'])
        for metric in (*PRIMARY,'p95_waiting_s'):
            values=[Decimal(r[metric]) for r in raw_groups[key]]
            require(len(values)==10 and agree(sum(values,ZERO)/10,row[metric]),'Fairness regrouping mismatch')
    flags=read_csv(tdir/'S4_flagged_results.csv')
    require(len(flags)>0 and {r['decision'] for r in flags}=={'Retain'},'Unexplained exclusions')
    plotted=0
    for index,folder in enumerate(('time_loss','total_delay')):
        metric=PRIMARY[index]
        path=OUTPUT/'figures'/folder
        require(len(list(path.glob('*.pdf')))==len(list(path.glob('*.svg')))==len(list(path.glob('*.png')))==7,
                'Figure format coverage')
        for graph in path.glob('*.png'):
            data=read_csv(OUTPUT/'plotted_data'/f'{folder}_{graph.stem}.csv')
            for row in data:
                controller=row['controller']
                if row['kind']=='seed':
                    value=source[row['scenario'],controller,int(row['seed'])][metric]
                elif row['kind']=='subgroup_mean':
                    factor=graph.stem.split('_overview_')[1]
                    group=next(x for x in read_csv(next(tdir.glob('O?_'+factor+'.csv'))) if x[factor]==row['group'])
                    prefix=controller+'_'+metric
                    value=group[prefix]
                    require(agree(row['ci_lower'],group[prefix+'_ci_lower']) and agree(row['ci_upper'],group[prefix+'_ci_upper']),
                            'Plotted uncertainty mismatch')
                else:
                    value=master[row['scenario']][controller+'_'+metric]
                require(agree(value,row['value']), 'Plotted value mismatch')
                plotted+=1
    checks=json.loads((OUTPUT/'data/followup_checks.json').read_text())
    require(sum(x['evaluation_runs'] for x in checks.values())==960 and sum(x['preparation_runs'] for x in checks.values())==363
            and not any(x['invalid_evaluations'] for x in checks.values()),'Follow-up coverage')
    follow=read_csv(OUTPUT/'data/followup_paired_comparisons.csv')
    follow_primary={(x['batch'],x['scenario']):x for x in follow
                    if x['comparison']=='actuated_minus_adjusted' and x['metric']==PRIMARY[1]}
    for case in ('C','D'):
        row=follow_primary['fresh_seeds',f'core_{case}_one_busy_high']
        require(row['eligible_pairs']=='20' and float(row['ci_lower'])>0,'Fresh-seed reversal claim')
    supplements=[v for (b,s),v in follow_primary.items() if b=='supplemental' and s!='extra_overload']
    require(len(supplements)==8 and all(int(r['eligible_pairs'])==10 and float(r['effect'])<0 for r in supplements),
            'Supplemental result claim')
    require(follow_primary['supplemental','extra_overload']['eligible_pairs']=='0'
            and follow_primary['extended_overload_drain','extra_overload']['eligible_pairs']=='10','Overload censoring')
    summaries=read_csv(OUTPUT/'data/followup_controller_summary.csv')
    require(sum(int(r['recovery_observed_runs']) for r in summaries if r['scenario']=='extra_surge')==0,'Surge recovery claim')
    require({r['adjusted_ns_green_s'] for r in summaries if r['batch']=='wider_split' and r['controller']=='adjusted'}=={'21'},
            'Wider split claim')
    for name in ('findings_report.html','tables.html'):
        report=ReportLinks()
        report.feed((OUTPUT/name).read_text())
        require(all((OUTPUT/link).is_file() for link in report.references),'Broken report links '+name)
        if name=='tables.html':
            require(report.details==20,'HTML table coverage')
    audit=json.loads((OUTPUT/'checks.json').read_text())
    audit['delivery_checks']=dict(status='passed',logical_tables=20,main_figures=14,
        diagnostic_figures=len(list((OUTPUT/'figures/diagnostics').glob('*.png'))),
        plotted_values_compared=plotted,followup_evaluations=960,followup_preparation_runs=363,
        verified=['independent Decimal regrouping and percentage denominators',
                  'seed-level contrasts and approach summaries', 'supported headline and follow-up claims',
                  'CSV to plotted-data agreement', 'all report links and figure formats'])
    write_json(OUTPUT/'checks.json',audit)
    manifest['code_sha256']={str(path.relative_to(ROOT)):sha(path) for path in (
        *[Path(__file__).with_name(n) for n in (
            'analyze_core.py','diagnose_core.py','plot_core_analysis.py','run_analysis_followups.py',
            'run_window_sensitivity.py','summarize_analysis_followups.py','write_analysis_report.py',
            'analysis_followup_reporting.py')],Path(__file__))}
    manifest['simulation_version']=json.loads((CORE/'provenance.json').read_text())['sumo_version']
    manifest['plot_environment']=subprocess.check_output(
        ['python2','-c','import sys, matplotlib; print(sys.version.split()[0], matplotlib.__version__)'],
        text=True,env={**__import__('os').environ,'MPLCONFIGDIR':'/tmp/surf-mpl'}).strip()
    manifest['analysis_python_version']=platform.python_version()
    manifest['commands_from_project_root']=[
        '.venv/bin/python scripts/analyze_core.py',
        '.venv/bin/python scripts/diagnose_core.py',
        'MPLCONFIGDIR=/tmp/surf-mpl python2 scripts/plot_core_analysis.py',
        '.venv/bin/python scripts/run_analysis_followups.py',
        '.venv/bin/python scripts/run_window_sensitivity.py',
        '.venv/bin/python scripts/summarize_analysis_followups.py',
        '.venv/bin/python scripts/write_analysis_report.py',
        '.venv/bin/python scripts/verify_core_analysis.py',
    ]
    write_json(manifest_path,manifest)
    print(json.dumps(audit['delivery_checks'],indent=2))


if __name__=='__main__':
    verify()
