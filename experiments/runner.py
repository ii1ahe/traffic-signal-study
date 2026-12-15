"""Build isolated networks, tune on separate seeds, run SUMO, preserve provenance."""
import hashlib
import json
import math
import os
import shlex
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import mean

from .metrics import extract
from .scenarios import generate, write_json, write_xml

PROJECT = Path(__file__).resolve().parents[1]

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def binaries():
    try:
        import sumo
        home = Path(sumo.SUMO_HOME)
    except ImportError:
        home = Path(os.environ.get('SUMO_HOME', '/nonexistent'))
    result = {}
    for name in ('sumo', 'netconvert'):
        path = home/'bin'/name
        found = str(path) if path.is_file() else shutil.which(name)
        if not found:
            raise RuntimeError('SUMO unavailable. Activate .venv, then install requirements.txt.')
        result[name] = str(Path(found).resolve())
    result['version'] = subprocess.check_output([result['sumo'], '--version'], text=True).splitlines()[0]
    return result

def validate_settings(s):
    for k in ('warmup_seconds', 'measurement_seconds', 'max_drain_seconds', 'recovery_window_seconds', 'recovery_hold_seconds'):
        if not isinstance(s[k], int) or s[k] <= 0:
            raise ValueError(f'{k} must be a positive integer')
    if s['step_seconds'] != 1:
        raise ValueError('This extractor requires a 1-second step')
    if not 0 < s['speed_min'] < s['speed_mean'] < s['speed_max'] or s['speed_sd'] <= 0:
        raise ValueError('Invalid speed distribution')
    if s['speed_max'] * 13.89 > 20:
        raise ValueError('Desired speed would exceed the explicit vehicle maxSpeed')
    if set(s['turn_probabilities']) != {'straight', 'left', 'right'} or any(x < 0 for x in s['turn_probabilities'].values()) or not math.isclose(sum(s['turn_probabilities'].values()), 1):
        raise ValueError('Turning probabilities must sum to 1')
    if not s['ns_green_candidates'] or any(not isinstance(x, int) or x < 5 or x > 79 for x in s['ns_green_candidates']):
        raise ValueError('NS greens must be integers from 5 to 79 (84 total green seconds)')
    if len(set(s['tuning_seeds'])) != len(s['tuning_seeds']) or not s['tuning_seeds']:
        raise ValueError('Supply distinct tuning seeds')
    if any(not isinstance(x, int) or x < 0 for x in s['tuning_seeds']):
        raise ValueError('Tuning seeds must be nonnegative integers')
    if set(s['volumes_vph']) != {'low','medium','high'} or any(x <= 0 for x in s['volumes_vph'].values()):
        raise ValueError('Define positive low/medium/high volumes')

class Study:
    def __init__(self, settings, output):
        validate_settings(settings)
        self.settings = settings
        self.bins = binaries()
        source_paths = list(Path(__file__).parent.glob('*.py')) + [PROJECT/'intersection'/x for x in ('intersection.nod.xml','intersection.edg.xml')]
        provenance = dict(settings=settings, sumo_version=self.bins['version'],
                          source_sha256={str(p.relative_to(PROJECT)): digest(p) for p in sorted(source_paths)})
        fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()[:16]
        self.root = Path(output).resolve()/fingerprint
        self.root.mkdir(parents=True, exist_ok=True)
        write_json(self.root/'provenance.json', provenance)
        self.network_dir = self.root/'networks'
        self.network_dir.mkdir(exist_ok=True)
        self.build_networks()

    def build_networks(self):
        for kind in ('static', 'actuated'):
            node = ET.parse(PROJECT/'intersection/intersection.nod.xml').getroot()
            center = next(n for n in node if n.get('id') == 'C')
            center.set('tlType', kind)
            write_xml(self.network_dir/(kind+'.nod.xml'), node)
            shutil.copyfile(PROJECT/'intersection/intersection.edg.xml', self.network_dir/'roads.edg.xml')
            net = self.network_dir/(kind+'.net.xml')
            if not net.exists():
                cmd = [self.bins['netconvert'], '-n', str(self.network_dir/(kind+'.nod.xml')),
                       '-e', str(self.network_dir/'roads.edg.xml'), '-o', str(net),
                       '--tls.cycle.time', '90', '--tls.yellow.time', '3']
                proc = subprocess.run(cmd, capture_output=True, text=True)
                (self.network_dir/(kind+'.log')).write_text(proc.stdout+proc.stderr)
                if proc.returncode:
                    raise RuntimeError(proc.stderr)
            root = ET.parse(net).getroot()
            tls = root.find('tlLogic')
            if tls is None or tls.get('id') != 'C' or tls.get('type') != kind:
                raise ValueError('Unexpected traffic-light network')
            expected_states = ['GGggrrrrGGggrrrr', 'yyyyrrrryyyyrrrr', 'rrrrGGggrrrrGGgg', 'rrrryyyyrrrryyyy']
            if [p.get('state') for p in tls.findall('phase')] != expected_states:
                raise ValueError('Network movement ordering changed; review phase mapping before running')
            phases = tls.findall('phase')
            if [float(p.get('duration')) for p in phases] != [42, 3, 42, 3]:
                raise ValueError('Unexpected baseline phase durations')
            if kind == 'actuated' and any((p.get('minDur'), p.get('maxDur')) != ('5', '50') for p in phases[::2]):
                raise ValueError('Unexpected actuated green limits; review the SUMO version')
            # Assert the straight movement of each approach matches the expected phase.
            for approach, dest, phase in [('N','S',0), ('S','N',0), ('E','W',2), ('W','E',2)]:
                c = next(c for c in root.findall('connection') if c.get('from')==approach+'C' and c.get('to')=='C'+dest)
                if expected_states[phase][int(c.get('linkIndex'))] != 'G':
                    raise ValueError('Signal mapping does not match approach')
        # Geometry and connectivity must agree across controller networks.
        def geometry(path):
            root = ET.parse(path).getroot()
            return ([ET.tostring(e) for e in root.findall('edge')],
                    [ET.tostring(e) for e in root.findall('connection')])
        if geometry(self.network_dir/'static.net.xml') != geometry(self.network_dir/'actuated.net.xml'):
            raise ValueError('Controller networks have different geometry/connectivity')

    def demand(self, scenario, seed, role):
        directory = self.root/'demand'/role/scenario['id']/str(seed)
        if not (directory/'demand.json').exists():
            generate(scenario, self.settings, seed, directory)
        return directory

    def run_one(self, scenario, seed, controller, ns_green=None, role='evaluation'):
        if role == 'evaluation' and seed in self.settings['tuning_seeds']:
            raise ValueError('Evaluation seeds must not overlap tuning seeds')
        demand = self.demand(scenario, seed, role)
        if controller == 'adjusted' and ns_green is None:
            ns_green = self.tune(scenario)
        program_id = 'study_adjusted' if controller == 'adjusted' else '0'
        label = f'adjusted_ns{ns_green}' if role == 'tuning' else controller
        directory = self.root/'runs'/role/scenario['id']/str(seed)/label
        directory.mkdir(parents=True, exist_ok=True)
        route_file = demand/'traffic.rou.xml'
        net = self.network_dir/('actuated.net.xml' if controller == 'actuated' else 'static.net.xml')
        request = dict(scenario=scenario, seed=seed, controller=controller, role=role,
                       ns_green=ns_green, program_id=program_id, settings=self.settings,
                       demand_manifest=str(demand/'demand.json'),
                       demand_sha256=digest(route_file), manifest_sha256=digest(demand/'demand.json'),
                       network_sha256=digest(net))
        if (directory/'complete.json').exists():
            if json.loads((directory/'run.json').read_text()) != request:
                raise ValueError(f'Inputs changed for existing run: {directory}')
            receipt = json.loads((directory/'complete.json').read_text())
            for name, expected_hash in receipt['file_sha256'].items():
                if not (directory/name).exists() or digest(directory/name) != expected_hash:
                    raise ValueError(f'Cached run was modified: {directory/name}')
            return json.loads((directory/'metrics.json').read_text())
        write_json(directory/'run.json', request)
        additional = ET.Element('additional')
        if controller == 'adjusted':
            tls = ET.SubElement(additional, 'tlLogic', id='C', type='static', programID=program_id, offset='0')
            states = ET.parse(net).getroot().find('tlLogic').findall('phase')
            for p, duration in zip(states, (ns_green, 3, 84-ns_green, 3)):
                ET.SubElement(tls, 'phase', duration=str(duration), state=p.get('state'))
        ET.SubElement(additional, 'timedEvent', type='SaveTLSSwitchStates', source='C', dest='phases.xml')
        write_xml(directory/'signal.add.xml', additional)
        config = ET.Element('configuration')
        inp = ET.SubElement(config, 'input')
        for k, value in [('net-file',net), ('route-files',route_file), ('additional-files',directory/'signal.add.xml')]:
            ET.SubElement(inp, k, value=str(value))
        tm = ET.SubElement(config, 'time')
        for k,v in [('begin',0), ('end',sum(self.settings[k] for k in ('warmup_seconds','measurement_seconds','max_drain_seconds'))), ('step-length',1)]:
            ET.SubElement(tm,k,value=str(v))
        output = ET.SubElement(config,'output')
        for k,v in [('tripinfo-output','tripinfo.xml.gz'), ('tripinfo-output.write-unfinished','true'),
                    ('tripinfo-output.write-undeparted','true'), ('statistic-output','statistics.xml'),
                    ('summary-output','summary.xml.gz'), ('fcd-output','fcd.xml.gz'),
                    ('fcd-output.attributes','id,speed,lane'), ('precision','6')]:
            ET.SubElement(output,k,value=v)
        processing = ET.SubElement(config, 'processing')
        for k,v in [('time-to-teleport','-1'), ('max-depart-delay','-1'), ('route-steps','0')]:
            ET.SubElement(processing,k,value=v)
        random = ET.SubElement(config, 'random_number')
        ET.SubElement(random,'seed',value=str(seed))
        report = ET.SubElement(config,'report')
        ET.SubElement(report,'no-step-log',value='true')
        write_xml(directory/'run.sumocfg',config)
        cmd = [self.bins['sumo'], '-c', str(directory/'run.sumocfg')]
        write_json(directory/'command.json',cmd)
        (directory/'replay.sh').write_text('#!/usr/bin/env bash\nset -euo pipefail\ncd '+shlex.quote(str(directory))+'\nexec '+shlex.join(cmd)+'\n')
        with open(directory/'sumo.log','w') as log:
            proc = subprocess.run(cmd, cwd=directory, stdout=log, stderr=subprocess.STDOUT)
        if proc.returncode:
            raise RuntimeError(f'SUMO failed; inspect {directory / "sumo.log"}')
        metrics = extract(directory)
        tracked = ['run.sumocfg', 'signal.add.xml', 'tripinfo.xml.gz', 'statistics.xml',
                   'summary.xml.gz', 'fcd.xml.gz', 'phases.xml', 'metrics.json']
        write_json(directory/'complete.json',dict(returncode=0, valid=metrics['overall']['valid_simulation'],
                                                 file_sha256={name:digest(directory/name) for name in tracked}))
        return metrics

    def tune(self, scenario):
        destination = self.root/'tuning'/scenario['id']
        destination.mkdir(parents=True, exist_ok=True)
        chosen = destination/'selection.json'
        if chosen.exists():
            return json.loads(chosen.read_text())['ns_green']
        candidates = []
        for ns in self.settings['ns_green_candidates']:
            results = [self.run_one(scenario, seed, 'adjusted', ns, role='tuning')['overall'] for seed in self.settings['tuning_seeds']]
            candidates.append(dict(ns_green=ns, ew_green=84-ns,
                                   valid=all(r['valid_simulation'] for r in results),
                                   mean_unserved=mean(r['planned']-r['completed'] for r in results),
                                   mean_accrued_delay=mean(r['mean_accrued_delay_lower_bound_s'] for r in results)))
        write_json(destination/'candidates.json', candidates)
        valid = [c for c in candidates if c['valid']]
        if not valid:
            raise RuntimeError('No valid tuning candidate; inspect collision/teleport diagnostics')
        best = min(valid, key=lambda c:(c['mean_unserved'],c['mean_accrued_delay'],abs(c['ns_green']-42),c['ns_green']))
        write_json(chosen, dict(best, tuning_seeds=self.settings['tuning_seeds'],
                               objective='minimize unserved cohort, then mean accrued timeLoss+departure delay; ties closest to 42'))
        return best['ns_green']
