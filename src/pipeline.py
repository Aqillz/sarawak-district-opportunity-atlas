"""Rebuild the dashboard snapshot from official sources and publish audit diagnostics."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from src.model import WEIGHTS, add_pillars, describe_features, fit_segments, rank_districts
from src.sources import fetch_inputs
from src.spatial import prepare_boundaries, spatial_diagnostics, web_geojson
from src.transform import (DISTRICT_DIVISION, HIES_YEAR, HISTORICAL_DISTRICTS, POPULATION_YEAR, build_district_table,
                           division_land_titles, sarawak_year)

ROOT = Path(__file__).resolve().parents[1]


def build_snapshot(raw: Path, output: Path, refresh: bool = False) -> None:
    """Validate source joins before replacing any existing processed outputs."""
    sources = fetch_inputs(raw, refresh)
    frame = add_pillars(build_district_table(raw))
    current = prepare_boundaries(json.loads((raw / "sarawak_boundaries.geojson").read_bytes()), set(DISTRICT_DIVISION))
    historical = prepare_boundaries(json.loads((raw / "boundaries.geojson").read_bytes()), HISTORICAL_DISTRICTS,
                                    historical=True)
    diagnostics = spatial_diagnostics(current, frame)
    segments, profiles, model = fit_segments(frame)
    ranked = rank_districts(segments, WEIGHTS["Balanced"])
    sensitivity = ranked.set_index("district")[["rank", "opportunity_score"]].rename(
        columns={"rank": "balanced_rank", "opportunity_score": "balanced_score"})
    for name in ("Retail", "Telco"):
        scenario = rank_districts(segments, WEIGHTS[name]).set_index("district")
        sensitivity[f"{name.lower()}_rank"] = scenario["rank"]
    neutral = rank_districts(segments, WEIGHTS["Balanced"], neutral_imputed=True).set_index("district")
    sensitivity["neutral_imputed_rank"] = neutral["rank"]
    sensitivity["neutral_rank_change"] = sensitivity["balanced_rank"] - sensitivity["neutral_imputed_rank"]
    for percentile in (25, 75):
        stressed = segments.copy()
        stressed.loc[stressed["establishment_basis"].ne("Observed"), "whitespace"] = percentile
        sensitivity[f"imputed_whitespace_{percentile}_rank"] = rank_districts(stressed, WEIGHTS["Balanced"]).set_index(
            "district")["rank"]

    state = sarawak_year(raw / "hies_state.csv", HIES_YEAR).iloc[0]
    state_utilities = sarawak_year(raw / "amenities.csv", HIES_YEAR).query("district == 'All Districts'").iloc[0]
    internet = sarawak_year(raw / "ict.csv", POPULATION_YEAR).set_index("strata")["proportion"].to_dict()
    metadata = {
        "analysis_year": HIES_YEAR, "population_year": POPULATION_YEAR, "district_count": len(frame),
        "division_count": int(frame["division"].nunique()), "population": int(frame["population"].sum()),
        "historical_polygons": len(historical), "current_polygons": len(current),
        "establishment_basis_counts": frame["establishment_basis"].value_counts().to_dict(),
        "missing_sanitation": int(frame["sanitation"].isna().sum()),
        "state_benchmarks": {"income_median": int(state["income_median"]), "poverty": float(state["poverty"]),
                             "piped_water": float(state_utilities["piped_water"]),
                             "electricity": float(state_utilities["electricity"])},
        "state_internet_by_strata_2025": internet, "sources": sources, **diagnostics, **model,
    }
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as directory:
        staging = Path(directory)
        for name, table in {
            "districts.csv": ranked, "cluster_profiles.csv": profiles, "feature_summary.csv": describe_features(frame),
            "rank_sensitivity.csv": sensitivity.reset_index(), "division_land_titles.csv": division_land_titles(raw, frame),
        }.items():
            table.to_csv(staging / name, index=False, float_format="%.10g")
        for name, payload in {"diagnostics.json": metadata, "boundaries_dosm.geojson": web_geojson(historical),
                              "boundaries_current.geojson": web_geojson(current)}.items():
            (staging / name).write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                                        encoding="utf-8")
        for file in staging.iterdir():
            file.replace(output / file.name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Re-download the pinned-vintage source inputs")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed")
    arguments = parser.parse_args()
    try:
        build_snapshot(arguments.raw_dir, arguments.output_dir, arguments.refresh)
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        parser.exit(1, f"Build failed: {error}\n")
    print(f"District snapshot written to {arguments.output_dir}")


if __name__ == "__main__":
    main()
