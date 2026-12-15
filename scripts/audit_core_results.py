"""Independently audit the full core batch and create readable result tables."""
import argparse
import csv
import gzip
import hashlib
import html
import json
import math
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, stdev

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.runner import PROJECT, digest
from experiments.scenarios import catalog, generate, write_json
from experiments.metrics import save_csv


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close(actual, expected, description):
    check(actual is not None and math.isclose(actual, expected, abs_tol=1e-8), description)


def audit(root):
    provenance = json.loads((root/'provenance.json').read_text())
    settings = provenance['settings']
    scenarios = {k:v for k,v in catalog(settings).items() if v['suite']=='core'}
    check(len(scenarios)==60, 'Expected exactly 60 core scenarios')
    for name, expected in provenance['source_sha256'].items():
        check(digest(PROJECT/name)==expected, f'Source code changed since execution: {name}')
    check(not set(range(1,11)) & set(settings['tuning_seeds']), 'Seed overlap')
    receipts = sorted(root.glob('runs/**/complete.json'))
    expected_runs = 60*(30+len(settings['tuning_seeds'])*len(settings['ns_green_candidates']))
    check(len(receipts)==expected_runs, f'Expected {expected_runs} runs, found {len(receipts)}')
    evals, preparation, warnings = [], defaultdict(list), []
    seen = set()
    manifest_cache = {}
    route_cache = {}
    network_hashes = {digest(p) for p in (root/'networks').glob('*.net.xml')}
    for index, receipt_path in enumerate(receipts, 1):
        directory = receipt_path.parent
        receipt = json.loads(receipt_path.read_text())
        check(receipt['returncode']==0, f'Failed SUMO return code: {directory}')
        for name, expected in receipt['file_sha256'].items():
            check(digest(directory/name)==expected, f'Modified output: {directory/name}')
        request = json.loads((directory/'run.json').read_text())
        r = json.loads((directory/'metrics.json').read_text())
        key = (r['scenario'], r['role'], r['seed'], r['controller'], r['ns_green'])
        check(key not in seen, f'Duplicate run: {key}'); seen.add(key)
        check(r['scenario'] in scenarios, f'Unexpected scenario: {key}')
        check(request['scenario']==scenarios[r['scenario']], f'Scenario mismatch: {key}')
        check(request['settings']==settings, f'Settings mismatch: {key}')
        check(request['network_sha256'] in network_hashes, f'Wrong network: {key}')
        manifest_path = Path(request['demand_manifest'])
        if manifest_path not in manifest_cache:
            manifest = json.loads(manifest_path.read_text())
            with tempfile.TemporaryDirectory() as tmp:
                regenerated = generate(scenarios[r['scenario']], settings, r['seed'], tmp)
                check(manifest==regenerated, f'Nonreproducible demand: {key}')
                check(digest(Path(tmp)/'traffic.rou.xml')==digest(manifest_path.parent/'traffic.rou.xml'), f'Route XML mismatch: {key}')
            manifest_cache[manifest_path] = manifest
            route_cache[manifest_path] = digest(manifest_path.parent/'traffic.rou.xml')
        manifest = manifest_cache[manifest_path]
        check(digest(manifest_path)==request['manifest_sha256'], f'Manifest changed: {key}')
        check(route_cache[manifest_path]==request['demand_sha256']==r['demand_sha256'], f'Route checksum mismatch: {key}')
        plans = {v['id']:v for v in manifest['vehicles']}
        cohort = {v['id'] for v in plans.values() if v['cohort']}
        with gzip.open(directory/'tripinfo.xml.gz','rb') as f:
            trips = ET.parse(f).getroot().findall('tripinfo')
        check(len({t.get('id') for t in trips})==len(trips), f'Duplicate trip ID: {key}')
        check({t.get('id') for t in trips}==set(plans), f'Missing or extra raw trip records: {key}')
        entered = [t for t in trips if float(t.get('depart'))>=0]
        for t in entered:
            close(float(t.get('speedFactor')), plans[t.get('id')]['speed_factor'], f'Changed desired speed: {key}')
        measured = [t for t in trips if t.get('id') in cohort]
        completed = [t for t in measured if float(t.get('arrival'))>=0 and t.get('vaporized','') in ('','false','0')]
        o = r['overall']
        check(o['planned']==len(cohort) and o['completed']==len(completed), f'Trip count mismatch: {key}')
        expected_count = round(scenarios[r['scenario']]['rate']*settings['measurement_seconds']/3600)
        check(len(cohort)==expected_count, f'Unexpected demand count: {key}')
        check(sum(o[k] for k in ('completed','unfinished','uninserted','removed'))==o['planned'], f'Lost demand: {key}')
        if len(completed)==len(cohort):
            losses = [float(t.get('timeLoss')) for t in completed]
            waits = [float(t.get('waitingTime')) for t in completed]
            delays = [float(t.get('departDelay')) for t in completed]
            close(o['mean_time_loss_s'], mean(losses), f'Mean timeLoss mismatch: {key}')
            close(o['mean_total_delay_s'], mean(x+y for x,y in zip(losses,delays)), f'Total delay mismatch: {key}')
            close(o['mean_waiting_s'], mean(waits), f'Mean waiting mismatch: {key}')
            close(o['p95_waiting_s'], sorted(waits)[math.ceil(.95*len(waits))-1], f'P95 mismatch: {key}')
        else:
            check(o['mean_time_loss_s'] is None and o['mean_total_delay_s'] is None, f'Censored mean was reported: {key}')
        stats = ET.parse(directory/'statistics.xml').getroot()
        check(int(stats.find('vehicles').get('inserted'))==len(entered), f'Inserted count mismatch: {key}')
        check(int(stats.find('teleports').get('total'))==o['teleports'], f'Teleport mismatch: {key}')
        check(int(stats.find('safety').get('collisions'))==o['collisions'], f'Collision mismatch: {key}')
        warm = settings['warmup_seconds']; end = warm+settings['measurement_seconds']
        throughput = sum(warm<=float(t.get('arrival'))<end for t in trips)
        close(o['throughput_vph'], throughput*3600/settings['measurement_seconds'], f'Throughput mismatch: {key}')
        with gzip.open(directory/'queues.csv.gz','rt',newline='') as f:
            queues=list(csv.DictReader(f))
        check([float(q['time']) for q in queues]==list(range(warm,end)), f'Queue observation gaps: {key}')
        for column in ['total_halted','total_pending']:
            values=[int(q[column]) for q in queues]
            check(min(values)>=0, f'Negative queue: {key}')
            close(o['mean_'+column],mean(values),f'Queue mean mismatch: {key}')
            close(o['max_'+column],max(values),f'Queue maximum mismatch: {key}')
        # Independently count inbound halted cars from FCD in one run of every
        # scenario, rather than only checking the extracted queue CSV against itself.
        if r['role']=='evaluation' and r['seed']==1 and r['controller']=='actuated':
            observed=[]
            with gzip.open(directory/'fcd.xml.gz','rb') as f:
                for _, node in ET.iterparse(f,events=('end',)):
                    if node.tag!='timestep': continue
                    t=float(node.get('time'))
                    if warm<=t<end:
                        observed.append(sum(v.get('lane') in {'WC_0','EC_0','NC_0','SC_0'} and float(v.get('speed'))<=.1 for v in node))
                    node.clear()
            check(observed==[int(q['total_halted']) for q in queues], f'FCD queue count mismatch: {key}')
        states=ET.parse(directory/'phases.xml').getroot().findall('tlsState')
        check({s.get('programID') for s in states}==set(r['program_ids']), f'Wrong phase program: {key}')
        for a,b in zip(states,states[1:]):
            duration=float(b.get('time'))-float(a.get('time'))
            phase=int(a.get('phase'))
            if phase in (1,3):
                close(duration,3,f'Wrong yellow duration: {key}')
            elif r['controller']=='actuated':
                check(5<=duration<=50,f'Actuated green outside limits: {key}')
            else:
                expected=42 if r['controller']=='fixed' else r['ns_green'] if phase==0 else 84-r['ns_green']
                close(duration,expected,f'Wrong fixed duration: {key}')
        log=(directory/'sumo.log').read_text()
        check('Error:' not in log,f'SUMO error: {key}')
        for line in log.splitlines():
            if 'Warning:' in line:
                warnings.append(dict(run=str(directory.relative_to(root)),message=line))
        if r['role']=='evaluation':
            check(r['seed'] in range(1,11), f'Unexpected evaluation seed: {key}')
            evals.append(r)
        else:
            check(r['seed'] in settings['tuning_seeds'], f'Unexpected preparation seed: {key}')
            preparation[r['scenario']].append(r)
        if index%300==0:
            print(f'Audited {index}/{len(receipts)} runs',flush=True)
    pairs=defaultdict(list)
    for r in evals: pairs[r['scenario'],r['seed']].append(r)
    check(len(pairs)==600, 'Missing scenario/seed combinations')
    for key, group in pairs.items():
        check({r['controller'] for r in group}=={'fixed','adjusted','actuated'} and len(group)==3, f'Missing controllers: {key}')
        check(len({r['demand_sha256'] for r in group})==1, f'Unmatched traffic: {key}')
    matched_inputs=defaultdict(dict)
    for path, manifest in manifest_cache.items():
        s=manifest['scenario']
        role='evaluation' if path.parts[-4]=='evaluation' else 'tuning'
        matched_inputs[role,s['pattern'],s['rate'],manifest['seed']][s['case']]=manifest['vehicles']
    for key,cases in matched_inputs.items():
        check(set(cases)==set('ABCD'),f'Missing A-D inputs: {key}')
        schedule=lambda rows:[(v['id'],v['depart'],v['approach'],v['cohort']) for v in rows]
        check(all(schedule(cases[c])==schedule(cases['A']) for c in 'BCD'),f'Unmatched A-D schedules: {key}')
        check([v['speed_factor'] for v in cases['B']]==[v['speed_factor'] for v in cases['D']],f'Unmatched speed draws: {key}')
        check([v['movement'] for v in cases['C']]==[v['movement'] for v in cases['D']],f'Unmatched turn draws: {key}')
    for name,runs in preparation.items():
        candidates=[]
        for ns in settings['ns_green_candidates']:
            values=[r['overall'] for r in runs if r['ns_green']==ns]
            check(len(values)==len(settings['tuning_seeds']), f'Missing tuning runs: {name}')
            if all(v['valid_simulation'] for v in values):
                candidates.append((mean(v['planned']-v['completed'] for v in values),mean(v['mean_accrued_delay_lower_bound_s'] for v in values),abs(ns-42),ns))
        chosen=min(candidates)[-1]
        selection=json.loads((root/'tuning'/name/'selection.json').read_text())
        check(selection['ns_green']==chosen, f'Wrong adjusted selection: {name}')
        check(all(r['ns_green']==chosen for r in evals if r['scenario']==name and r['controller']=='adjusted'), f'Adjusted plan changed: {name}')
    lookup={(r['scenario'],r['seed'],r['controller']):r for r in evals}
    with (root/'reports/run_summary.csv').open(newline='') as f:
        reported=list(csv.DictReader(f))
    check(len(reported)==1800,'Wrong CSV evaluation row count')
    with (root/'reports/paired_comparisons.csv').open(newline='') as f:
        paired_rows=list(csv.DictReader(f))
    for row in paired_rows:
        first,second=row['comparison'].split('_minus_')
        metric=row['metric']; values=[]
        for seed in range(1,11):
            a=lookup[row['scenario'],seed,first]['overall']
            b=lookup[row['scenario'],seed,second]['overall']
            delay=metric in ('mean_time_loss_s','mean_total_delay_s','mean_waiting_s','p95_waiting_s','worst_approach_mean_time_loss_s')
            if a['valid_simulation'] and b['valid_simulation'] and (not delay or a['valid_for_complete_delay_comparison'] and b['valid_for_complete_delay_comparison']) and a.get(metric) is not None and b.get(metric) is not None:
                values.append(a[metric]-b[metric])
        check(int(row['paired_runs'])==len(values),'Wrong paired sample size')
        close(float(row['mean_difference']),mean(values),'Incorrect paired CSV difference')
    invalid=[str((r['scenario'],r['seed'],r['controller'])) for r in evals if not r['overall']['valid_simulation']]
    invalid_preparation=sum(not r['overall']['valid_simulation'] for rs in preparation.values() for r in rs)
    record=dict(scope='60 core scenarios, three controllers, ten evaluation seeds',
                audited_runs=len(receipts),evaluation_runs=len(evals),preparation_runs=sum(map(len,preparation.values())),
                reproducible_demand_inputs=len(manifest_cache),matched_controller_triplets=len(pairs),
                invalid_evaluation_runs=invalid,invalid_preparation_runs=invalid_preparation,
                incomplete_evaluation_runs=sum(not r['overall']['valid_for_complete_delay_comparison'] for r in evals),
                warning_lines=len(warnings),warning_types=dict(Counter(w['message'].split(' at time')[0] for w in warnings)),
                checks=['source/output hashes','regenerated demand and route XML','planned/actual trip accounting',
                        'raw trip means, total delay, waiting and p95','throughput','saved queue samples and summaries',
                        'FCD queue recount for seed 1 actuated in all 60 scenarios',
                        'actual phase durations','same inputs across controllers and matched A-D factors','separate-seed adjusted selection','CSV row counts and paired mean differences'],
                note='Technical checks do not establish calibration to real-world intersections.')
    write_json(root/'reports/core_audit.json',record)
    save_csv(root/'reports/simulator_warnings.csv',warnings,['run','message'])
    return evals,scenarios,record


def readable(root, results, scenarios, audit_record):
    rows=[]
    for name,scenario in sorted(scenarios.items(),key=lambda item:(item[1]['case'],item[1]['pattern'],item[1]['rate'])):
        row=dict(scenario=name,case=scenario['case'],pattern=scenario['pattern'],volume_vph=scenario['rate'])
        for controller in ('fixed','adjusted','actuated'):
            rs=[r for r in results if r['scenario']==name and r['controller']==controller]
            valid=[r for r in rs if r['overall']['valid_for_complete_delay_comparison']]
            row[controller+'_usable_delay_runs']=len(valid)
            row[controller+'_cohort_completion_percent']=100*mean(r['overall']['completion_fraction'] for r in rs)
            for metric in ('mean_time_loss_s','mean_total_delay_s','mean_waiting_s','p95_waiting_s','worst_approach_mean_time_loss_s','mean_total_halted','mean_total_pending','throughput_vph'):
                values=[r['overall'][metric] for r in rs if r['overall']['valid_simulation'] and r['overall'].get(metric) is not None]
                row[controller+'_'+metric]=mean(values) if values else None
            row[controller+'_time_loss_sd_s']=stdev(r['overall']['mean_time_loss_s'] for r in valid) if len(valid)>1 else None
        row['adjusted_ns_green_s']=next(r['ns_green'] for r in results if r['scenario']==name and r['controller']=='adjusted')
        row['adjusted_ew_green_s']=84-row['adjusted_ns_green_s']
        full=all(row[c+'_usable_delay_runs']==10 for c in ('fixed','adjusted','actuated'))
        row['coverage']='complete' if full else 'partial: inspect run_summary.csv'
        for comparator in ('fixed','adjusted'):
            a=row['actuated_mean_time_loss_s']; b=row[comparator+'_mean_time_loss_s']
            row['actuated_time_loss_reduction_vs_'+comparator+'_percent']=100*(b-a)/b if full and b else None
        rows.append(row)
    save_csv(root/'reports/core_results_readable.csv',rows,list(rows[0]))
    def number(value):
        return 'Unavailable' if value is None else f'{value:.2f}'
    cells=[]
    for r in rows:
        means=[f"{number(r[c+'_mean_time_loss_s'])} ± {number(r[c+'_time_loss_sd_s'])}" for c in ('fixed','adjusted','actuated')]
        values=[r['scenario'],r['volume_vph'],*means,f"{r['adjusted_ns_green_s']}/{r['adjusted_ew_green_s']}",
                number(r['actuated_time_loss_reduction_vs_fixed_percent']),number(r['actuated_time_loss_reduction_vs_adjusted_percent']),r['coverage']]
        cells.append('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in values)+'</tr>')
    headers=['Scenario','Total veh/h','Fixed delay (s)','Adjusted delay (s)','Actuated delay (s)','Adjusted NS/EW green (s)','Reduction vs fixed (%)','Reduction vs adjusted (%)','Delay coverage']
    text='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Core traffic-signal results</title>
<style>body{font:16px/1.5 system-ui,sans-serif;margin:2rem;color:#18232b}table{border-collapse:collapse;font-size:13px}th,td{padding:8px 10px;border:1px solid #cad1d6;text-align:right}th:first-child,td:first-child{text-align:left}th{background:#e8eef2}tr:nth-child(even){background:#f6f8f9}a{color:#135c86}.scroll{overflow-x:auto}p{max-width:1000px}@media print{body{margin:.5cm}table{font-size:9px}}</style>
<h1>Traffic-signal results: 60 core scenarios</h1>
<p>Three controllers × ten evaluation seeds per scenario: <strong>1,800 evaluation runs</strong>, plus <strong>1,620 independent preparation runs</strong>. Values below are mean vehicle timeLoss across seeds, with sample standard deviation (±). Units: seconds per vehicle. Each seed uses identical planned traffic across controllers.</p>
<p>A: same desired speeds, straight only. B: varied desired speeds, straight only. C: same desired speeds with turns. D: varied desired speeds with turns. Volumes are total demand across all four approaches. All core arrival schedules are random with controlled counts.</p>
<p>Positive reduction means lower actuated delay; negative means higher actuated delay. Percentage reductions are calculated from ten-seed means, not averages of per-seed percentages. Comparisons with incomplete or invalid runs are withheld. Standard deviation is not a confidence interval. See paired comparisons for exploratory 95% bootstrap intervals.</p>
'''
    text+=f"<p>Audit: {len(audit_record['invalid_evaluation_runs'])} invalid evaluation runs; {audit_record['invalid_preparation_runs']} invalid preparation runs; {audit_record['incomplete_evaluation_runs']} incomplete evaluation cohorts; {audit_record['warning_lines']} simulator warning lines. <a href='core_audit.json'>Detailed checks</a> · <a href='simulator_warnings.csv'>Warning log</a>.</p>"
    text+='''<p><a href="core_results_readable.csv">All metrics, one row per scenario (CSV)</a> · <a href="run_summary.csv">Every evaluation run</a> · <a href="paired_comparisons.csv">Paired differences and intervals</a> · <a href="group_summary.csv">Approach and movement results</a> · <a href="excluded_comparisons.csv">Excluded comparisons</a></p>
<p>These results apply to this synthetic single-intersection model. Speeds, turning probabilities, demand levels, and driver behavior are assumptions. Mean timeLoss includes slowing for turns and traffic interaction; it excludes departure delay. The CSV also includes total delay (timeLoss plus departure delay), waiting, queue counts, throughput, and completion. Reductions in the table do not by themselves establish real-world effectiveness or statistical significance.</p><div class="scroll"><table><thead><tr>'''
    text+=''.join('<th>'+html.escape(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join(cells)+'</tbody></table></div></html>'
    (root/'reports/core_results.html').write_text(text)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True)
    args=p.parse_args()
    results,scenarios,record=audit(args.root)
    readable(args.root,results,scenarios,record)
    print(json.dumps(record,indent=2))
    check(not record['invalid_evaluation_runs'], 'Invalid evaluation simulations; inspect audit')


if __name__=='__main__': main()
