"""Readable reporting for planned sensitivity batches."""
from analyze_core import PRIMARY
from write_analysis_report import CONTROLLER_NAMES, ci, link, num, paragraph, sign, table


def estimate(row):
    return sign(row['effect'])+' '+ci(row['ci_lower'],row['ci_upper']) if row['effect'] else 'Unavailable'


def followup_section(summaries, comparisons, checks, core):
    selected={(r['batch'],r['scenario']):r for r in comparisons
              if r['comparison']=='actuated_minus_adjusted' and r['metric']==PRIMARY[1]}
    cohorts={(r['batch'],r['scenario'],r['controller']):r for r in summaries}
    result='<h3>Fresh seeds and broader timing search</h3>'
    result+=paragraph('Fresh seeds 11–30 repeat six comparisons whose initial intervals included zero and the two clearest total-delay increases. '
                      'The original fixed plans were frozen. Both high-demand one-busy cases with turns still showed a total-delay increase for actuation, with intervals above zero. '
                      'Case C with two adjacent busy approaches changed from an increase in the original ten seeds to a decrease in the fresh sample. Several near-zero comparisons remain uncertain.')
    result+=table(('Scenario','Fresh total-delay difference and 95% interval (s/veh)','Actuation lower / higher'),
                  [(scenario,estimate(r),r['negative']+' / '+r['positive'])
                   for (batch,scenario),r in selected.items() if batch=='fresh_seeds'])
    result+=paragraph('Thirteen core scenarios selected 24 seconds north–south, the lowest split in the original candidate grid. '
          'The two high-demand opposite-busy turning cases were retuned with 18 and 21 seconds added, using only preparation seeds. Both selected 21/63 seconds. '
          'The test isolates the split search by holding the 90-second cycle and matching the fresh inputs and the other controllers’ results.')
    result+=table(('Scenario','Expanded NS/EW split (s)','Original split Δ','Broader search Δ and interval (s/veh)'),
                  [(s,cohorts[b,s,'adjusted']['adjusted_ns_green_s']+'/'+str(84-int(cohorts[b,s,'adjusted']['adjusted_ns_green_s'])),
                    estimate(selected['fresh_seeds',s]),estimate(r))
                   for (b,s),r in selected.items() if b=='wider_split'])
    result+='<h3>Longer observation</h3>'
    result+=paragraph('Warm-up and measurement doubled to 600 and 1,800 seconds. Demand rates and the horizon after the last scheduled arrival stayed the same. '
                      'Schedules and cohort sizes changed with the windows. Adjusted timing was selected independently under the new settings. '
                      'The one-busy case C disadvantage grew. The three-busy case D advantage became smaller and its interval crossed zero. This limits interpretation of the original 900-second gain.')
    result+=table(('Scenario','Actuated − adjusted total delay and interval (s/veh)','Complete cohorts by controller (fixed / adjusted / actuated)'),
                  [(s,estimate(r),' / '.join(cohorts[b,s,c]['full_cohort_runs']+'/10' for c in ('fixed','adjusted','actuated')))
                   for (b,s),r in selected.items() if b=='longer_observation'])
    result+='<h3>Nine supplemental conditions</h3>'
    result+=paragraph('All nine ran at full study duration with ten evaluation seeds and independent timing preparation. In the eight cases with complete cohorts, '
        'actuation had lower mean total delay than adjusted timing. The conditions vary in traffic rates, turn mix, directional pattern, or arrival timing and are reported separately from the core averages.')
    changes={
        'extra_left_heavy':'60% straight, 30% left, 10% right',
        'extra_right_heavy':'60% straight, 10% left, 30% right',
        'extra_surge':'Middle-third demand ×1.75',
        'extra_direction_shift':'West-heavy to north-heavy halfway through',
        'extra_sparse':'120 vehicles/hour',
        'extra_empty_south':'South approach empty, total rate held fixed',
        'extra_overload':'6,000 vehicles/hour',
        'extra_regular_arrivals':'Even gaps on each approach',
        'extra_grouped_arrivals':'Bursts in the first 10 seconds of each 30-second block',
    }
    result+=table(('Condition','Changed factor','Actuated − adjusted total delay and interval (s/veh)',
                   'Core reference Δ','Complete paired cohorts'),
        [(s.removeprefix('extra_').replace('_',' '),changes[s],estimate(r),
          sign(core['core_D_one_busy_medium' if s=='extra_direction_shift' else 'core_D_balanced_medium']
               ['actuated_minus_adjusted_'+PRIMARY[1]]),r['eligible_pairs']+'/10')
         for (b,s),r in selected.items() if b=='supplemental'])
    result+=paragraph('The core reference is case D at 1,600 vehicles/hour with balanced demand, except that the direction-shift reference holds the west-heavy pattern throughout. '
                      'The reference column provides descriptive context across workloads. Surge and overload also change the scheduled count, and their comparisons with the reference do not isolate arrival timing.')
    result+=paragraph('The surge recovery rule uses a 60-second rolling mean of halted plus pending demand and 60 consecutive observations at or below the pre-surge reference threshold. '
                      'Recovery was unobserved within the measurement window in all surge runs. Actuated total delay was lower despite the lack of measured recovery.')
    result+='<h3>Overload and delayed completion</h3>'
    result+=paragraph('At 6,000 vehicles/hour none of the 30 original overload runs served the full scheduled cohort by the final horizon. '
        'The initial full-cohort delay comparison is unavailable. The extended drain doubled time after the last arrivals to 3,600 seconds using identical scheduled inputs and the same signal timings. '
        'All scheduled cohorts then completed. Measurement-window throughput and queues were identical at both horizons.')
    result+=table(('Controller','Original completed / planned','Extended completed / planned','Mean pending during measurement','Measurement throughput (veh/h)','Extended mean total delay (s/veh)'),
                  [(CONTROLLER_NAMES[c],a['total_completed']+' / '+a['total_planned'],b['total_completed']+' / '+b['total_planned'],
                    num(a['mean_total_pending']),num(a['throughput_vph']),num(b[PRIMARY[1]]))
                   for c in ('fixed','adjusted','actuated')
                   for a,b in [(cohorts['supplemental','extra_overload',c],cohorts['extended_overload_drain','extra_overload',c])]])
    result+=paragraph('The extended-drain actuated-minus-adjusted total delay was '+estimate(selected['extended_overload_drain','extra_overload'])+
                      ' s/vehicle. Actuation also had lower measurement-window throughput. This stress test provides a mixed result.')
    result+=paragraph('Rotated demand orientations, varied starting offsets, broader cycle-length searches, and real-site calibration remain untested. '
                      'The current checks cover alternate splits, modeled turning shares and arrival patterns, additional seeds, and longer windows.')
    result+=table(('Batch','Evaluation runs','Timing preparation','Invalid runs','Incomplete evaluation cohorts'),
                  [(batch.replace('_',' '),c['evaluation_runs'],c['preparation_runs'],c['invalid_evaluations'],c['incomplete_cohorts'])
                   for batch,c in checks.items()])
    result+='<p>'+ ' · '.join([link('data/followup_controller_summary.csv','Controller results'),link('data/followup_paired_comparisons.csv','Paired follow-up results'),
                                 link('data/followup_runs.csv','Run records'),link('data/followup_checks.json','Verification counts')])+'</p>'
    return result
