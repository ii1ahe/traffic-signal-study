import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.metrics import group_metrics, percentile, vehicle_records
from experiments.runner import PROJECT, Study, validate_settings
from experiments.scenarios import APPROACHES, PATTERNS, allocations, catalog, generate

SETTINGS = json.loads((PROJECT/'experiments/validation_settings.json').read_text())

class DesignTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.scenarios=catalog(SETTINGS)

    def tearDown(self):
        self.temp.cleanup()

    def demand(self, case='A',pattern='balanced',seed=7):
        scenario=self.scenarios[f'core_{case}_{pattern}_high']
        return generate(scenario,SETTINGS,seed,self.root/f'{case}_{pattern}_{seed}')['vehicles']

    def test_catalog_has_all_requested_cases(self):
        self.assertEqual(sum(s['suite']=='core' for s in self.scenarios.values()),60)
        self.assertEqual(sum(s['suite']=='extra' for s in self.scenarios.values()),9)

    def test_abcd_share_departures_and_approaches(self):
        all_cases={c:self.demand(c) for c in 'ABCD'}
        keys=lambda rows:[(r['id'],r['depart'],r['approach'],r['cohort']) for r in rows]
        for case in 'BCD':
            self.assertEqual(keys(all_cases['A']),keys(all_cases[case]))
        self.assertEqual([r['speed_factor'] for r in all_cases['B']], [r['speed_factor'] for r in all_cases['D']])
        self.assertEqual([r['movement'] for r in all_cases['C']], [r['movement'] for r in all_cases['D']])

    def test_volumes_preserved_across_patterns(self):
        demands=[self.demand('D',p) for p in PATTERNS]
        self.assertEqual(len({len(d) for d in demands}),1)
        self.assertEqual(len({sum(r['cohort'] for r in d) for d in demands}),1)
        self.assertEqual([r['depart'] for r in demands[0]], [r['depart'] for r in demands[-1]])

    def test_speed_and_routes_are_explicit(self):
        a,d=self.demand('A'),self.demand('D')
        self.assertEqual({r['speed_factor'] for r in a},{1.0})
        self.assertEqual({r['movement'] for r in a},{'straight'})
        self.assertGreater(len({r['speed_factor'] for r in d}),1)
        self.assertEqual({r['movement'] for r in d},{'straight','left','right'})
        self.assertTrue(all(.8<=r['speed_factor']<=1.2 for r in d))
        self.assertTrue(all(r['destination']!=r['approach'] for r in d))

    def test_repeated_seed_reproduces_exact_input(self):
        a=self.demand('D',seed=8)
        b=self.demand('D',seed=8)
        self.assertEqual(a,b)
        self.assertNotEqual(a,self.demand('D',seed=9))

    def test_regular_flows_have_fixed_approach_intervals(self):
        s=self.scenarios['extra_regular_arrivals']
        v=generate(s,SETTINGS,7,self.root/'regular')['vehicles']
        for a in APPROACHES:
            times=[r['depart'] for r in v if r['approach']==a and r['cohort']]
            gaps=[round(y-x,2) for x,y in zip(times,times[1:])]
            self.assertLessEqual(max(gaps)-min(gaps),.01)

    def test_empty_approach_has_no_vehicles(self):
        v=generate(self.scenarios['extra_empty_south'],SETTINGS,7,self.root/'empty')['vehicles']
        self.assertNotIn('S',{r['approach'] for r in v})

    def test_allocation_is_exact(self):
        self.assertEqual(sum(allocations(17,(.35,.35,.15,.15))),17)

    def test_settings_reject_unsupported_step(self):
        s=copy.deepcopy(SETTINGS); s['step_seconds']=.5
        with self.assertRaises(ValueError): validate_settings(s)

class MetricTests(unittest.TestCase):
    def test_nearest_rank_percentile(self):
        self.assertEqual(percentile(list(range(1,101))),95)
        self.assertIsNone(percentile([]))

    def test_unfinished_and_undeparted_not_dropped(self):
        plans=[dict(id=str(i),depart=0,speed_factor=1,cohort=True) for i in range(3)]
        trips={'0':dict(depart='0',arrival='20',departDelay='0',timeLoss='5',waitingTime='2',duration='20'),
               '1':dict(depart='10',arrival='-1',departDelay='10',timeLoss='15',waitingTime='8',vaporized='end')}
        rows=vehicle_records(plans,trips,100)
        m=group_metrics(rows)
        self.assertEqual([r['status'] for r in rows],['complete','unfinished','uninserted'])
        self.assertIsNone(m['mean_time_loss_s'])
        self.assertEqual(m['completed_only_mean_time_loss_s'],5)
        self.assertAlmostEqual(m['mean_accrued_delay_lower_bound_s'],130/3)
        self.assertEqual(m['planned'],3)

    def test_removed_vehicle_not_counted_as_completion(self):
        rows=vehicle_records([dict(id='x',depart=0,speed_factor=1)],
            {'x':dict(depart='0',arrival='30',departDelay='0',vaporized='collision')},100)
        self.assertEqual(rows[0]['status'],'removed')

class SumoIntegrationTests(unittest.TestCase):
    """Actual SUMO runs; short fixtures verify execution, not scientific rankings."""
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.study=Study(SETTINGS,cls.temp.name)
        cls.scenario=catalog(SETTINGS)['core_D_two_adjacent_high']

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_three_controllers_share_exact_demand(self):
        results=[self.study.run_one(self.scenario,12,c) for c in ('fixed','adjusted','actuated')]
        self.assertEqual(len({r['demand_sha256'] for r in results}),1)
        for r in results:
            self.assertTrue(r['overall']['valid_simulation'])
            self.assertEqual(r['overall']['planned'],93)
            self.assertEqual(r['overall']['completed'],93)
        self.assertEqual(results[1]['program_ids'],['study_adjusted'])
        selection=json.loads((self.study.root/'tuning'/self.scenario['id']/'selection.json').read_text())
        self.assertEqual(selection['tuning_seeds'],[10001,10002])
        self.assertNotIn(12,selection['tuning_seeds'])

    def test_seed_leakage_rejected(self):
        with self.assertRaises(ValueError):
            self.study.run_one(self.scenario,10001,'fixed')

    def test_too_short_drain_reports_censoring(self):
        settings=copy.deepcopy(SETTINGS); settings['max_drain_seconds']=1
        study=Study(settings,self.temp.name)
        result=study.run_one(catalog(settings)['extra_overload'],13,'fixed')['overall']
        self.assertTrue(result['valid_simulation'])
        self.assertFalse(result['valid_for_complete_delay_comparison'])
        self.assertGreater(result['unfinished']+result['uninserted'],0)
        self.assertGreater(result['uninserted'],0)
        self.assertIsNone(result['mean_time_loss_s'])
        self.assertGreater(result['max_total_pending'],0)

    def test_cached_run_modification_rejected(self):
        scenario=catalog(SETTINGS)['core_A_balanced_low']
        self.study.run_one(scenario,15,'fixed')
        path=self.study.root/'runs/evaluation'/scenario['id']/'15/fixed/signal.add.xml'
        path.write_text(path.read_text()+'\n')
        with self.assertRaises(ValueError): self.study.run_one(scenario,15,'fixed')

if __name__=='__main__':
    unittest.main()
