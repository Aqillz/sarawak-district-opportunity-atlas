"""Validate boundary joins and measure global spatial autocorrelation."""

import json

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from src.transform import standardize_district, validate_roster


def prepare_boundaries(payload: dict, expected: set[str], *, historical: bool = False) -> gpd.GeoDataFrame:
    """Select Sarawak polygons and validate one geometry per expected district."""
    if historical:
        features = [item for item in payload["features"] if item["properties"]["state"] == "Sarawak"]
        name = "district"
    else:
        features = payload["features"]
        name = "name"
    frame = gpd.GeoDataFrame.from_features(features, crs="EPSG:4326")
    frame["district"] = frame[name].map(standardize_district)
    validate_roster(frame["district"], expected, "district geometry")
    if not (frame.geometry.geom_type.isin(["Polygon", "MultiPolygon"]) & frame.is_valid & ~frame.is_empty).all():
        raise ValueError("Boundary layer must contain valid, nonempty polygons")
    return frame[["district", "geometry"]].sort_values("district").reset_index(drop=True)


def web_geojson(boundaries: gpd.GeoDataFrame) -> dict:
    """Simplify display geometry with coverage-preserving topology."""
    frame = boundaries.to_crs(6933)
    simplified = frame.geometry.simplify_coverage(150) if frame.geometry.is_valid_coverage() else (
        frame.geometry.simplify(100, preserve_topology=True)
    )
    return json.loads(frame.set_geometry(simplified).to_crs(4326).to_json(drop_id=True))


def spatial_diagnostics(boundaries: gpd.GeoDataFrame, districts: pd.DataFrame) -> dict:
    """Check area agreement and test Global Moran's I on the observed utility deficit."""
    shapes = boundaries.set_index("district").loc[districts["district"]].to_crs(6933)
    area_error = np.abs(shapes.area.to_numpy() / 1e6 / districts["area_km2"].to_numpy() - 1)
    if area_error.max() > 0.08:
        raise ValueError("Current map polygon areas differ from published district areas by over 8%")
    centroids = shapes.geometry.centroid
    distances = cdist(np.column_stack([centroids.x, centroids.y]), np.column_stack([centroids.x, centroids.y]))
    np.fill_diagonal(distances, np.inf)
    return {"max_relative_area_error": float(area_error.max()),
            "moran": [moran_i(districts["infrastructure_deficit"].to_numpy(), distances, k) for k in (4, 6)]}


def moran_i(values: np.ndarray, distances: np.ndarray, k: int, permutations: int = 4999) -> dict:
    """Compute row-standardized Moran's I and a two-sided permutation p-value."""
    values = np.asarray(values, dtype=float)
    size = len(values)
    if (not np.isfinite(values).all() or not 0 < k < size or permutations < 1
            or distances.shape != (size, size)):
        raise ValueError("Invalid observations, neighbour count or permutation configuration")
    neighbors = distances.argsort(axis=1)[:, :k]
    weights = np.zeros((size, size))
    weights[np.arange(size)[:, None], neighbors] = 1
    weights = np.maximum(weights, weights.T)
    weights /= weights.sum(axis=1, keepdims=True)
    centered = values - values.mean()
    denominator = centered @ centered
    if denominator <= 0:
        raise ValueError("Moran's I requires nonconstant observations")
    statistic = centered @ weights @ centered / denominator
    rng = np.random.default_rng(42)
    samples = np.array([rng.permutation(centered) for _ in range(permutations)])
    simulated = np.einsum("ij,jk,ik->i", samples, weights, samples) / denominator
    expected = -1 / (size - 1)
    extreme = np.count_nonzero(np.abs(simulated - expected) >= abs(statistic - expected))
    return {"k": k, "n": size, "i": float(statistic), "expected": expected,
            "p_value": float((extreme + 1) / (permutations + 1)), "permutations": permutations}
