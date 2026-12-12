"""Compare BMI distributions with Gaussian KDE and a bandwidth validation split.

Repeated BMI values are combined into frequency weights, not sampled. This is
algebraically the same Gaussian KDE as placing one kernel on every observation.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import platform
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy
from scipy.special import logsumexp

from common import HERE, T, json_write

BANDWIDTHS = (0.5, 1.0, 2.0)
GROUPS = ("0 days", "1-13 days", "14-30 days")


def mental_health_groups(values):
    """Return descriptive response groups, not clinical diagnoses."""
    return pd.cut(values, [-0.5, 0.5, 13.5, 30.5], labels=GROUPS)


def empirical_masses(values):
    """Keep every observation through its count at each unique BMI value."""
    values = np.asarray(values, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("KDE values must be a nonempty finite one-dimensional array.")
    return np.unique(values, return_counts=True)


def gaussian_log_density(points, centers, counts, bandwidth, block_size=128):
    """Evaluate an exact frequency-weighted Gaussian KDE without underflow.

    Bandwidth is the Gaussian standard deviation in BMI units. Evaluation is
    blocked to avoid creating a full points-by-centers matrix in memory.
    """
    points = np.asarray(points, dtype=float)
    centers = np.asarray(centers, dtype=float)
    counts = np.asarray(counts, dtype=float)
    if points.ndim != 1 or not np.isfinite(points).all():
        raise ValueError("Evaluation points must be finite and one-dimensional.")
    if centers.ndim != 1 or counts.shape != centers.shape or not len(centers):
        raise ValueError("Centers and counts must be nonempty matching arrays.")
    if not np.isfinite(centers).all() or not np.isfinite(counts).all() or (counts <= 0).any():
        raise ValueError("Centers must be finite and counts must be positive.")
    if not np.isfinite(bandwidth) or bandwidth <= 0 or block_size < 1:
        raise ValueError("Bandwidth and block size must be positive.")
    log_weights = np.log(counts) - np.log(counts.sum())
    constant = np.log(bandwidth) + 0.5 * np.log(2 * np.pi)
    result = np.empty(len(points), dtype=float)
    for start in range(0, len(points), block_size):
        z = (points[start:start + block_size, None] - centers[None, :]) / bandwidth
        result[start:start + block_size] = logsumexp(-0.5 * z * z + log_weights, axis=1) - constant
    return result


def validate_bandwidths(train_values, validation_values):
    """Compare candidates using the mean validation log density, larger is better."""
    centers, counts = empirical_masses(train_values)
    validation_centers, validation_counts = empirical_masses(validation_values)
    return {
        bandwidth: float(np.average(
            gaussian_log_density(validation_centers, centers, counts, bandwidth),
            weights=validation_counts,
        ))
        for bandwidth in BANDWIDTHS
    }


def main():
    from mining_common import load_clean_data, split_rows

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=6220)
    args = parser.parse_args()
    started = time.perf_counter()
    data = load_clean_data()
    eligible = data.dropna(subset=["_BMI5", "MENTHLTH"]).copy()
    eligible["mental_health_group"] = mental_health_groups(eligible.MENTHLTH)
    if eligible.mental_health_group.isna().any():
        raise ValueError("Valid mental-health values did not map to a response group.")
    train_indices, validation_indices = split_rows(eligible, seed=args.seed)
    train = eligible.loc[train_indices]
    validation = eligible.loc[validation_indices]
    if set(train.index).intersection(validation.index) or len(train) + len(validation) != len(eligible):
        raise AssertionError("The training and validation rows must partition the eligible sample.")

    T.mkdir(exist_ok=True)
    (HERE / "figures").mkdir(exist_ok=True)
    grid_start = float(eligible._BMI5.min() - 8 * max(BANDWIDTHS))
    grid_stop = float(eligible._BMI5.max() + 8 * max(BANDWIDTHS))
    # Every kernel has at least eight standard deviations inside this integration grid.
    grid = np.linspace(grid_start, grid_stop, int(np.ceil((grid_stop - grid_start) / 0.05)) + 1)
    bin_start = np.floor(eligible._BMI5.min())
    bin_stop = np.ceil(eligible._BMI5.max()) + 1
    bins = np.arange(bin_start, bin_stop + 1, 1)
    metric_rows, summary_rows, curve_frames = [], [], []
    selected, integrals, selected_densities = {}, {}, {}
    colors = {0.5: "#236e9e", 1.0: "#bd5b2c", 2.0: "#467446"}
    fig, axes = plt.subplots(3, 1, figsize=(9, 10), sharex=True, sharey=True)

    for group, axis in zip(GROUPS, axes):
        full_values = eligible.loc[eligible.mental_health_group.eq(group), "_BMI5"].to_numpy()
        train_values = train.loc[train.mental_health_group.eq(group), "_BMI5"].to_numpy()
        validation_values = validation.loc[validation.mental_health_group.eq(group), "_BMI5"].to_numpy()
        scores = validate_bandwidths(train_values, validation_values)
        best = max(BANDWIDTHS, key=lambda bandwidth: scores[bandwidth])
        selected[group] = best
        centers, counts = empirical_masses(full_values)
        axis.hist(full_values, bins=bins, density=True, color="#b7bec4", alpha=0.55,
                  label="Histogram (1 BMI unit)")
        best_density = None
        integrals[group] = {}
        for bandwidth in BANDWIDTHS:
            metric_rows.append({"group": group, "bandwidth": bandwidth,
                                "train_n": len(train_values), "validation_n": len(validation_values),
                                "validation_mean_log_density": scores[bandwidth],
                                "selected": bandwidth == best})
            density = np.exp(gaussian_log_density(grid, centers, counts, bandwidth))
            integral = float(np.trapezoid(density, grid))
            if not np.isfinite(density).all() or not 0.99999 <= integral <= 1.00001:
                raise AssertionError(f"KDE normalization failed: {group}, h={bandwidth}: {integral}")
            integrals[group][str(bandwidth)] = integral
            curve_frames.append(pd.DataFrame({"group": group, "bandwidth": bandwidth,
                                              "bmi": grid, "density": density}))
            axis.plot(grid, density, color=colors[bandwidth], linewidth=1.7,
                      label=f"KDE bandwidth {bandwidth:g}")
            if bandwidth == best:
                best_density = density
        summary_rows.append({"group": group, "n": len(full_values), "unique_bmi": len(centers),
                             "mean_bmi": float(np.mean(full_values)), "median_bmi": float(np.median(full_values)),
                             "bmi_min": float(np.min(full_values)), "bmi_max": float(np.max(full_values)),
                             "selected_bandwidth": best,
                             "selected_curve_mode": float(grid[np.argmax(best_density)]),
                             "selected_curve_integral": integrals[group][str(best)]})
        selected_densities[group] = best_density
        axis.set_title(f"Poor-mental-health response: {group} | n = {len(full_values):,}", loc="left", fontsize=11)
        axis.set_ylabel("Density per BMI unit")
        axis.grid(axis="y", alpha=0.2)
        axis.spines[["top", "right"]].set_visible(False)
        axis.legend(fontsize=8, frameon=False, loc="upper right")
    axes[-1].set_xlabel("BMI")
    axes[-1].set_xlim(max(0, bin_start - 3), bin_stop + 3)
    fig.suptitle("BMI distributions by reported poor-mental-health days", fontsize=14, y=0.99)
    fig.text(0.5, 0.012, "Unweighted, valid BMI and mental-health responses. Curves refitted on all eligible rows.\n"
             "Each group has area 1. Response groups are descriptive, not diagnoses.",
             ha="center", va="bottom", fontsize=9)
    fig.tight_layout(rect=(0, 0.06, 1, 0.97))
    fig.savefig(HERE / "figures" / "kde_bmi.png", dpi=170)
    plt.close(fig)
    pd.DataFrame(metric_rows).to_csv(T / "kde_bandwidth_metrics.csv", index=False)
    pd.DataFrame(summary_rows).to_csv(T / "kde_group_summary.csv", index=False)
    pd.concat(curve_frames, ignore_index=True).to_csv(T / "kde_curves.csv", index=False)
    overlaps = [{"group_a": a, "group_b": b, "bandwidth_a": selected[a], "bandwidth_b": selected[b],
                 "overlap_area": float(np.trapezoid(np.minimum(selected_densities[a], selected_densities[b]), grid))}
                for i, a in enumerate(GROUPS) for b in GROUPS[i + 1:]]
    pd.DataFrame(overlaps).to_csv(T / "kde_overlap.csv", index=False)
    fingerprint = lambda indices: hashlib.sha256(np.sort(np.asarray(indices, dtype="<i8")).tobytes()).hexdigest()
    json_write(T / "kde_metadata.json", {
        "method": "Gaussian kernel density estimation", "course_topic": "Module 3: density estimation",
        "created_utc": datetime.now(timezone.utc).isoformat(), "split_seed": args.seed,
        "raw_rows": len(data), "eligible_rows": len(eligible), "excluded_rows": len(data) - len(eligible),
        "missing_bmi_rows": int(data._BMI5.isna().sum()),
        "missing_mental_health_rows": int(data.MENTHLTH.isna().sum()),
        "missing_both_rows": int((data._BMI5.isna() & data.MENTHLTH.isna()).sum()),
        "train_rows": len(train), "validation_rows": len(validation),
        "split_fingerprints": {"algorithm": "SHA256 of sorted zero-based source-row indices as little-endian int64",
                               "train_sha256": fingerprint(train_indices),
                               "validation_sha256": fingerprint(validation_indices)},
        "versions": {"python": platform.python_version(), "numpy": np.__version__,
                     "pandas": pd.__version__, "scipy": scipy.__version__, "matplotlib": matplotlib.__version__},
        "groups": list(GROUPS), "bandwidths_bmi_units": list(BANDWIDTHS),
        "selected_bandwidths": selected,
        "sample_policy": "All eligible rows; repeated BMI values are represented by exact frequency weights. No respondent sampling.",
        "split_policy": "80/20 split of eligible rows, stratified by jurisdiction, fixed seed.",
        "selection_policy": "Within each response group, maximize mean validation log density among 0.5, 1 and 2 BMI units.",
        "validation_limitation": "The 20% split is used for bandwidth selection, not an untouched final test. No unbiased test-performance claim is made.",
        "plot_policy": "All three bandwidths refitted on all eligible rows within each group; histograms share 1-unit bins and each group has unit area.",
        "integration_grid": {"start": grid_start, "stop": grid_stop, "points": len(grid)},
        "density_integrals": integrals,
        "overlap_policy": "Area under the minimum of each pair of selected, full-sample KDE curves. This is descriptive shape overlap, not a statistical test or classification accuracy.",
        "scope": "Supplementary BMI shape comparison; not a test of sleep or activity effects, a causal model, or a diagnostic classifier.",
        "limitations": ["Unweighted survey respondents and nonrandom missing answers.",
                       "Gaussian kernels have unbounded support, although BMI is positive.",
                       "Bandwidth candidates are prespecified; curve peaks may change with smoothing.",
                       "Small validation-score differences do not establish meaningful group differences."],
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    })
    print(f"KDE complete: {len(eligible):,} eligible rows; validation-selected bandwidths: {selected}")


if __name__ == "__main__":
    main()
