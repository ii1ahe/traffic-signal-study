"""Render the recorded analysis data with Matplotlib.

Usage: MPLCONFIGDIR=/tmp/surf-mpl python scripts/plot_core_analysis.py
This renderer also supports the workstation's installed Python 2.7/Matplotlib
2.2.4. All simulation and analysis calculations use Python 3.
"""
from __future__ import print_function

import csv
import itertools
import json
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'analysis', 'core_60')
CONTROLLERS = ('fixed', 'adjusted', 'actuated')
LABELS = ('Fixed', 'Adjusted fixed', 'Actuated')
COLORS = ('#315977', '#ad5416', '#087e78')
MARKERS = ('o', 's', '^')
RATES = (600, 1600, 2800)
PATTERNS = ('balanced', 'one_busy', 'two_opposite', 'two_adjacent', 'three_busy')
PATTERN_LABELS = ('Balanced', 'One busy', 'Two opposite busy', 'Two adjacent busy', 'Three busy')
CASE_LABELS = {
    'A': 'Same desired speeds, straight only',
    'B': 'Varied desired speeds, straight only',
    'C': 'Same desired speeds, with turns',
    'D': 'Varied desired speeds, with turns',
}
plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.labelcolor':'#233541', 'axes.titlesize':12, 'axes.titleweight':'bold',
                     'figure.facecolor':'white', 'grid.color':'#dce5eb', 'grid.linewidth':.65,
                     'pdf.fonttype':42, 'svg.fonttype':'none'})


def mkdir(path):
    if not os.path.isdir(path):
        os.makedirs(path)


def csv_open(path, mode):
    if sys.version_info[0] == 2:
        return open(path, mode+'b')
    return open(path, mode, newline='', encoding='utf-8')


def read(path):
    with csv_open(os.path.join(OUT, path), 'r') as stream:
        return list(csv.DictReader(stream))


def record(name, rows):
    with csv_open(os.path.join(OUT, 'plotted_data', name+'.csv'), 'w') as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save(fig, folder, name):
    destination = os.path.join(OUT, 'figures', folder)
    mkdir(destination)
    for extension in ('pdf','svg','png'):
        fig.savefig(os.path.join(destination, name+'.'+extension), dpi=160)
    plt.close(fig)


def decorate(fig, title, caption):
    fig.suptitle(title, x=.08, ha='left', y=.975, fontsize=16, fontweight='bold', color='#132b3a')
    handles = [Line2D([0],[0], color=c, marker=m, label=l, linewidth=1.7)
               for c,m,l in zip(COLORS, MARKERS, LABELS)]
    fig.legend(handles=handles, loc='upper right', bbox_to_anchor=(.97,.914), ncol=3, frameon=False)
    fig.text(.08,.021,caption,fontsize=8.5,color='#425562',va='bottom')


def setup(ax, ymax, ylabel):
    ax.set_ylim(0, ymax)
    ax.set_ylabel(ylabel)
    ax.grid(axis='y')
    ax.set_axisbelow(True)


def primary_figures(metric, folder, ylabel, runs, master):
    maximum = max(float(r[metric]) for r in runs)
    ymax = 10 * ((int(maximum * 1.05) // 10) + 1)
    factors = [
        ('volume_vph', 'Arrival rate', [str(r) for r in RATES], [str(r) for r in RATES]),
        ('pattern', 'Directional distribution', list(PATTERNS), [p.replace(' busy','\nbusy') for p in PATTERN_LABELS]),
        ('case', 'Desired speed and turning case', list('ABCD'), list('ABCD')),
    ]
    for number, (factor,title,levels,ticklabels) in enumerate(factors,1):
        rows = read('tables/O{}_{}.csv'.format(number,factor))
        fig,ax = plt.subplots(figsize=(10,5.1))
        fig.subplots_adjust(left=.09,right=.96,top=.80,bottom=.20)
        positions = list(RATES) if number==1 else list(range(len(levels)))
        output=[]
        for index,(controller,color,marker) in enumerate(zip(CONTROLLERS,COLORS,MARKERS)):
            offset = (index-1)*(18 if number==1 else .14)
            centers=[]
            means=[]
            for position, level in zip(positions,levels):
                group = next(r for r in rows if r[factor]==level)
                prefix=controller+'_'+metric
                center=position+offset
                value,lo,hi=(float(group[prefix+suffix]) for suffix in ('','_ci_lower','_ci_upper'))
                centers.append(center)
                means.append(value)
                for r in master:
                    if r[factor]==level:
                        scenario_mean=float(r[prefix])
                        ax.scatter(center, scenario_mean, color=color, s=14, alpha=.20)
                        output.append(dict(kind='scenario_mean',group=level,x=center,controller=controller,
                                           scenario=r['scenario'],value=scenario_mean,ci_lower='',ci_upper=''))
                ax.errorbar(center,value,yerr=[[max(0,value-lo)],[max(0,hi-value)]],color=color,
                            marker=marker,capsize=3,linewidth=1.35,markersize=6,zorder=3)
                output.append(dict(kind='subgroup_mean',group=level,x=center,controller=controller,
                                   scenario='',value=value,ci_lower=lo,ci_upper=hi))
            if number==1:
                ax.plot(centers,means,color=color,lw=1.7)
        ax.set_xticks(positions)
        ax.set_xticklabels(ticklabels)
        ax.set_xlabel('Total scheduled arrivals (vehicles/hour)' if number==1 else title)
        setup(ax,ymax,ylabel)
        counts = ', '.join(r['scenario_count'] for r in rows)
        decorate(fig, ylabel.split(' (')[0]+' by '+title.lower(),
                 'Equal scenario weights. Faint dots show scenario means. Bars show pointwise 95% seed-block bootstrap intervals.\n'
                 +'Scenarios per group: '+counts+'. Ten seed blocks. A/B: straight only. C/D: turns. B/D: varied desired speeds.')
        name='F{}_overview_{}'.format(number,factor)
        record(folder+'_'+name,output)
        save(fig,folder,name)

    for number,case in enumerate('ABCD',4):
        fig,axes=plt.subplots(2,3,figsize=(13,7),sharey=True)
        fig.subplots_adjust(left=.075,right=.97,top=.8,bottom=.14,wspace=.27,hspace=.55)
        axes[1,2].axis('off')
        output=[]
        for ax,pattern,pattern_label in zip(axes.flat,PATTERNS,PATTERN_LABELS):
            for index,(controller,color,marker) in enumerate(zip(CONTROLLERS,COLORS,MARKERS)):
                xs,ys=[],[]
                for rate in RATES:
                    scenario=next(r for r in master if r['case']==case and r['pattern']==pattern and int(r['volume_vph'])==rate)
                    center=rate+(index-1)*43
                    value=float(scenario[controller+'_'+metric])
                    xs.append(center)
                    ys.append(value)
                    for r in runs:
                        if r['scenario']==scenario['scenario'] and r['controller']==controller:
                            x=center+(int(r['seed'])-5.5)*4
                            point=float(r[metric])
                            ax.scatter(x,point,s=11,color=color,alpha=.26)
                            output.append(dict(kind='seed',scenario=scenario['scenario'],pattern=pattern,controller=controller,
                                               volume_vph=rate,seed=r['seed'],x=x,value=point))
                    output.append(dict(kind='mean',scenario=scenario['scenario'],pattern=pattern,controller=controller,
                                       volume_vph=rate,seed='',x=center,value=value))
                ax.plot(xs,ys,color=color,marker=marker,linewidth=1.65,markersize=5)
            ax.set_title(pattern_label,loc='left')
            ax.set_xticks(RATES)
            setup(ax,ymax,ylabel if ax in (axes[0,0],axes[1,0]) else '')
        fig.text(.49,.085,'Total scheduled arrivals (vehicles/hour)',ha='center')
        decorate(fig,'Case '+case+' | '+CASE_LABELS[case],
                 'Lines connect means of ten runs. Small dots show individual seeds. Horizontal offsets keep controllers and repetitions visible.\n'
                 +'Five patterns, three tested rates each. The vertical scale is shared across all figures for this metric.')
        name='F{}_case_{}'.format(number,case)
        record(folder+'_'+name,output)
        save(fig,folder,name)


def diagnostics(entries):
    phase_colors={0:'#70b2a3',1:'#f0d690',2:'#889fc1',3:'#f0d690'}
    for entry in entries:
        rows=read('plotted_data/'+entry['key']+'.csv')
        fig,axes=plt.subplots(3,1,figsize=(11,7.5),sharex=True,sharey=True)
        fig.subplots_adjust(left=.11,right=.96,top=.84,bottom=.14,hspace=.34)
        for ax,controller,display in zip(axes,CONTROLLERS,LABELS):
            data=[r for r in rows if r['controller']==controller]
            x=[int(r['time_s']) for r in data]
            for phase, run in itertools.groupby(data,key=lambda r:int(r['phase'])):
                cycle=list(run)
                ax.axvspan(int(cycle[0]['time_s']),int(cycle[-1]['time_s'])+1,color=phase_colors[phase],alpha=.25,lw=0)
            ax.plot(x,[int(r['total_halted']) for r in data],color='#0b5964',label='Incoming halted',lw=1)
            ax.plot(x,[int(r['total_pending']) for r in data],color='#963c13',label='Pending entry',lw=1.15)
            ax.set_title(display,loc='left')
            ax.set_ylabel('Vehicles')
            ax.grid(axis='y')
        axes[0].legend(loc='upper left',ncol=2,frameon=False)
        axes[-1].set_xlabel('Simulation clock (seconds)')
        axes[-1].set_xlim(300,1200)
        fig.suptitle(entry['scenario']+' | seed '+str(entry['seed']),fontsize=15,fontweight='bold',x=.11,ha='left',y=.965)
        fig.text(.11,.042,'Shading shows north-south green (teal), east-west green (blue), and yellow (gold).\n'
                 +'One-second records within the 900-second measurement window. One matched traffic realization.',fontsize=9)
        save(fig,'diagnostics',entry['key'])


def main():
    runs=read('data/evaluation_runs.csv')
    master=read('tables/S1_master_scenarios.csv')
    primary_figures('mean_time_loss_s','time_loss','Mean timeLoss (s/vehicle)',runs,master)
    primary_figures('mean_total_delay_s','total_delay','Mean total delay (s/vehicle)',runs,master)
    with open(os.path.join(OUT,'data','diagnostic_plots.json')) as stream:
        diagnostics(json.load(stream))
    print('Matplotlib '+matplotlib.__version__+' rendered 14 main figures and the diagnostic histories.')


if __name__=='__main__':
    main()
