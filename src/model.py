"""District scores, dimensionality reduction and segmentation diagnostics."""

from collections.abc import Mapping

import numpy as np
import pandas as pd
from scipy.stats import percentileofscore
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

WEIGHTS = {
    "Balanced": {"demand": 40, "readiness": 35, "whitespace": 25},
    "Retail": {"demand": 55, "readiness": 20, "whitespace": 25},
    "Telco": {"demand": 30, "readiness": 55, "whitespace": 15},
}
PILLARS = {"demand": "Market demand", "readiness": "Utility readiness", "whitespace": "Competitive whitespace"}
FEATURES = {
    "population": "Population (log)", "density_per_km2": "Population density (log)",
    "population_growth_pct": "Population change", "income_median": "Median household income",
    "expenditure_mean": "Mean household expenditure", "gini": "Income inequality (Gini)",
    "poverty": "Poverty rate", "piped_water": "Piped water access", "electricity": "Electricity access",
    "establishments_per_1000": "Establishments per 1,000 (log)",
}
LOG_FEATURES = ["population", "density_per_km2", "establishments_per_1000"]


def normalized_weights(weights: Mapping[str, float]) -> pd.Series:
    """Return weights summing to one, or fail on invalid or all-zero input."""
    if set(weights) != set(PILLARS):
        raise ValueError(f"Expected weights for {', '.join(PILLARS)}")
    values = pd.Series(weights, dtype=float).reindex(PILLARS)
    if not np.isfinite(values).all() or values.lt(0).any() or values.sum() <= 0:
        raise ValueError("Use finite, nonnegative weights and set at least one above zero.")
    return values / values.sum()


def add_pillars(frame: pd.DataFrame) -> pd.DataFrame:
    """Add score pillars using empirical mid-percentiles and absolute utility access."""
    result = frame.copy()
    demand = frame[["population", "purchasing_power_index"]].rank(pct=True) - 0.5 / len(frame)
    observed = frame["establishments_per_1000_observed"].dropna().to_numpy()
    inverse = 100 - percentileofscore(observed, frame["establishments_per_1000"], kind="mean")
    return result.assign(
        demand=100 * demand.mean(axis=1), readiness=100 - frame["infrastructure_deficit"], whitespace=inverse
    )


def rank_districts(
    frame: pd.DataFrame, weights: Mapping[str, float], *, neutral_imputed: bool = False
) -> pd.DataFrame:
    """Rank the full reference population with a deterministic alphabetical tie break."""
    mix = normalized_weights(weights)
    pillars = frame[list(PILLARS)].copy()
    if neutral_imputed:
        pillars.loc[frame["establishment_basis"].ne("Observed"), "whitespace"] = 50.0
    if pillars.isna().any().any() or not (pillars.ge(0) & pillars.le(100)).all().all():
        raise ValueError("District pillar values must be in [0, 100]")
    scored = frame.assign(whitespace=pillars["whitespace"], opportunity_score=pillars.dot(mix))
    scored = scored.sort_values(["opportunity_score", "district"], ascending=[False, True]).reset_index(drop=True)
    return scored.assign(rank=np.arange(1, len(scored) + 1))


def describe_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Report empirical distributions, valid counts and Tukey outliers."""
    columns = [*FEATURES, "sanitation", "infrastructure_deficit", "establishments_per_1000_observed"]
    numbers = frame[columns]
    summary = numbers.describe().T
    iqr = summary["75%"] - summary["25%"]
    summary["missing"] = numbers.isna().sum()
    summary["iqr_outliers"] = (numbers.lt(summary["25%"] - 1.5 * iqr)
                               | numbers.gt(summary["75%"] + 1.5 * iqr)).sum()
    return summary.rename_axis("indicator").reset_index()


def fit_segments(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Fit a four-tier portfolio segmentation and report competing model results."""
    inputs = frame[list(FEATURES)].copy()
    inputs[LOG_FEATURES] = np.log1p(inputs[LOG_FEATURES])
    scaled = StandardScaler().fit_transform(inputs)
    pca = PCA(svd_solver="full").fit(scaled)
    transformed = pca.transform(scaled)
    variance = pca.explained_variance_ratio_
    retained = int(np.searchsorted(variance.cumsum(), 0.75)) + 1
    cluster_inputs = transformed[:, :retained]
    candidates = {}
    evaluations = []
    with threadpool_limits(limits=1):
        for k in range(2, 9):
            model = KMeans(n_clusters=k, n_init=40, random_state=42).fit(cluster_inputs)
            candidates[k] = model.labels_
            evaluations.append({"k": k, "inertia": float(model.inertia_),
                                "silhouette": float(silhouette_score(cluster_inputs, model.labels_)),
                                "smallest_cluster": int(np.bincount(model.labels_).min())})
        seeds = [7, 19, 67, 101, 127]
        stability = [adjusted_rand_score(candidates[4], KMeans(n_clusters=4, n_init=20, random_state=seed)
                                         .fit_predict(cluster_inputs)) for seed in seeds]
    assignments = frame.assign(cluster=candidates[4], pc1=transformed[:, 0], pc2=transformed[:, 1])
    profiles = assignments.groupby("cluster")[["demand", "readiness"]].median()
    order = (0.65 * profiles["demand"] + 0.35 * profiles["readiness"]).sort_values(ascending=False).index
    tier_by_cluster = {cluster: position for position, cluster in enumerate(order, start=1)}
    assignments["tier"] = assignments.pop("cluster").map(tier_by_cluster)
    profiles = assignments.groupby("tier").agg(
        districts=("district", "size"), population_median=("population", "median"),
        density_median=("density_per_km2", "median"), income_median=("income_median", "median"),
        water_median=("piped_water", "median"), electricity_median=("electricity", "median"),
        establishments_median=("establishments_per_1000", "median"), demand_median=("demand", "median"),
        readiness_median=("readiness", "median"), whitespace_median=("whitespace", "median"),
    ).reset_index()
    return assignments, profiles, {
        "pca_variance": variance.tolist(), "pca_retained": retained,
        "pca_loadings": pd.DataFrame(pca.components_.T, index=list(FEATURES),
                                     columns=[f"PC{i + 1}" for i in range(len(FEATURES))]).to_dict(),
        "kmeans": evaluations, "best_silhouette_k": max(evaluations, key=lambda row: row["silhouette"])["k"],
        "stability_ari_median": float(np.median(stability)), "stability_ari_min": float(np.min(stability)),
    }
