"""Fit sparse SVD on survey predictors and evaluate compression on held-out rows.

The mental-health response is never an input. These components describe the
encoded predictors; they are not a prediction model or a health score.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import platform
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits

from common import HERE, T, json_write

NUMERIC = ["SLEPTIM1", "_BMI5"]
CATEGORICAL = ["_AGEG5YR", "SEXVAR", "INCOME3", "EDUCA", "EXERANY2", "_SMOKER3"]
PREDICTORS = NUMERIC + CATEGORICAL
THRESHOLD = 0.90


def category_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Treat survey codes as categories, never as numeric distances."""
    return pd.DataFrame({
        name: frame[name].map(lambda x: "Missing" if pd.isna(x) else str(int(x)))
        for name in CATEGORICAL
    }, index=frame.index)


@dataclass
class PredictorPreprocessor:
    """Fit all data-dependent parameters on training rows only."""
    bmi_median: float | None = None
    scaler: StandardScaler | None = None
    encoder: OneHotEncoder | None = None

    def numeric_values(self, frame: pd.DataFrame) -> np.ndarray:
        if frame.SLEPTIM1.isna().any():
            raise ValueError("Exclude missing sleep before fitting or transforming SVD inputs.")
        values = frame[NUMERIC].to_numpy(dtype=float, copy=True)
        values[np.isnan(values[:, 1]), 1] = self.bmi_median
        if not np.isfinite(values).all():
            raise ValueError("Numeric predictors must be finite after training-median imputation.")
        return values

    def fit(self, training: pd.DataFrame) -> "PredictorPreprocessor":
        self.bmi_median = float(training._BMI5.median())
        if not np.isfinite(self.bmi_median):
            raise ValueError("Training BMI has no valid values.")
        self.scaler = StandardScaler().fit(self.numeric_values(training))
        # Include a Missing category even when a field has no missing training values.
        # Other levels come only from training; unknown holdout levels use all-zero coding.
        cats = category_frame(training)
        levels = [sorted(set(cats[name]) | {"Missing"}) for name in CATEGORICAL]
        self.encoder = OneHotEncoder(categories=levels, handle_unknown="ignore", sparse_output=True)
        self.encoder.fit(cats)
        return self

    def transform(self, frame: pd.DataFrame, numeric_weight: float = 1.0) -> sparse.csr_matrix:
        if self.scaler is None or self.encoder is None:
            raise ValueError("Fit preprocessing before transform.")
        numbers = self.scaler.transform(self.numeric_values(frame)) * numeric_weight
        bmi_missing = frame._BMI5.isna().to_numpy(dtype=float)[:, None]
        categories = self.encoder.transform(category_frame(frame))
        matrix = sparse.hstack([sparse.csr_matrix(numbers), sparse.csr_matrix(bmi_missing), categories], format="csr")
        if not np.isfinite(matrix.data).all():
            raise ValueError("Nonfinite values in encoded matrix.")
        return matrix

    def feature_names(self) -> list[str]:
        if self.encoder is None:
            raise ValueError("Fit preprocessing first.")
        return ["SLEPTIM1_scaled", "_BMI5_scaled", "_BMI5_missing"] + self.encoder.get_feature_names_out(CATEGORICAL).tolist()


def projection_metrics(matrix: sparse.csr_matrix, components: np.ndarray) -> dict[str, np.ndarray]:
    """Evaluate all nested ranks without creating a full dense reconstruction.

    For orthonormal component rows, residual squared Frobenius norm is
    ||X||^2 - ||XV.T||^2. Centered variance and uncentered energy are separate.
    """
    if matrix.shape[0] == 0:
        raise ValueError("Cannot evaluate an empty sample.")
    if not np.allclose(components @ components.T, np.eye(len(components)), atol=1e-8):
        raise ValueError("The reconstruction identity requires orthonormal components.")
    total_energy = float(np.dot(matrix.data, matrix.data))
    column_means = np.asarray(matrix.mean(axis=0)).ravel()
    total_variance = total_energy / matrix.shape[0] - float(column_means @ column_means)
    score_sum = np.zeros(len(components))
    score_squares = np.zeros(len(components))
    for start in range(0, matrix.shape[0], 20000):
        scores = np.asarray(matrix[start:start + 20000] @ components.T)
        score_sum += scores.sum(axis=0)
        score_squares += np.square(scores).sum(axis=0)
    score_variance = np.maximum(score_squares / matrix.shape[0] - np.square(score_sum / matrix.shape[0]), 0)
    variance = np.cumsum(score_variance) / total_variance
    energy = np.cumsum(score_squares) / total_energy
    if np.any(energy > 1 + 1e-8) or np.any(variance > 1 + 1e-8):
        raise ValueError("Projection retains more than the original variance or energy.")
    return {
        "cumulative_variance": np.clip(variance, 0, 1),
        "energy_retained": np.clip(energy, 0, 1),
        "relative_error": np.sqrt(np.maximum(1 - energy, 0)),
    }


def fit_svd(training: sparse.csr_matrix, holdout: sparse.csr_matrix, seed: int) -> tuple[TruncatedSVD, pd.DataFrame, int]:
    # All encoded dimensions are candidates. This also confirms that the threshold
    # is attainable instead of silently choosing an arbitrary rank cap.
    maximum = min(training.shape)
    model = TruncatedSVD(n_components=maximum, algorithm="randomized", n_iter=7, random_state=seed)
    model.fit(training)
    train_metrics = projection_metrics(training, model.components_)
    holdout_metrics = projection_metrics(holdout, model.components_)
    if not np.allclose(train_metrics["cumulative_variance"], np.cumsum(model.explained_variance_ratio_), atol=1e-8):
        raise ValueError("Independent variance calculation disagrees with scikit-learn.")
    result = pd.DataFrame({"components": np.arange(1, maximum + 1),
                           "singular_value": model.singular_values_})
    for prefix, values in [("train", train_metrics), ("holdout", holdout_metrics)]:
        for key, value in values.items():
            result[f"{prefix}_{key}"] = value
    reaches = np.flatnonzero(result.train_cumulative_variance.to_numpy() >= THRESHOLD)
    selected = int(reaches[0] + 1) if len(reaches) else maximum
    return model, result, selected


def sensitivity_row(scenario: str, seed: int, weight: float, training: sparse.csr_matrix,
                    holdout: sparse.csr_matrix, model: TruncatedSVD, selected: int,
                    evaluation_sample: str) -> dict:
    train = projection_metrics(training, model.components_)
    test = projection_metrics(holdout, model.components_)
    i = selected - 1
    return {
        "scenario": scenario, "seed": seed, "numeric_weight": weight,
        "n_train": training.shape[0], "n_eval": holdout.shape[0],
        "evaluation_sample": evaluation_sample, "encoded_features": training.shape[1],
        "selected_components": selected,
        "train_cumulative_variance": train["cumulative_variance"][i],
        "holdout_cumulative_variance": test["cumulative_variance"][i],
        "train_relative_error": train["relative_error"][i],
        "holdout_relative_error": test["relative_error"][i],
    }


def plot_results(metrics: pd.DataFrame, selected: int, loadings: pd.DataFrame) -> None:
    destination = HERE / "figures"
    destination.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 10})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.1), constrained_layout=True)
    for prefix, label in [("train", "Training"), ("holdout", "Holdout")]:
        axes[0].plot(metrics.components, 100 * metrics[f"{prefix}_cumulative_variance"], label=label)
        axes[1].plot(metrics.components, metrics[f"{prefix}_relative_error"], label=label)
    axes[0].axhline(90, color="gray", ls="--", lw=1)
    axes[0].set(xlabel="Components retained", ylabel="Cumulative projected variance (%)",
                title="90% rule uses training data")
    axes[1].set(xlabel="Components retained", ylabel="Relative Frobenius reconstruction error",
                title="Error in the encoded predictor matrix")
    for ax in axes:
        ax.axvline(selected, color="#ba5527", ls=":", label=f"Selected: {selected}")
        ax.grid(alpha=.2)
        ax.legend(fontsize=8)
    fig.savefig(destination / "svd_evaluation.png", dpi=160)
    plt.close(fig)
    fig, axes = plt.subplots(3, 1, figsize=(7, 6.5), sharex=True, constrained_layout=True)
    for component, ax in enumerate(axes, 1):
        top = loadings.loc[loadings.component.eq(component)].sort_values("rank_abs").head(5).sort_values("loading")
        ax.barh(top.feature, top.loading, color=["#257489" if value >= 0 else "#ba5527" for value in top.loading])
        ax.axvline(0, color="gray", lw=.8)
        ax.set_title(f"SVD component {component}", loc="left", fontsize=11)
        ax.tick_params(axis="y", labelsize=10)
    fig.suptitle("Largest loadings: encoded predictors", fontsize=12)
    fig.supxlabel("Loading (sign is arbitrary)", fontsize=10)
    fig.savefig(destination / "svd_loadings.png", dpi=160)
    plt.close(fig)


def main() -> None:
    from mining_common import load_clean_data, split_rows
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=6220)
    args = parser.parse_args()
    started = time.perf_counter()
    data = load_clean_data()
    eligible = data.loc[data.SLEPTIM1.notna()].copy()
    train_ids, holdout_ids = split_rows(eligible, seed=args.seed)
    training, holdout = eligible.loc[train_ids], eligible.loc[holdout_ids]
    assert set(train_ids).isdisjoint(set(holdout_ids))
    assert len(training) + len(holdout) == len(eligible)
    preprocessor = PredictorPreprocessor().fit(training)
    x_train, x_holdout = preprocessor.transform(training), preprocessor.transform(holdout)
    with threadpool_limits(limits=1):
        model, metrics, selected = fit_svd(x_train, x_holdout, args.seed)
        sensitivity = [sensitivity_row("baseline", args.seed, 1, x_train, x_holdout, model, selected, "all eligible holdout")]
        alternate, _, alternate_k = fit_svd(x_train, x_holdout, args.seed + 1)
        sensitivity.append(sensitivity_row("alternate_seed", args.seed + 1, 1, x_train, x_holdout, alternate, alternate_k, "all eligible holdout"))
        # Compare retained subspaces, rather than sign-sensitive component names.
        projector_distance = float(np.linalg.norm(model.components_[:selected].T @ model.components_[:selected] - alternate.components_[:selected].T @ alternate.components_[:selected], ord="fro"))
        del alternate
        scaled_train, scaled_holdout = preprocessor.transform(training, .5), preprocessor.transform(holdout, .5)
        scaled_model, _, scaled_k = fit_svd(scaled_train, scaled_holdout, args.seed)
        sensitivity.append(sensitivity_row("half_numeric_weight", args.seed, .5, scaled_train, scaled_holdout, scaled_model, scaled_k, "all eligible holdout"))
        del scaled_model, scaled_train, scaled_holdout
        complete_train = training[PREDICTORS].notna().all(axis=1).to_numpy()
        complete_holdout = holdout[PREDICTORS].notna().all(axis=1).to_numpy()
        xc_train, xc_holdout = x_train[complete_train], x_holdout[complete_holdout]
        # Freeze baseline preprocessing so both models are evaluated on the same
        # complete holdout rows, in exactly the same feature space.
        sensitivity.append(sensitivity_row("baseline_complete_holdout", args.seed, 1, x_train, xc_holdout, model, selected, "complete-predictor holdout"))
        complete_model, _, complete_k = fit_svd(xc_train, xc_holdout, args.seed)
        sensitivity.append(sensitivity_row("complete_training_complete_holdout", args.seed, 1, xc_train, xc_holdout, complete_model, complete_k, "complete-predictor holdout"))
        # A direct small-matrix reconstruction checks the low-memory identity.
        small = x_holdout[:200].toarray()
        directions = model.components_[:selected]
        explicit_error = float(np.linalg.norm(small - (small @ directions.T) @ directions) / np.linalg.norm(small))
        identity_error = float(projection_metrics(x_holdout[:200], directions)["relative_error"][-1])
        if not np.isclose(explicit_error, identity_error, atol=1e-9):
            raise ValueError("Explicit reconstruction does not match projection identity.")
    names = preprocessor.feature_names()
    loading_rows = []
    for number, values in enumerate(model.components_, 1):
        rank = np.argsort(np.argsort(-np.abs(values))) + 1
        loading_rows.extend({"component": number, "feature": name, "loading": float(value),
                             "absolute_loading": float(abs(value)), "rank_abs": int(r)}
                            for name, value, r in zip(names, values, rank))
    loadings = pd.DataFrame(loading_rows)
    prep_rows = []
    for name in PREDICTORS:
        numeric_index = NUMERIC.index(name) if name in NUMERIC else None
        prep_rows.append({
            "variable": name, "role": "numeric" if numeric_index is not None else "categorical",
            "train_median": preprocessor.bmi_median if name == "_BMI5" else np.nan,
            "train_mean": preprocessor.scaler.mean_[numeric_index] if numeric_index is not None else np.nan,
            "train_scale": preprocessor.scaler.scale_[numeric_index] if numeric_index is not None else np.nan,
            "train_missing_n": int(training[name].isna().sum()),
            "holdout_missing_n": int(holdout[name].isna().sum()),
            "handling": "training median plus missing indicator" if name == "_BMI5" else "exclude missing sleep; standardize" if name == "SLEPTIM1" else "one-hot; separate Missing category",
        })
    coverage = eligible.groupby("_STATE").size().rename("eligible_n").to_frame()
    coverage["train_n"] = training.groupby("_STATE").size()
    coverage["holdout_n"] = holdout.groupby("_STATE").size()
    coverage["holdout_fraction"] = coverage.holdout_n / coverage.eligible_n
    chosen = metrics.iloc[selected - 1]
    metadata = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "method": "Sparse TruncatedSVD; randomized solver; uncentered encoded matrix",
        "course_topic": "Module 4: dimensionality reduction",
        "seed": args.seed, "total_rows": len(data), "eligible_rows": len(eligible),
        "python_version": platform.python_version(),
        "package_versions": {name: version(name) for name in ["numpy", "pandas", "scipy", "scikit-learn"]},
        "split_fingerprints": {
            "training_source_rows_sha256": hashlib.sha256(np.sort(train_ids).astype("<i8").tobytes()).hexdigest(),
            "holdout_source_rows_sha256": hashlib.sha256(np.sort(holdout_ids).astype("<i8").tobytes()).hexdigest(),
            "definition": "Sorted zero-based source-row labels stored as little-endian signed int64 before hashing; labels are not exported.",
        },
        "excluded_missing_sleep": int(data.SLEPTIM1.isna().sum()),
        "train_rows": len(training), "holdout_rows": len(holdout),
        "input_fields": PREDICTORS, "excluded_outcome_fields": ["MENTHLTH", "all outcome-derived fields"],
        "split": "80/20 random split stratified by _STATE among valid-sleep rows; not a new population sample",
        "encoded_features": len(names), "selected_components": selected,
        "variance_threshold": THRESHOLD, "threshold_met": bool(chosen.train_cumulative_variance >= THRESHOLD),
        "selected_train_variance": float(chosen.train_cumulative_variance),
        "selected_holdout_variance": float(chosen.holdout_cumulative_variance),
        "selected_train_relative_error": float(chosen.train_relative_error),
        "selected_holdout_relative_error": float(chosen.holdout_relative_error),
        "selected_train_energy": float(chosen.train_energy_retained),
        "selected_holdout_energy": float(chosen.holdout_energy_retained),
        "reduction_pct": float(100 * (1 - selected / len(names))),
        "encoded_matrix_note": f"The {len(names)} columns in this run are encoded predictors, not {len(names)} original survey fields. Full one-hot groups have linear dependencies, and unobserved Missing columns may be all zero.",
        "numerical_rank": int(np.sum(model.singular_values_ > max(x_train.shape) * np.finfo(float).eps * model.singular_values_[0])),
        "selected_cutoff_relative_singular_gap": float((model.singular_values_[selected - 1] - model.singular_values_[selected]) / model.singular_values_[selected - 1]) if selected < len(names) else None,
        "train_csr_bytes": int(x_train.data.nbytes + x_train.indices.nbytes + x_train.indptr.nbytes),
        "train_dense_selected_scores_bytes": int(x_train.shape[0] * selected * np.dtype(float).itemsize),
        "storage_note": "Fewer columns do not guarantee lower storage than the original sparse matrix: selected scores are dense. Respondent-level scores are not exported.",
        "variance_definition": "Sum of centered projected-column variances / sum of original encoded-column variances, separately within each sample; not variance of MENTHLTH.",
        "energy_definition": "Squared projected Frobenius norm / squared original Frobenius norm. Relative error = sqrt(1 - energy retained). This differs from centered variance.",
        "preprocessing": "Fit BMI median, numeric means/scales, and categorical levels on training only. Standardize sleep/BMI; leave binary indicators unscaled. No full matrix centering. Unknown holdout levels encode as all zeros.",
        "bmi_train_median": preprocessor.bmi_median,
        "complete_train_rows": int(complete_train.sum()), "complete_holdout_rows": int(complete_holdout.sum()),
        "sensitivity_notes": [
            "The seed check uses the same split and preprocessing, changing only randomized SVD seed.",
            "Half numeric weight changes the feature-space metric; its variance/error percentages are not directly comparable measures of a single unchanged target.",
            "The missingness comparison evaluates both fits on the identical complete-predictor holdout subset, with baseline training preprocessing frozen. Complete-case selection may change respondent composition.",
            "Full feature-dimension candidates are fitted, so alternate solver seeds should give nearly identical retained subspaces away from tied singular values. This does not test sampling stability.",
        ],
        "alternate_seed_projector_distance": projector_distance,
        "orthogonality_max_absolute_error": float(np.max(np.abs(model.components_ @ model.components_.T - np.eye(len(names))))),
        "explicit_reconstruction_error": explicit_error,
        "projection_identity_error": identity_error,
        "train_sparse_density": float(x_train.nnz / np.prod(x_train.shape)),
        "elapsed_seconds": time.perf_counter() - started,
        "limitations": "Unweighted respondents; linear representation depends on coding and scaling. Component signs are arbitrary. Variance retention is not evidence of causal effects, clinical groups, or outcome prediction.",
        "documentation": ["https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.TruncatedSVD.html", "https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.OneHotEncoder.html"],
    }
    T.mkdir(exist_ok=True)
    metrics.to_csv(T / "svd_dimension_metrics.csv", index=False)
    loadings.to_csv(T / "svd_loadings.csv", index=False)
    pd.DataFrame(prep_rows).to_csv(T / "svd_preprocessing.csv", index=False)
    coverage.rename_axis("state_fips").to_csv(T / "svd_split_coverage.csv")
    pd.DataFrame(sensitivity).to_csv(T / "svd_sensitivity.csv", index=False)
    json_write(T / "svd_metadata.json", metadata)
    plot_results(metrics, selected, loadings)
    print(json.dumps({key: metadata[key] for key in ["eligible_rows", "encoded_features", "selected_components", "selected_train_variance", "selected_holdout_variance", "selected_holdout_relative_error", "elapsed_seconds"]}, indent=2))


if __name__ == "__main__":
    main()
