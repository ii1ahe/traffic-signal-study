"""Extract measurements without silently dropping unfinished demand."""
import bisect
import csv
import gzip
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from statistics import mean

from .scenarios import APPROACHES, write_json

def open_xml(path):
    return gzip.open(path, 'rb') if str(path).endswith('.gz') else open(path, 'rb')

def percentile(values, probability=.95):
    """Nearest-rank percentile; empty groups return None, never a fake zero."""
    return sorted(values)[max(0, math.ceil(probability * len(values))-1)] if values else None

def average(values):
    return mean(values) if values else None

def save_csv(path, rows, fields=None):
    rows = list(rows)
    fields = fields or sorted({k for row in rows for k in row})
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'wt', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

def vehicle_records(plans, trips, horizon):
    rows = []
    for v in plans:
        t = trips.get(v['id'], {})
        depart = float(t.get('depart', '-1'))
        arrival = float(t.get('arrival', '-1'))
        # SUMO 1.28 may mark still-running vehicles as vaporized="end" at
        # the configured horizon. They are censored, not collisions/removals.
        reason = t.get('vaporized', '')
        removed = reason not in ('', 'false', '0') and not (reason == 'end' and arrival < 0)
        complete = arrival >= 0 and not removed
        entered = depart >= 0
        status = 'complete' if complete else 'removed' if removed else 'unfinished' if entered else 'uninserted'
        delay = float(t['departDelay']) if entered else max(0, horizon - v['depart'])
        loss = float(t.get('timeLoss', '0')) if entered else 0.0
        row = dict(v, actual_depart=depart if entered else None,
                   arrival=arrival if complete else None, status=status,
                   depart_delay_s=delay, time_loss_s=loss if entered else None,
                   waiting_s=float(t.get('waitingTime', '0')) if entered else None,
                   duration_s=float(t.get('duration', '0')) if entered else None,
                   accrued_delay_s=loss + delay)
        if entered and 'speedFactor' in t and abs(float(t['speedFactor']) - v['speed_factor']) > .00002:
            raise ValueError(f"SUMO changed prescribed speed factor for {v['id']}")
        rows.append(row)
    return rows

def group_metrics(rows):
    done = [r for r in rows if r['status'] == 'complete']
    full = len(done) == len(rows) and bool(rows)
    return dict(planned=len(rows), completed=len(done),
                unfinished=sum(r['status'] == 'unfinished' for r in rows),
                uninserted=sum(r['status'] == 'uninserted' for r in rows),
                removed=sum(r['status'] == 'removed' for r in rows),
                completion_fraction=len(done)/len(rows) if rows else None,
                completed_only_mean_time_loss_s=average([r['time_loss_s'] for r in done]),
                mean_time_loss_s=average([r['time_loss_s'] for r in done]) if full else None,
                mean_waiting_s=average([r['waiting_s'] for r in done]) if full else None,
                p95_waiting_s=percentile([r['waiting_s'] for r in done]) if full else None,
                mean_depart_delay_s=average([r['depart_delay_s'] for r in done]) if full else None,
                mean_total_delay_s=average([r['accrued_delay_s'] for r in done]) if full else None,
                mean_duration_s=average([r['duration_s'] for r in done]) if full else None,
                mean_accrued_delay_lower_bound_s=average([r['accrued_delay_s'] for r in rows]))

def recovery(samples, scenario, settings):
    if scenario['special'] != 'surge':
        return {}
    warm, length = settings['warmup_seconds'], settings['measurement_seconds']
    onset, off = warm + length/3, warm + length*2/3
    n = settings['recovery_window_seconds']
    hold = settings['recovery_hold_seconds']
    # Queue samples are one second apart; settings validation enforces that.
    history, rolling = [], []
    for sample in samples:
        history.append(sample['total_halted'] + sample['total_pending'])
        if len(history) >= n:
            rolling.append((sample['time'], mean(history[-n:])))
    baseline = [v for t, v in rolling if warm+n-1 <= t < onset]
    if not baseline:
        return dict(recovery_status='insufficient_presurge_window', recovery_seconds=None)
    threshold = percentile(baseline)
    streak = 0
    for t, value in rolling:
        if t < off+n-1:
            continue
        streak = streak+1 if value <= threshold else 0
        if streak >= hold:
            return dict(recovery_status='observed', recovery_seconds=t-off,
                        recovery_backlog_threshold=threshold)
    return dict(recovery_status='not_observed_before_measurement_end', recovery_seconds=None,
                recovery_backlog_threshold=threshold)

def extract(run_dir):
    run_dir = Path(run_dir)
    request = json.loads((run_dir/'run.json').read_text())
    settings = request['settings']
    manifest = json.loads(Path(request['demand_manifest']).read_text())
    for path, expected in [(Path(request['demand_manifest']), request['manifest_sha256']),
                           (Path(request['demand_manifest']).parent/'traffic.rou.xml', request['demand_sha256'])]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Input changed after this run: {path}')
    warm = settings['warmup_seconds']
    end = warm + settings['measurement_seconds']
    horizon = end + settings['max_drain_seconds']
    trips = {}
    with open_xml(run_dir/'tripinfo.xml.gz') as f:
        for _, element in ET.iterparse(f, events=('end',)):
            if element.tag == 'tripinfo':
                if element.get('id') in trips:
                    raise ValueError('Duplicate tripinfo ID')
                trips[element.get('id')] = dict(element.attrib)
                element.clear()
    known = {v['id'] for v in manifest['vehicles']}
    if set(trips) - known:
        raise ValueError('Unexpected vehicle IDs in trip output')
    all_rows = vehicle_records(manifest['vehicles'], trips, horizon)
    cohort = [v for v in all_rows if v['cohort']]
    overall = group_metrics(cohort)
    # Counts at the common measurement cutoff include all traffic, not just cohort.
    overall['completed_in_measurement_window'] = sum(v['arrival'] is not None and warm <= v['arrival'] < end for v in all_rows)
    overall['throughput_vph'] = overall['completed_in_measurement_window'] * 3600/settings['measurement_seconds']
    overall['pending_at_measurement_end'] = sum(v['depart'] < end and (v['actual_depart'] is None or v['actual_depart'] >= end) for v in all_rows)
    overall['active_at_measurement_end'] = sum(v['actual_depart'] is not None and v['actual_depart'] < end and (v['arrival'] is None or v['arrival'] >= end) for v in all_rows)
    stats = ET.parse(run_dir/'statistics.xml').getroot()
    teleports = int(stats.find('teleports').get('total', 0))
    collisions = int(stats.find('safety').get('collisions', 0))
    overall.update(teleports=teleports, collisions=collisions)
    inserted = sum(v['actual_depart'] is not None for v in all_rows)
    if inserted != int(stats.find('vehicles').get('inserted')):
        raise ValueError('Trip accounting disagrees with SUMO inserted count')
    overall['valid_simulation'] = not (teleports or collisions or any(v['status'] == 'removed' for v in all_rows))
    overall['valid_for_complete_delay_comparison'] = overall['valid_simulation'] and overall['completed'] == overall['planned'] and overall['planned'] > 0
    groups = []
    for approach in APPROACHES:
        groups.append(dict(group_type='approach', group=approach,
                           **group_metrics([v for v in cohort if v['approach'] == approach])))
        for movement in ('straight', 'left', 'right'):
            groups.append(dict(group_type='approach_movement', group=f'{approach}_{movement}',
                               **group_metrics([v for v in cohort if v['approach'] == approach and v['movement'] == movement])))
    for movement in ('straight', 'left', 'right'):
        groups.append(dict(group_type='movement', group=movement,
                           **group_metrics([v for v in cohort if v['movement'] == movement])))
    starts = {a: sorted(v['depart'] for v in all_rows if v['approach'] == a) for a in APPROACHES}
    departures = {a: sorted(v['actual_depart'] for v in all_rows if v['approach'] == a and v['actual_depart'] is not None) for a in APPROACHES}
    samples = []
    with open_xml(run_dir/'fcd.xml.gz') as f:
        for _, element in ET.iterparse(f, events=('end',)):
            if element.tag != 'timestep':
                continue
            t = float(element.get('time'))
            if warm <= t < end:
                halted = dict.fromkeys(APPROACHES, 0)
                for v in element:
                    lane = v.get('lane', '')
                    if lane in [a+'C_0' for a in APPROACHES] and float(v.get('speed')) <= .1:
                        halted[lane[0]] += 1
                sample = {'time': t}
                for a in APPROACHES:
                    sample[a+'_halted'] = halted[a]
                    sample[a+'_pending'] = bisect.bisect_right(starts[a], t) - bisect.bisect_right(departures[a], t)
                sample['total_halted'] = sum(halted.values())
                sample['total_pending'] = sum(sample[a+'_pending'] for a in APPROACHES)
                samples.append(sample)
            element.clear()
    if len(samples) != settings['measurement_seconds']:
        raise ValueError(f'Expected {settings["measurement_seconds"]} queue samples, found {len(samples)}')
    for key in ['total_halted', 'total_pending'] + [a+'_halted' for a in APPROACHES]:
        values = [s[key] for s in samples]
        overall['mean_'+key] = mean(values)
        overall['max_'+key] = max(values)
    overall.update(recovery(samples, manifest['scenario'], settings))
    tls = ET.parse(run_dir/'phases.xml').getroot().findall('tlsState')
    overall['phase_changes_in_measurement'] = sum(warm <= float(t.get('time')) < end for t in tls)
    program_ids = sorted({t.get('programID') for t in tls})
    expected = request['program_id']
    if program_ids != [expected]:
        raise ValueError(f'Wrong signal program: expected {expected}, got {program_ids}')
    measured_groups = [g['mean_time_loss_s'] for g in groups if g['group_type']=='approach' and g['mean_time_loss_s'] is not None]
    overall['worst_approach_mean_time_loss_s'] = max(measured_groups) if measured_groups and overall['valid_for_complete_delay_comparison'] else None
    output = dict(scenario=manifest['scenario']['id'], seed=manifest['seed'],
                  controller=request['controller'], ns_green=request['ns_green'],
                  demand_sha256=request['demand_sha256'], role=request['role'],
                  overall=overall, groups=groups, program_ids=program_ids)
    save_csv(run_dir/'vehicles.csv.gz', all_rows)
    save_csv(run_dir/'queues.csv.gz', samples)
    write_json(run_dir/'metrics.json', output)
    return output
