"""Connect the sleep/activity question to observed outcomes and subgroup counts."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from analyze import summary
from common import HERE, T, SLEEP
from mining_common import load_clean_data


def main():
    data = load_clean_data()
    overall = summary(data, ['sleep_group', 'EXERANY2'])
    overall.to_csv(T / 'sleep_activity.csv', index=False)
    for field, label in [('age_group', 'age'), ('income_group', 'income')]:
        summary(data, [field, 'sleep_group', 'EXERANY2']).to_csv(
            T / f'sleep_activity_by_{label}.csv', index=False
        )
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), constrained_layout=True)
    for code, label, color in [(1, 'Any activity outside work', '#236B8E'),
                               (2, 'No activity outside work', '#A64B35')]:
        rows = overall.loc[overall.EXERANY2.eq(code)].set_index('sleep_group').reindex(SLEEP)
        for ax, column in zip(axes, ['mean_days', 'days14plus_pct']):
            ax.plot(range(len(SLEEP)), rows[column], marker='o', color=color, label=label)
            ax.set_xticks(range(len(SLEEP)), SLEEP)
            ax.set_xlabel('Reported sleep hours per 24 hours')
            ax.spines[['top', 'right']].set_visible(False)
            ax.grid(axis='y', alpha=.2)
    axes[0].set_ylabel('Mean poor-mental-health days')
    axes[1].set_ylabel('Reporting 14-30 days (%)')
    axes[0].legend(fontsize=8, frameon=False)
    n = int(overall.n.sum())
    fig.suptitle(f'Sleep, activity and mental health | {n:,} valid responses\n'
                 'Unweighted descriptive comparisons; no causal interpretation', fontsize=12)
    fig.savefig(HERE / 'figures' / 'sleep_activity.png', dpi=180)
    plt.close(fig)
    print(f'Activity comparisons complete: {n:,} valid responses.')


if __name__ == '__main__':
    main()
