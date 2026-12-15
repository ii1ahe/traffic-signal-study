"""Build navigable local reports and numerical findings from saved analysis tables."""
import itertools
import json
import re
import statistics as stats
from collections import Counter
from html import escape

from analyze_core import (OUTPUT, CORE, ROOT, PRIMARY, RATES, CONTROLLERS, COMPARISONS,
                          PATTERNS, TOL, interval, label, read_csv, require, sha)
from experiments.scenarios import write_json

CONTROLLER_NAMES = {'fixed':'Fixed', 'adjusted':'Adjusted fixed', 'actuated':'Actuated'}
METRIC_NAMES = dict(zip(PRIMARY, ('timeLoss','total delay')))
NAMES = {'balanced':'Balanced','one_busy':'One busy','two_opposite':'Two opposite busy',
         'two_adjacent':'Two adjacent busy','three_busy':'Three busy'}
CSS = """
:root{color-scheme:light;--ink:#172f3d;--blue:#0d5e70;--line:#d5e0e6;--paper:#fff}
*{box-sizing:border-box}body{margin:0 auto;padding:30px 26px 60px;max-width:1150px;color:var(--ink);background:var(--paper);font:16px/1.58 system-ui,sans-serif}
h1,h2,h3{line-height:1.22}h1{font-size:clamp(2rem,4vw,3.1rem);margin:.25em 0}h2{margin:1.65em 0 .5em;border-bottom:1px solid var(--line);padding-bottom:.26em}h3{margin:1.4em 0 .45em}
a{color:#085d70;text-underline-offset:3px}p{max-width:96ch}.intro{color:#385562;font-size:1.1rem}.box{padding:15px 21px;background:#eef6f6;border-left:4px solid #168278;margin:1em 0}.scroll{overflow:auto;margin:0 0 1em}
table{width:100%;border-collapse:collapse;font-size:.91rem;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:.45em .7em;border-bottom:1px solid var(--line);vertical-align:top}
th{background:#e8f0f3;color:#163341}tr:nth-child(even){background:#f7fafb}caption{text-align:left;padding:0 0 .4em;font-weight:600}
figure{margin:1.2em 0;border:1px solid var(--line);padding:10px 15px}img{display:block;width:100%;height:auto}figcaption{font-size:.87rem}summary{cursor:pointer;font-weight:600}details{padding:12px 0;border-bottom:1px solid var(--line)}
code{font-size:.88em;overflow-wrap:anywhere}pre{overflow:auto;padding:12px;background:#eef3f6}
@media print{body{font-size:10pt;padding:0}figure,table{break-inside:avoid}details,nav{display:none}}
"""


def text(value):
    return escape(str(value))


def num(value, digits=2):
    return f'{float(value):,.{digits}f}' if value not in (None,'') else 'Unavailable'


def sign(value):
    return f'{float(value):+,.2f}'


def ci(lower,upper):
    return f'[{sign(lower)}, {sign(upper)}]' if lower not in (None,'') else 'Unavailable'


def link(path, name):
    return '<a href="'+escape(path,quote=True)+'">'+text(name)+'</a>'


def table(headers, rows, caption=None):
    out='<div class="scroll"><table>'
    if caption:
        out+='<caption>'+text(caption)+'</caption>'
    out+='<thead><tr>'+''.join('<th scope="col">'+text(h)+'</th>' for h in headers)+'</tr></thead><tbody>'
    out+=''.join('<tr>'+''.join('<td>'+text(v)+'</td>' for v in row)+'</tr>' for row in rows)
    return out+'</tbody></table></div>'


def page(title, content):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{text(title)}</title><style>{CSS}</style></head><body><main>'
            +content+'</main></body></html>\n')


def paragraph(value):
    return '<p>'+text(value)+'</p>'


def section(identifier,title):
    return f'<h2 id="{identifier}">{text(title)}</h2>'


def chart(folder, name, caption):
    path=f'figures/{folder}/{name}'
    plotted=name if folder=='diagnostics' else folder+'_'+name
    return (f'<figure><img src="{path}.png" alt="{text(caption)}"><figcaption>{text(caption)} · '
            +link(path+'.pdf','PDF')+' · '+link(path+'.svg','SVG')+' · '
            +link('plotted_data/'+plotted+'.csv','Plotted data')+'</figcaption></figure>')


def grid_results(grid, pairs):
    rows=[]
    for a,b in COMPARISONS:
        for m in PRIMARY:
            comp=label(a,b)
            key=f'{comp}_{m}'
            match=[x for x in pairs if x['comparison']==comp and x['metric']==m]
            rows.append(dict(comparison=comp, metric=m, effect_s=grid[key],
                             reduction_percent=grid[key+'_reduction_percent'],
                             ci_lower_s=grid[key+'_ci_lower'],ci_upper_s=grid[key+'_ci_upper'],
                             improved=sum(float(x['effect_s'])<-TOL for x in match),
                             worse=sum(float(x['effect_s'])>TOL for x in match),
                             tied=sum(abs(float(x['effect_s']))<=TOL for x in match),
                             improved_pairs=sum(int(x['improved_seeds']) for x in match),
                             all_ten_improved=sum(int(x['improved_seeds'])==10 for x in match),
                             negative_intervals=sum(float(x['ci_upper_s'])<0 for x in match),
                             positive_intervals=sum(float(x['ci_lower_s'])>0 for x in match)))
    return rows


def contrast_overview(rows):
    output=[]
    for metric,target,contrast in itertools.product(PRIMARY,(*CONTROLLERS,'actuated_minus_adjusted'),
                                                     ('B_minus_A','D_minus_C','C_minus_A','D_minus_B','interaction')):
        selected=[x for x in rows if (x['metric'],x['target'],x['contrast'])==(metric,target,contrast)]
        require(len(selected)==15, 'Contrast grid')
        values=[stats.mean(float(x[f'seed_{seed}_effect_s']) for x in selected) for seed in range(1,11)]
        lo,hi=interval(values)
        output.append(dict(metric=metric,target=target,contrast=contrast,effect_s=stats.mean(values),
                           ci_lower_s=lo,ci_upper_s=hi))
    return output


def fairness_evidence(master, approach, movement):
    out=[]
    for baseline in ('fixed','adjusted'):
        better={r['scenario'] for r in master
                if float(r[f'actuated_minus_{baseline}_{PRIMARY[1]}'])<-TOL}
        row=dict(baseline=baseline,improved_scenarios=len(better))
        for group, candidates in (('approach',approach),('movement',movement)):
            for metric in (*PRIMARY,'p95_waiting_s'):
                selected=[r for r in candidates if r['controller']=='actuated' and r['scenario'] in better
                          and r[f'{metric}_minus_{baseline}'] and float(r[f'{metric}_minus_{baseline}'])>TOL]
                row[f'{group}_{metric}_scenarios']=len({r['scenario'] for r in selected})
                row[f'{group}_{metric}_largest']=max(selected,key=lambda r:float(r[f'{metric}_minus_{baseline}']),default=None)
        for metric in ('worst_approach_mean_time_loss_s','p95_waiting_s'):
            row[metric+'_scenarios']=sum(r['scenario'] in better and
                float(r[f'actuated_{metric}'])-float(r[f'{baseline}_{metric}'])>TOL for r in master)
        out.append(row)
    return out


def render_tables():
    descriptions={'S1':'Master scenarios','S2':'Paired differences','S3':'Approach fairness',
                  'S4':'Flagged results','S5':'Factorial contrasts','O1':'Arrival rate',
                  'O2':'Directional distribution','O3':'Speed and turns'}
    content='<h1>Core analysis tables</h1><p>'+link('findings_report.html','Findings report')+'</p>'
    content+=paragraph('Open a table to inspect all columns. Display values are rounded to two decimals. Each CSV preserves full precision.')
    paths=sorted((OUTPUT/'tables').glob('*.csv'))
    require(len(paths)==20, 'Expected 20 logical tables')
    for path in paths:
        rows=read_csv(path)
        columns=list(rows[0])
        title=descriptions.get(path.name[:2],path.stem.replace('detail_','Detail · ').replace('_',' '))
        shown=[]
        for row in rows:
            display=[]
            for key in columns:
                v=row[key]
                try:
                    display.append(num(v) if v and re.fullmatch(r'[+-]?(?:\d+\.\d+|\d+[eE][+-]?\d+|\d+\.\d+[eE][+-]?\d+)',v) else v or '—')
                except ValueError:
                    display.append(v)
            shown.append(display)
        content+='<details><summary>'+text(title)+f' · {len(rows)} rows</summary><p>'+link('tables/'+path.name,'Download CSV')+'</p>'
        content+=table(columns,shown)+'</details>'
    (OUTPUT/'tables.html').write_text(page('Core analysis tables',content))


def main():
    data=OUTPUT/'data'
    files=OUTPUT/'tables'
    grid=json.loads((data/'grid_summary.json').read_text())
    master=read_csv(files/'S1_master_scenarios.csv')
    indexed={r['scenario']:r for r in master}
    pairs=read_csv(files/'S2_paired_delays.csv')
    rates=read_csv(files/'O1_volume_vph.csv')
    patterns=read_csv(files/'O2_pattern.csv')
    approach=read_csv(files/'S3_approach_fairness.csv')
    movement=[r for r in read_csv(data/'movement_summaries.csv') if r['group_type']=='movement']
    totals=grid_results(grid,pairs)
    total_by_key={(r['comparison'],r['metric']):r for r in totals}
    factorial=contrast_overview(read_csv(files/'S5_factorial_contrasts.csv')+read_csv(data/'factorial_controller_advantage.csv'))
    fair=fairness_evidence(master,approach,movement)
    flags=read_csv(files/'S4_flagged_results.csv')
    histories=read_csv(data/'representative_histories.csv')
    diagnostics=json.loads((data/'diagnostic_plots.json').read_text())
    followups=read_csv(data/'followup_controller_summary.csv')
    follow_pairs=read_csv(data/'followup_paired_comparisons.csv')
    follow_checks=json.loads((data/'followup_checks.json').read_text())
    split_counts=Counter(r['adjusted_ns_green_s'] for r in master)
    same_cell=[]
    directional_rows=[]
    factor_grid={(r['case'],r['pattern'],int(r['volume_vph'])):r for r in master}
    for case,rate in itertools.product('ABCD',RATES):
        for metric in PRIMARY:
            supports=[factor_grid[case,pattern,rate] for pattern in PATTERNS]
            for controller in CONTROLLERS:
                values=[float(r[controller+'_'+metric]) for r in supports]
                directional_rows.append(dict(case=case,volume_vph=rate,metric=metric,controller=controller,
                                              **dict(zip(PATTERNS,values))))
        for c in CONTROLLERS:
            opposite=factor_grid[case,'two_opposite',rate]
            adjacent=factor_grid[case,'two_adjacent',rate]
            same_cell.append(dict(case=case,rate=rate,controller=c,
                                  opposite_minus_adjacent_s=float(opposite[c+'_'+PRIMARY[1]])-float(adjacent[c+'_'+PRIMARY[1]])))
    from experiments.metrics import save_csv
    save_csv(data/'conditional_pattern_comparisons.csv',directional_rows)
    profiles={}
    for c,m in itertools.product(CONTROLLERS,PRIMARY):
        profiles[c,m]=sum(all(float(factor_grid[case,p,RATES[i]][c+'_'+m])<float(factor_grid[case,p,RATES[i+1]][c+'_'+m])
                              for i in range(2)) for case,p in itertools.product('ABCD',PATTERNS))
    write_json(data/'findings_evidence.json',dict(grid_comparisons=totals,factorial_overview=factorial,
               fairness=fair,opposite_minus_adjacent=same_cell,
               monotonic_rate_profiles={c+'/'+m:v for (c,m),v in profiles.items()},
               scenario_split_counts=dict(split_counts),flag_counts=dict(Counter(r['kind'] for r in flags))))
    report='<h1>Traffic signal evaluation</h1>'
    report+=paragraph('60 core scenarios · 3 controllers · 10 matched evaluation seeds · SUMO 1.28.0')
    report+='<nav>'+ ' · '.join([link('tables.html','All 20 core tables'),link('#figures','14 main figures'),
        link('#histories','Queue and phase histories'),link('#followups','Follow-up runs'),link('#verification','Verification')])+'</nav>'
    win=total_by_key['actuated_minus_adjusted',PRIMARY[1]]
    report+='<div class="box">'+paragraph(
        f'Actuation reduced mean total delay by {num(-win["effect_s"])} s/vehicle ({num(win["reduction_percent"])}%) versus adjusted fixed timing across the equally weighted core grid. '
        f'It had lower mean total delay in {win["improved"]} scenarios and higher mean total delay in {win["worse"]}. '
        'All six increases occurred at 2,800 vehicles/hour with turning traffic. Waiting to enter the network explains all six reversals in controller ranking.')+'</div>'
    report+=section('controllers','Q1–Q2. How the controllers compare')
    report+=table(('Metric','Fixed','Adjusted fixed','Actuated'),
        [(label,num(grid['fixed_'+m]),num(grid['adjusted_'+m]),num(grid['actuated_'+m]))
         for m,label in [(PRIMARY[0],'Mean timeLoss (s/vehicle)'),(PRIMARY[1],'Mean total delay (s/vehicle)'),
         ('mean_depart_delay_s','Mean entry delay (s/vehicle)'),('p95_waiting_s','Mean of run-level P95 stopped waits (s)'),
         ('mean_total_halted','Mean incoming halted (vehicles)'),('mean_total_pending','Mean pending entry (vehicles)'),
         ('throughput_vph','Mean measurement-window completions (veh/h)')]],'Equal weight for each core scenario')
    report+=table(('Comparison','Metric','Difference (s/veh)','Pointwise 95% interval','Reduction','Lower / higher / tied scenarios','Lower seed pairs'),
        [(r['comparison'].replace('_minus_',' − '),METRIC_NAMES[r['metric']],sign(r['effect_s']),ci(r['ci_lower_s'],r['ci_upper_s']),
          num(r['reduction_percent'])+'%',f"{r['improved']} / {r['worse']} / {r['tied']}",f"{r['improved_pairs']}/600") for r in totals])
    report+=paragraph('The adjusted plan used the same 42/42 split as fixed in '+str(split_counts['42'])+
        ' scenarios. Adjusted timing reduced total delay on the grid average, with some individual increases on the evaluation seeds. '
        'The fixed-time search used a 90-second cycle, nine splits, and three independent preparation seeds. Its scope matters when interpreting the comparison.')
    worse=[r for r in pairs if r['comparison']=='actuated_minus_adjusted' and r['metric']==PRIMARY[1] and float(r['effect_s'])>TOL]
    report+=table(('Scenario','Total delay Δ','TimeLoss Δ','Entry delay Δ','Total delay interval','Seeds with higher total delay'),
        [(r['scenario'],sign(r['effect_s']),sign(indexed[r['scenario']]['actuated_minus_adjusted_'+PRIMARY[0]]),
          sign(float(r['effect_s'])-float(indexed[r['scenario']]['actuated_minus_adjusted_'+PRIMARY[0]])),
          ci(r['ci_lower_s'],r['ci_upper_s']),r['worsened_seeds']+'/10') for r in sorted(worse,key=lambda x:-float(x['effect_s']))],
          'The six total-delay increases versus adjusted fixed timing (s/vehicle)')
    report+=section('factors','Q3–Q7. What changes with traffic conditions')
    report+=table(('Rate (veh/h)','Fixed total delay','Adjusted total delay','Actuated total delay',
                   'Actuated − adjusted total delay','Pointwise 95% interval'),
          [(r['volume_vph'],*(num(r[c+'_'+PRIMARY[1]]) for c in CONTROLLERS),
            sign(r['actuated_minus_adjusted_'+PRIMARY[1]]),
            ci(r['actuated_minus_adjusted_'+PRIMARY[1]+'_ci_lower'],r['actuated_minus_adjusted_'+PRIMARY[1]+'_ci_upper']))
           for r in rates])
    report+=paragraph('Q3. The average advantage over adjusted timing was clearest at 600 and 1,600 vehicles/hour. At 2,800, the mean difference was '
          +sign(rates[-1]['actuated_minus_adjusted_'+PRIMARY[1]])+' s/vehicle and the interval crossed zero. Total delay rose at every consecutive rate in '
          +', '.join(f'{profiles[c,PRIMARY[1]]}/20 {CONTROLLER_NAMES[c].lower()}' for c in CONTROLLERS)+
          ' matched case/pattern profiles. The plotted rates are three specific test points.')
    report+=table(('Distribution','Fixed total delay','Adjusted total delay','Actuated total delay','Actuated − adjusted'),
          [(NAMES[r['pattern']],*(num(r[c+'_'+PRIMARY[1]]) for c in CONTROLLERS),sign(r['actuated_minus_adjusted_'+PRIMARY[1]])) for r in patterns])
    report+=paragraph('Q4. Opposite and adjacent busy approaches behaved differently. Averaged over the 12 matched case/rate cells, '
          'opposite minus adjacent total delay was '+', '.join(f'{sign(stats.mean(r["opposite_minus_adjacent_s"] for r in same_cell if r["controller"]==c))} s for {CONTROLLER_NAMES[c].lower()}' for c in CONTROLLERS)+
          '. The sign therefore depends on the controller. Opposite busy approaches share a green phase, while adjacent busy approaches use different phases. The tested orientations were fixed within each pattern.')
    report+=paragraph('The conditional table retains all five patterns at each case, rate, and controller.')+link('data/conditional_pattern_comparisons.csv','Conditional directional comparisons (CSV)')
    report+=table(('Outcome','Controller or difference','Speed B−A','Speed D−C','Turns C−A','Turns D−B','Interaction with interval'),
        [(METRIC_NAMES[m],CONTROLLER_NAMES.get(c,'Actuated − adjusted'),
          *(sign(g['effect_s']) for g in values[:4]),sign(values[-1]['effect_s'])+' '+ci(values[-1]['ci_lower_s'],values[-1]['ci_upper_s']))
         for m,c in itertools.product(PRIMARY,(*CONTROLLERS,'actuated_minus_adjusted'))
         for values in [[x for x in factorial if x['metric']==m and x['target']==c]]],
         'Matched contrasts averaged over 15 rate/pattern cells (s/vehicle)')
    report+=paragraph('Q5. Speed variation raised both delay means on the tested grid for each controller, holding turning status fixed. '
         'The effect was smaller than the change associated with introducing turns.')
    report+=paragraph('Q6. Turning traffic produced a large increase in both measures, particularly under high demand. The C/D workloads include different routes and permissive movements. '
         'For adjusted timing, the split can also differ across A–D cells, so that contrast includes the effect of the plan-selection rule.')
    report+=paragraph('Q7. The interaction is the speed effect with turns minus the speed effect without turns. The grid-wide interaction estimates are small relative to the turning contrasts. '
          'The intervals above describe average effects over the fixed grid. Stronger effects in an individual cell can coexist with small grid averages.')
    report+=section('consistency','Q8–Q9. Consistency, unusual runs, and fairness')
    report+=paragraph(f'Actuation lowered total delay versus adjusted timing on all ten seeds in {win["all_ten_improved"]} scenarios. '
          f'The pointwise intervals for that contrast fell entirely below zero in {win["negative_intervals"]}, entirely above zero in {win["positive_intervals"]}, and crossed zero in the remaining six.')
    flag_counts=Counter(r['kind'] for r in flags)
    flagged=[r for r in flags if r['kind']=='seed_iqr']
    flagged_runs={(r['scenario'],r['seed'],controller) for r in flagged for controller in r['comparison'].split('_minus_')}
    report+=paragraph(f'The 1.5×IQR screen flagged {flag_counts["seed_iqr"]} comparison/metric observations involving {len(flagged_runs)} distinct simulations. '
         'Both delay measures agreed with independent recomputation from raw trips for every flagged run. The register records each change in entry and in-network delay and the mean after leaving out that observation. All flags were retained.')
    report+=table(('Overall total-delay improvement versus','Scenarios','Any approach mean timeLoss ↑',
          'Any approach total delay ↑','Any approach P95 wait ↑','Any movement P95 wait ↑','Overall P95 wait ↑'),
        [(CONTROLLER_NAMES[r['baseline']],r['improved_scenarios'],r['approach_mean_time_loss_s_scenarios'],
          r['approach_mean_total_delay_s_scenarios'],r['approach_p95_waiting_s_scenarios'],
          r['movement_p95_waiting_s_scenarios'],r['p95_waiting_s_scenarios']) for r in fair])
    example=fair[1]['approach_mean_total_delay_s_largest']
    report+=paragraph(f'Among scenarios with lower overall total delay than adjusted timing, the largest approach increase was '
          f'{sign(example["mean_total_delay_s_minus_adjusted"])} s/vehicle on approach {example["group"]} in {example["scenario"]}. '
          f'Its overall difference was {sign(indexed[example["scenario"]]["actuated_minus_adjusted_"+PRIMARY[1]])} s/vehicle. '
          'This is a descriptive tradeoff under that traffic pattern. Empty turning groups remain blank and sparse groups retain their counts.')
    report+=link('data/movement_summaries.csv','Movement and approach-by-movement summaries')
    report+=section('histories','Q10. What the queue and phase histories show')
    typical=[r for r in histories if r['typical']=='True']
    report+=paragraph('Cases were selected using total delay versus adjusted timing. The rules were largest reduction, smallest absolute difference, and largest increase. '
          'For each case the typical seed is closest to the median matched effect. The diagnostic collection includes the flagged seeds in these three cases.')
    report+=table(('Case','Seed','Controller','Total delay (s/veh)','Mean halted','Mean pending','First / last 300 s pending',
         'Mean full green (s)','Switches','Stopped left ahead of stopped straight (lane-seconds)'),
        [(r['scenario'],r['seed'],CONTROLLER_NAMES[r['controller']],num(r['total_delay_s']),num(r['mean_halted']),num(r['mean_pending']),
          num(r['early_pending'])+' / '+num(r['late_pending']),num(r['full_green_mean_s']),r['switches_inside_window'],
          r['green_stopped_left_ahead_of_straight_lane_seconds'] or '—') for r in typical])
    report+=paragraph('In C with one busy approach at high demand, seed 5, actuation had fewer halted vehicles on incoming roads than adjusted timing and more pending vehicles outside the network. '
        'Both controllers accumulated pending demand. The adjusted plan had more sampled seconds with a stopped left-turn vehicle near the stop line ahead of a stopped straight vehicle during green. '
        'These snapshots document shared-lane obstruction opportunities. They do not identify why each vehicle stopped or isolate a causal contribution to the controller difference.')
    report+=paragraph('For the two selected turning cases, headless replays added lane position while reproducing every saved trip and signal record. '
        'The no-turn comparison and flagged seeds were checked using the original histories. Quiet green seconds in the diagnostic CSV mean no halted or pending vehicles on the green approaches. Moving arrivals can still use that green.')
    for entry in diagnostics:
        caption=f'{entry["scenario"]}, seed {entry["seed"]}. '+('Typical repetition.' if entry['typical'] else 'Flagged repetition.')
        if entry['typical']:
            report+=chart('diagnostics',entry['key'],caption)
        else:
            report+='<details><summary>'+text(caption)+'</summary>'+chart('diagnostics',entry['key'],caption)+'</details>'
    report+=section('followups','Q11. Follow-up and sensitivity tests')
    report+=followup_section(followups,follow_pairs,follow_checks,indexed)
    report+=section('figures','Fourteen main figures')
    for folder,metric in zip(('time_loss','total_delay'),PRIMARY):
        report+='<h3>'+text(METRIC_NAMES[metric])+'</h3>'
        for image in sorted((OUTPUT/'figures'/folder).glob('*.png')):
            report+=chart(folder,image.stem,image.stem.replace('_',' ')+' · '+METRIC_NAMES[metric])
    report+=section('verification','Methods, verification, and scope')
    report+=paragraph('Every core scenario has equal weight. Each scenario mean equally weights its ten evaluation runs. '
        'Confidence limits are exploratory pointwise percentiles from 2,000 paired seed resamples using random seed 293. '
        'Subgroup and factorial intervals resample common seed IDs together across the fixed scenario grid. A percentage is the reduction of the corresponding means. '
        'Repeated runs, rather than vehicles, supply the uncertainty estimate. The analysis makes many comparisons and intervals are unadjusted.')
    report+=paragraph('The analysis reproduced the source means and standard deviations, matched all 600 controller triplets, and reproduced 360 existing paired delay intervals. '
        'The saved core audit had zero warnings and incomplete cohorts. The follow-up checks verify output and input hashes, planned and completed trips, paired demand, and the timing selection. '
        'Raw trips were independently checked on the first seed for every follow-up scenario and controller.')
    report+=paragraph('These findings describe one synthetic intersection with particular geometry, shared turn lanes, vehicle behavior, and assumed arrival and turning distributions. '
         'TimeLoss includes slowing due to routes and interactions. The 900-second core measurement sometimes covers a growing backlog. '
         'The simulation-window difference and the follow-ups are part of the evidence. Transfer to a city intersection requires observed inputs, calibration, and separate validation.')
    report+='<p>'+ ' · '.join([link('analysis_manifest.json','Source hashes and commands'),link('checks.json','Checks'),
            link('../../analysis_plan.md','Evaluation plan'),link('../../project_recap.md','Simulation methods'),
            link('data/findings_evidence.json','Numerical findings')])+'</p>'
    (OUTPUT/'findings_report.html').write_text(page('Traffic signal evaluation',report))
    render_tables()


if __name__=='__main__':
    from analysis_followup_reporting import followup_section
    main()
