# -*- coding: utf-8 -*-
"""Render the two planned paper figures from verified evidence (Python 2 or 3)."""
from __future__ import print_function
import json
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'paper', 'figures')
if not os.path.isdir(OUT):
    os.makedirs(OUT)
with open(os.path.join(ROOT, 'paper', 'evidence.json')) as f:
    data = json.load(f)
plt.rcParams.update({'font.family':'serif', 'font.serif':['Times New Roman'],
    'font.size':11, 'axes.titlesize':12, 'axes.labelsize':11,
    'axes.spines.top':False, 'axes.spines.right':False,
    'pdf.fonttype':42, 'ps.fonttype':42, 'svg.fonttype':'none'})

def save(fig, name):
    for extension in ('png','pdf','svg'):
        fig.savefig(os.path.join(OUT, name+'.'+extension), dpi=300)
    plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(6.5, 2.95), sharey=True)
colors = ('#204e76', '#a84b16')
markers = ('o','s')
for ax, metric, title in zip(axes, ('mean_time_loss_s','mean_total_delay_s'), ('(a) In-network timeLoss','(b) Total delay')):
    for comp, color, marker in zip(('fixed','adjusted'), colors, markers):
        rows = sorted([r for r in data['figure1'] if r['comparator']==comp and r['metric']==metric], key=lambda r:r['rate'])
        xs = [r['rate'] for r in rows]
        ys = [r['effect'] for r in rows]
        error = [[r['effect']-r['ci_lower'] for r in rows], [r['ci_upper']-r['effect'] for r in rows]]
        # No connecting line: only three demand levels were tested.
        ax.errorbar(xs, ys, yerr=error, fmt=marker, linestyle='none', color=color,
                    markerfacecolor='white' if comp == 'adjusted' else color,
                    markersize=5, capsize=3, elinewidth=1.2)
    ax.axhline(0, color='#555555', linewidth=.8, linestyle='--')
    ax.set_title(title, loc='left')
    ax.set_xlim(300,3100)
    ax.set_ylim(-34,6)
    ax.set_xticks([600,1600,2800])
    ax.set_xticklabels(['600','1,600','2,800'])
    ax.set_yticks([-30,-20,-10,0])
    ax.grid(axis='y', alpha=.18)
    ax.set_xlabel('Scheduled arrivals (vehicles/hour)')
axes[0].set_ylabel('Mean difference (s/vehicle)')
handles = [Line2D([0],[0], marker=m, color=c, markerfacecolor='white' if m=='s' else c, linestyle='none', label=l) for m,c,l in zip(markers,colors,('Actuated minus equal-split','Actuated minus adjusted'))]
fig.legend(handles=handles, loc='lower center', bbox_to_anchor=(.53,.005), ncol=2, frameon=False, fontsize=10.5)
fig.subplots_adjust(left=.10, right=.98, top=.88, bottom=.29, wspace=.17)
save(fig, 'figure_1_arrival_rates')

fig, ax = plt.subplots(figsize=(6.5,1.95))
metrics = ('mean_time_loss_s','mean_depart_delay_s','mean_total_delay_s')
values = [data['figure2'][m] for m in metrics]
ax.barh([2,1,0], values, height=.50, color=['#204e76','#a84b16','#555555'])
ax.set_yticks([2,1,0])
ax.set_yticklabels(['In-network timeLoss','Entry delay','Total delay'])
ax.set_xlim(-25,56)
ax.set_xticks([-20,0,20,40])
ax.axvline(0, color='#333333', linewidth=.8)
ax.set_xlabel('Actuated minus adjusted fixed (s/vehicle)')
for y, value in zip([2,1,0], values):
    ax.text(value+1.1 if value>0 else value/2, y, '{:+.2f}'.format(value),
            ha='left' if value>0 else 'center', va='center',
            color='#111111' if value>0 else 'white', fontsize=11)
fig.subplots_adjust(left=.25, right=.99, top=.97, bottom=.30)
save(fig, 'figure_2_delay_components')
print('Rendered two figures in PNG, PDF and SVG.')
