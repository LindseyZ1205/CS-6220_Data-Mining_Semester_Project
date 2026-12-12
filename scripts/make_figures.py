"""Plot descriptive sleep, income, and age comparisons from valid-response summaries."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from common import *
F=HERE/'figures'
COLORS=['#426F86','#B57045','#64865D','#877497']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False})
def save(fig,name):
    # Keep plot titles, axes, and legends; explain sample definitions in the report.
    fig.tight_layout(rect=(0,0,1,.94) if fig._suptitle else (0,0,1,1))
    assert all(t is fig._suptitle for t in fig.texts)
    fig.savefig(F/f'{name}.png',dpi=200,bbox_inches='tight');plt.close(fig)
def main():
    F.mkdir(exist_ok=True)
    fig,ax=plt.subplots(figsize=(10,4.7))
    for filename,label,color in [('sleep_mental','All valid sleep/outcome','#426F86'),('sleep_mental_income_available','Income available','#B57045'),('sleep_mental_income_unavailable','Income unavailable','#64865D'),('sleep_mental_age_available','Age available','#877497')]:
        df=pd.read_csv(T/f'{filename}.csv').set_index('sleep_group').reindex(SLEEP)
        ax.plot(SLEEP,df.mean_days,marker='o',label=label,color=color)
    ax.set(title='Sleep duration and poor mental health',xlabel='Reported sleep hours per 24 hours',ylabel='Mean poor-mental-health days');ax.legend(frameon=False,fontsize=9)
    save(fig,'sleep_mental')
    df=pd.read_csv(T/'income_sleep.csv')
    fig,ax=plt.subplots(figsize=(10,4.7));bottom=np.zeros(len(INCOME))
    colors=plt.get_cmap('Blues')(np.linspace(.25,.9,6))
    for group,color in zip(SLEEP,colors):
        values=df[df.sleep_group.eq(group)].set_index('income_group').reindex(INCOME).pct.to_numpy()
        ax.bar(INCOME,values,bottom=bottom,label=group,color=color);bottom+=values
    ax.set(title='Sleep duration within household-income groups',xlabel='Annual household income (USD)',ylabel='Share of valid sleep responses (%)',ylim=(0,100))
    ax.legend(title='Sleep hours',frameon=False,bbox_to_anchor=(1.01,1))
    save(fig,'income_sleep')
    for filename,key,order,title,out in [('income_sleep_mental','income_group',INCOME,'Sleep and mental health within income groups','sleep_mental_by_income'),('age_sleep_mental','age_group',AGE,'Sleep and mental health within age groups','sleep_mental_by_age')]:
        df=pd.read_csv(T/f'{filename}.csv');fig,axes=plt.subplots(1,2,figsize=(12,4.8))
        for group,color in zip(order,COLORS):
            frame=df[df[key].eq(group)].set_index('sleep_group').reindex(SLEEP)
            axes[0].plot(SLEEP,frame.mean_days,marker='o',label=group,color=color)
            axes[1].plot(SLEEP,frame.days14plus_pct,marker='o',label=group,color=color)
        axes[0].set_ylabel('Mean poor-mental-health days');axes[1].set_ylabel('Reporting 14-30 poor-mental-health days (%)')
        for ax in axes:
            ax.set_xlabel('Reported sleep hours per 24 hours');ax.set_ylim(bottom=0);ax.legend(frameon=False,fontsize=9)
        fig.suptitle(title);save(fig,out)
    print('Saved four exploratory figures.')
if __name__=='__main__':main()
