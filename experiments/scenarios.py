"""Scenario definitions and matched, explicitly saved vehicle inputs."""
import hashlib
import json
import math
import random
import xml.etree.ElementTree as ET
from pathlib import Path

APPROACHES = ('W', 'E', 'N', 'S')
PATTERNS = {
    'balanced': (.25, .25, .25, .25),
    'one_busy': (.40, .20, .20, .20),
    'two_opposite': (.35, .35, .15, .15),
    'two_adjacent': (.35, .15, .35, .15),
    'three_busy': (.30, .30, .30, .10),
}
DESTINATIONS = {
    'W': {'straight': 'E', 'left': 'N', 'right': 'S'},
    'E': {'straight': 'W', 'left': 'S', 'right': 'N'},
    'N': {'straight': 'S', 'left': 'E', 'right': 'W'},
    'S': {'straight': 'N', 'left': 'W', 'right': 'E'},
}

def rng(seed, stream):
    value = hashlib.sha256(f'{seed}:{stream}'.encode()).digest()
    return random.Random(int.from_bytes(value[:8], 'big'))

def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')

def write_xml(path, root):
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)

def catalog(settings):
    result = {}
    for case in 'ABCD':
        for pattern in PATTERNS:
            for volume, rate in settings['volumes_vph'].items():
                name = f'core_{case}_{pattern}_{volume}'
                result[name] = dict(id=name, suite='core', case=case, pattern=pattern,
                                    rate=rate, arrival='random', special=None)
    medium = settings['volumes_vph']['medium']
    for name, special, rate, arrival in [
        ('left_heavy', 'left_heavy', medium, 'random'),
        ('right_heavy', 'right_heavy', medium, 'random'),
        ('surge', 'surge', medium, 'random'),
        ('direction_shift', 'direction_shift', medium, 'random'),
        ('sparse', None, 120, 'random'),
        ('empty_south', 'empty_south', medium, 'random'),
        ('overload', None, 6000, 'random'),
        ('regular_arrivals', None, medium, 'regular'),
        ('grouped_arrivals', None, medium, 'grouped'),
    ]:
        key = 'extra_' + name
        result[key] = dict(id=key, suite='extra', case='D', pattern='balanced',
                           rate=rate, arrival=arrival, special=special)
    return result

def segments(scenario, settings):
    warm = settings['warmup_seconds']
    length = settings['measurement_seconds']
    end = warm + length
    weights = PATTERNS[scenario['pattern']]
    rate = scenario['rate']
    special = scenario['special']
    if special == 'empty_south':
        weights = (.4, .3, .3, 0)
    if special == 'direction_shift':
        return [(0, warm, rate, PATTERNS['one_busy']),
                (warm, warm + length / 2, rate, PATTERNS['one_busy']),
                (warm + length / 2, end, rate, (.2, .2, .4, .2))]
    if special == 'surge':
        return [(0, warm, rate, weights),
                (warm, warm + length / 3, rate, weights),
                (warm + length / 3, warm + 2 * length / 3, rate * 1.75, weights),
                (warm + 2 * length / 3, end, rate, weights)]
    return [(0, warm, rate, weights), (warm, end, rate, weights)]

def allocations(number, weights):
    """Largest-remainder allocation: exact total, near-exact approach shares."""
    raw = [number * x for x in weights]
    counts = [math.floor(x) for x in raw]
    order = sorted(range(len(weights)), key=lambda i: (-(raw[i] - counts[i]), i))
    for i in order[:number - sum(counts)]:
        counts[i] += 1
    return counts

def generate(scenario, settings, seed, folder):
    """Draw inputs once. Never let a controller independently draw its demand."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    # Separate streams keep arrivals/origins identical across A-D and speeds B/D.
    arrival_rng, origin_rng = rng(seed, 'arrivals'), rng(seed, 'origins')
    speed_rng, turn_rng = rng(seed, 'speeds'), rng(seed, 'turns')
    vehicles = []
    for start, stop, rate, weights in segments(scenario, settings):
        count = int(math.floor(rate * (stop - start) / 3600 + .5))
        if not count:
            continue
        if scenario['arrival'] == 'regular':
            # Each approach has its own evenly spaced stream.
            pairs = []
            for origin, n in zip(APPROACHES, allocations(count, weights)):
                pairs.extend((start + j * (stop - start) / n, origin) for j in range(n))
            pairs.sort()
        else:
            times = sorted(arrival_rng.uniform(start, stop) for _ in range(count))
            if scenario['arrival'] == 'grouped':
                # Compress each 30-second interval into its first 10 seconds.
                times = [start + math.floor((t-start)/30)*30 + ((t-start)%30)/3 for t in times]
            origins = [a for a, n in zip(APPROACHES, allocations(count, weights)) for _ in range(n)]
            origin_rng.shuffle(origins)
            pairs = list(zip(times, origins))
        for depart, origin in pairs:
            factor = speed_rng.gauss(settings['speed_mean'], settings['speed_sd'])
            while not settings['speed_min'] <= factor <= settings['speed_max']:
                factor = speed_rng.gauss(settings['speed_mean'], settings['speed_sd'])
            u = turn_rng.random()
            probs = settings['turn_probabilities']
            if scenario['special'] == 'left_heavy':
                probs = dict(straight=.60, left=.30, right=.10)
            elif scenario['special'] == 'right_heavy':
                probs = dict(straight=.60, left=.10, right=.30)
            movement = 'straight' if u < probs['straight'] else 'left' if u < probs['straight'] + probs['left'] else 'right'
            if scenario['case'] in 'AB':
                movement = 'straight'
            if scenario['case'] in 'AC':
                factor = settings['speed_mean']
            # Round down so no scheduled vehicle crosses a segment/cohort boundary.
            depart = math.floor(depart * 1000) / 1000
            vehicles.append(dict(id=f'veh{len(vehicles):06d}', depart=depart,
                                 approach=origin, movement=movement,
                                 destination=DESTINATIONS[origin][movement],
                                 speed_factor=round(factor, 4),
                                 cohort=settings['warmup_seconds'] <= depart < settings['warmup_seconds'] + settings['measurement_seconds']))
    root = ET.Element('routes')
    # Explicit types remove SUMO's implicit speed distribution and driver noise.
    for v in vehicles:
        ET.SubElement(root, 'vType', id=v['id']+'_type', vClass='passenger',
                      carFollowModel='Krauss', accel='2.6', decel='4.5', emergencyDecel='9',
                      sigma='0', tau='1', length='5', minGap='2.5', maxSpeed='20',
                      speedFactor=str(v['speed_factor']), speedDev='0')
    for v in vehicles:
        item = ET.SubElement(root, 'vehicle', id=v['id'], type=v['id']+'_type',
                             depart=str(v['depart']), departSpeed='desired')
        ET.SubElement(item, 'route', edges=f"{v['approach']}C C{v['destination']}")
    write_xml(folder/'traffic.rou.xml', root)
    manifest = dict(scenario=scenario, seed=seed, vehicles=vehicles)
    write_json(folder/'demand.json', manifest)
    return manifest
