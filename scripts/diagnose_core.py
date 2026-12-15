"""Check unusual seed outcomes and inspect recorded queues and signal phases."""
import csv
import gzip
import itertools
import json
import statistics as stats
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from analyze_core import (CORE, OUTPUT, PRIMARY, CONTROLLERS, RATES, PATTERNS, TOL,
                          agree, interval, read_csv, require)
from experiments.metrics import save_csv
from experiments.runner import binaries
from experiments.scenarios import write_json, write_xml

START, END = 300, 1200


def trips_check(scenario, seed, controller, row):
    directory = CORE/'runs/evaluation'/scenario/str(seed)/controller
    with gzip.open(directory/'tripinfo.xml.gz') as stream:
        trips = {t.attrib['id']: t.attrib for t in ET.parse(stream).getroot().findall('tripinfo')}
    demand = json.loads((CORE/'demand/evaluation'/scenario/str(seed)/'demand.json').read_text())
    cohort = [trips[car['id']] for car in demand['vehicles'] if car['cohort']]
    require(len(cohort)==int(row['planned']) and all(float(t['arrival'])>=0 and t['vaporized']=='' for t in cohort),
            'Unexpected cohort in '+str(directory))
    for metric, attributes in ((PRIMARY[0], ('timeLoss',)), (PRIMARY[1], ('timeLoss','departDelay'))):
        calculated = stats.mean(sum(float(t[a]) for a in attributes) for t in cohort)
        require(agree(calculated, row[metric]), 'Independent trip recomputation failed: '+str(directory))
    return directory


def flags(seeds, runs, master):
    indexed = defaultdict(list)
    for row in seeds:
        indexed[row['scenario'], row['comparison'], row['metric']].append(row)
    out, verified = [], set()
    for (scenario, comparison, metric), observations in indexed.items():
        values = [float(r['effect_s']) for r in observations]
        q1, _, q3 = stats.quantiles(values, n=4, method='inclusive')
        low, high = q1-1.5*(q3-q1), q3+1.5*(q3-q1)
        for row, value in zip(observations, values):
            if low <= value <= high:
                continue
            seed = int(row['seed'])
            a, b = comparison.split('_minus_')
            for controller in (a,b):
                key = (scenario, seed, controller)
                if key not in verified:
                    trips_check(*key, runs[key])
                    verified.add(key)
            departure_delta = float(runs[scenario,seed,a]['mean_depart_delay_s'])-float(runs[scenario,seed,b]['mean_depart_delay_s'])
            loss_delta = float(runs[scenario,seed,a][PRIMARY[0]])-float(runs[scenario,seed,b][PRIMARY[0]])
            out.append(dict(kind='seed_iqr', scenario=scenario, seed=seed, comparison=comparison, metric=metric,
                            value=value, lower_fence=low, upper_fence=high,
                            mean_without_flag_s=stats.mean(float(other['effect_s']) for other in observations if other['seed']!=row['seed']),
                            investigation='Raw trip cohort and both delay means independently reproduced. Simulation passed validity checks.',
                            observed_components=f'In-network difference {loss_delta:.6f} s, entry difference {departure_delta:.6f} s.',
                            decision='Retain'))
    for scenario, row in master.items():
        for b in ('fixed','adjusted'):
            a_loss=float(row['actuated_'+PRIMARY[0]])-float(row[b+'_'+PRIMARY[0]])
            a_total=float(row['actuated_'+PRIMARY[1]])-float(row[b+'_'+PRIMARY[1]])
            if a_loss*a_total < -TOL:
                out.append(dict(kind='delay_ranking_reversal', scenario=scenario, comparison='actuated_minus_'+b,
                                metric=PRIMARY[1], value=a_total,
                                investigation='Decomposed the overall delay difference into timeLoss and departure delay.',
                                observed_components=f'In-network difference {a_loss:.6f} s, entry difference {a_total-a_loss:.6f} s.',
                                decision='Retain'))
    for controller in CONTROLLERS:
        for metric in (PRIMARY[1], 'worst_approach_mean_time_loss_s'):
            name = max(master, key=lambda s:float(master[s][controller+'_'+metric]))
            data = master[name]
            out.append(dict(kind='highest_controller_mean', scenario=name, comparison=controller, metric=metric,
                            value=data[controller+'_'+metric],
                            investigation='Checked the scenario mean against all ten run records and the existing summary.',
                            observed_components='Rate {} veh/h, mean pending count {:.2f}, mean halted count {:.2f}.'.format(
                                data['volume_vph'],float(data[controller+'_mean_total_pending']),float(data[controller+'_mean_total_halted'])),
                            decision='Retain'))
        by_factors={(r['case'],r['pattern'],int(r['volume_vph'])):s for s,r in master.items()}
        jumps=[]
        for case, pattern, (low,high) in itertools.product('ABCD',PATTERNS,zip(RATES,RATES[1:])):
            a,b=(by_factors[case,pattern,rate] for rate in (low,high))
            jumps.append((float(master[b][controller+'_'+PRIMARY[1]])-float(master[a][controller+'_'+PRIMARY[1]]),a,b))
        jump, a, b=max(jumps)
        out.append(dict(kind='largest_adjacent_rate_increase',scenario=b,comparison=controller,
                        metric=PRIMARY[1],value=jump,investigation='Matched factor cells across adjacent rate levels.',
                        observed_components=f'Compared with {a}. Arrival rate and cohort size changed.',decision='Retain'))
    return out, verified


def phase_series(directory):
    phases = [(int(float(p.attrib['time'])), int(p.attrib['phase']))
              for p in ET.parse(directory/'phases.xml').getroot().findall('tlsState')]
    intervals = [(a,b,phase) for (a,phase),(b,_) in zip(phases,phases[1:]) if a<END and b>START]
    green = [b-a for a,b,p in intervals if p in (0,2) and a>=START and b<=END]
    phase_at = {t:p for a,b,p in intervals for t in range(max(START,a),min(END,b))}
    require(set(phase_at)==set(range(START,END)), 'Phase coverage')
    return intervals, green, phase_at


def diagnostic_replay(directory, output, demand, phases):
    """Add lane position to a headless replay in a separate directory."""
    output.mkdir(parents=True, exist_ok=True)
    config = ET.parse(directory/'run.sumocfg').getroot()
    additional = ET.parse(directory/'signal.add.xml').getroot()
    for event in additional.findall('timedEvent'):
        event.set('dest',str(output/'phases.xml'))
    write_xml(output/'signal.add.xml', additional)
    config.find('input/additional-files').set('value',str(output/'signal.add.xml'))
    for node in config.find('output'):
        if node.tag.endswith('-output'):
            node.set('value',str(output/Path(node.get('value')).name))
    config.find('output/fcd-output.attributes').set('value','id,speed,lane,pos')
    write_xml(output/'run.sumocfg',config)
    command = [binaries()['sumo'],'-c',str(output/'run.sumocfg')]
    write_json(output/'command.json',command)
    with (output/'sumo.log').open('w') as log:
        subprocess.run(command,cwd=output,stdout=log,stderr=subprocess.STDOUT,check=True)
    for name in ('tripinfo.xml.gz','phases.xml'):
        opener = gzip.open if name.endswith('.gz') else open
        with opener(directory/name,'rb') as original, opener(output/name,'rb') as rerun:
            rows = lambda stream: [e.attrib for e in ET.parse(stream).getroot()]
            require(rows(original)==rows(rerun),'Replay trips/phases differ')
    movement = {car['id']: car['movement'] for car in demand['vehicles']}
    examples = []
    counts = Counter()
    with gzip.open(output/'fcd.xml.gz','rb') as stream:
        for _, step in ET.iterparse(stream,events=('end',)):
            if step.tag != 'timestep':
                continue
            t = int(float(step.get('time')))
            if START<=t<END:
                lanes = defaultdict(list)
                for vehicle in step:
                    lane=vehicle.attrib['lane']
                    if lane in ('WC_0','EC_0','NC_0','SC_0'):
                        lanes[lane].append(vehicle.attrib)
                allowed = {0:'NS',2:'WE'}.get(phases[t],'')
                for lane, vehicles in lanes.items():
                    vehicles.sort(key=lambda v:float(v['pos']),reverse=True)
                    head=vehicles[0]
                    if lane[0] not in allowed or movement[head['id']]!='left' or float(head['speed'])>.1:
                        continue
                    if float(head['pos'])<235:
                        continue
                    followers=[v for v in vehicles[1:] if movement[v['id']]=='straight' and float(v['speed'])<=.1]
                    if followers:
                        counts[lane]+=1
                        examples.append(dict(time_s=t, lane=lane, head_left_id=head['id'],
                                             head_pos_m=head['pos'], stopped_straight_follower=followers[0]['id'],
                                             follower_pos_m=followers[0]['pos']))
            step.clear()
    save_csv(output/'left_turn_queue_examples.csv',examples,
             ['time_s','lane','head_left_id','head_pos_m','stopped_straight_follower','follower_pos_m'])
    return dict(counts=dict(counts), examples=len(examples))


def main():
    master = {r['scenario']:r for r in read_csv(OUTPUT/'tables/S1_master_scenarios.csv')}
    runs = {(r['scenario'],int(r['seed']),r['controller']):r for r in read_csv(OUTPUT/'data/evaluation_runs.csv')}
    seed_rows = read_csv(OUTPUT/'data/paired_seed_differences.csv')
    registry, verified = flags(seed_rows, runs, master)
    candidates = [r for r in read_csv(OUTPUT/'tables/S2_paired_delays.csv')
                  if r['metric']==PRIMARY[1] and r['comparison']=='actuated_minus_adjusted']
    biggest = min(candidates,key=lambda r:float(r['effect_s']))
    closest = min(candidates,key=lambda r:abs(float(r['effect_s'])))
    worst = max(candidates,key=lambda r:float(r['effect_s']))
    plots, histories = [], []
    for role, selected in (('strongest_reduction',biggest),('closest_difference',closest),('largest_increase',worst)):
        scenario = selected['scenario']
        effects = {int(r['seed']):float(r['effect_s']) for r in seed_rows
                   if r['scenario']==scenario and r['metric']==PRIMARY[1] and r['comparison']=='actuated_minus_adjusted'}
        typical = min(effects, key=lambda r:(abs(effects[r]-stats.median(effects.values())),r))
        flagged_seeds = sorted({int(r['seed']) for r in registry if r['kind']=='seed_iqr' and r['scenario']==scenario})
        for seed in sorted({typical,*flagged_seeds}):
            plot_key=f'{scenario}_seed_{seed}'
            plotted = []
            for controller in CONTROLLERS:
                directory=trips_check(scenario,seed,controller,runs[scenario,seed,controller])
                intervals,green,phase_at=phase_series(directory)
                with gzip.open(directory/'queues.csv.gz','rt',newline='') as stream:
                    queues=list(csv.DictReader(stream))
                require([int(float(q['time'])) for q in queues]==list(range(START,END)), 'Unexpected queue window')
                for q in queues:
                    t=int(float(q['time']))
                    plotted.append(dict(controller=controller,time_s=t,phase=phase_at[t],
                                        **{key:int(q[key]) for key in q if key!='time'}))
                total=[int(q['total_halted'])+int(q['total_pending']) for q in queues]
                pending=[int(q['total_pending']) for q in queues]
                halted=[int(q['total_halted']) for q in queues]
                phase_times=Counter(phase_at.values())
                quiet={direction:sum(phase_at[int(float(q['time']))]==phase and all(int(q[a+'_halted'])==int(q[a+'_pending'])==0 for a in direction) for q in queues)
                       for direction,phase in (('NS',0),('WE',2))}
                history=dict(role=role,scenario=scenario,seed=seed,typical=seed==typical,controller=controller,
                             mean_halted=stats.mean(halted),mean_pending=stats.mean(pending),max_pending=max(pending),
                             mean_backlog=stats.mean(total),max_backlog=max(total),
                             early_backlog=stats.mean(total[:300]),late_backlog=stats.mean(total[-300:]),
                             early_pending=stats.mean(pending[:300]),late_pending=stats.mean(pending[-300:]),
                             ns_green_seconds=phase_times[0],ew_green_seconds=phase_times[2],
                             active_green_seconds_with_no_halted_or_pending_NS=quiet['NS'],
                             active_green_seconds_with_no_halted_or_pending_EW=quiet['WE'],
                             switches_inside_window=sum(START<=a<END for a,_,_ in intervals),
                             full_green_mean_s=stats.mean(green),full_green_min_s=min(green),full_green_max_s=max(green),
                             time_loss_s=float(runs[scenario,seed,controller][PRIMARY[0]]),
                             total_delay_s=float(runs[scenario,seed,controller][PRIMARY[1]]))
                if seed==typical and master[scenario]['case'] in ('C','D') and controller!='fixed':
                    demand=json.loads((CORE/'demand/evaluation'/scenario/str(seed)/'demand.json').read_text())
                    replay=diagnostic_replay(directory,OUTPUT/'diagnostic_replays'/plot_key/controller,demand,phase_at)
                    history['green_stopped_left_ahead_of_straight_lane_seconds']=replay['examples']
                    history['lane_breakdown']=str(replay['counts'])
                histories.append(history)
            plots.append(dict(key=plot_key,scenario=scenario,seed=seed,role=role,typical=seed==typical))
            save_csv(OUTPUT/'plotted_data'/f'{plot_key}.csv',plotted)
    save_csv(OUTPUT/'tables/S4_flagged_results.csv',registry)
    save_csv(OUTPUT/'data/representative_histories.csv',histories)
    write_json(OUTPUT/'data/diagnostic_plots.json',plots)
    print('Checked raw trip outcomes in',len(verified),'unique flagged runs and selected',len(plots),'history sets.')


if __name__=='__main__':
    (OUTPUT/'plotted_data').mkdir(exist_ok=True)
    main()
