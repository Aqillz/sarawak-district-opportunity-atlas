"""Guard against geography mismatches, ranking errors and dashboard regressions."""

import json
import unittest
from pathlib import Path
from urllib.error import URLError
from unittest.mock import patch

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

from src.model import WEIGHTS, normalized_weights, rank_districts
from src.spatial import prepare_boundaries
from src.transform import (CHANGED_DISTRICTS, DISTRICT_DIVISION, HISTORICAL_DISTRICTS,
                           impute_division_medians, standardize_district)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/processed"


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.districts = pd.read_csv(DATA / "districts.csv")
        cls.metadata = json.loads((DATA / "diagnostics.json").read_bytes())

    def test_aliases_do_not_merge_split_districts(self):
        self.assertEqual(standardize_district(" Daerah Kota Samarahan "), "Samarahan")
        self.assertEqual(standardize_district("LUBUK-ANTU"), "Lubok Antu")
        self.assertEqual(standardize_district("Meradong"), "Maradong")
        self.assertEqual(standardize_district("Gedong"), "Gedong")
        with self.assertRaises(ValueError):
            standardize_district("Sarawak")

    def test_coverage_and_proxy_provenance(self):
        self.assertEqual(len(self.districts), 45)
        self.assertEqual(set(self.districts.district), set(DISTRICT_DIVISION))
        self.assertFalse(self.districts.district.duplicated().any())
        self.assertEqual(self.districts.division.nunique(), 12)
        self.assertEqual(set(self.districts.loc[self.districts.establishment_basis.ne("Observed"), "district"]),
                         CHANGED_DISTRICTS)
        self.assertEqual(self.districts.sanitation.isna().sum(), 5)
        np.testing.assert_allclose(self.districts.infrastructure_deficit,
                                   100 - self.districts[["piped_water", "electricity"]].mean(axis=1))

    def test_imputation_uses_observed_peers_only(self):
        values = pd.Series([10.0, 30.0, np.nan, 90.0, np.nan], dtype=float)
        imputed, basis = impute_division_medians(values, pd.Series(["A", "A", "A", "B", "B"]))
        self.assertEqual(imputed.tolist(), [10.0, 30.0, 20.0, 90.0, 30.0])
        self.assertEqual(basis.iloc[[2, 4]].tolist(), ["Division median", "Sarawak district median"])

    def test_weight_math_and_neutral_proxy(self):
        expected = self.districts.demand * .4 + self.districts.readiness * .35 + self.districts.whitespace * .25
        np.testing.assert_allclose(expected, self.districts.opportunity_score)
        for weights in WEIGHTS.values():
            ranked = rank_districts(self.districts, weights)
            self.assertEqual(list(ranked.district.head(2)), ["Samarahan", "Subis"])
            self.assertEqual(ranked["rank"].tolist(), list(range(1, 46)))
            self.assertTrue(ranked.opportunity_score.between(0, 100).all())
        ranked = rank_districts(self.districts, WEIGHTS["Balanced"], neutral_imputed=True)
        self.assertTrue(ranked.loc[ranked.establishment_basis.ne("Observed"), "whitespace"].eq(50).all())
        with self.assertRaises(ValueError):
            normalized_weights(dict.fromkeys(WEIGHTS["Balanced"], 0))

    def test_published_geometries_and_diagnostics(self):
        payload = json.loads((DATA / "boundaries_dosm.geojson").read_bytes())
        self.assertEqual({feature["properties"]["district"] for feature in payload["features"]}, HISTORICAL_DISTRICTS)
        raw = ROOT / "data/raw/sarawak_boundaries.geojson"
        if raw.exists():
            geometry = prepare_boundaries(json.loads(raw.read_bytes()), set(DISTRICT_DIVISION))
            self.assertEqual(len(geometry), 45)
        self.assertEqual(self.metadata["pca_retained"], 3)
        self.assertEqual(self.metadata["best_silhouette_k"], 2)
        self.assertEqual(set(self.districts.tier), {1, 2, 3, 4})
        self.assertTrue(all(row["n"] == 45 and 0 <= row["p_value"] <= 1 for row in self.metadata["moran"]))


class DashboardTests(unittest.TestCase):
    def test_all_pages_and_custom_weight_validation(self):
        with patch("urllib.request.urlopen", side_effect=URLError("offline test")):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
            self.assertFalse(app.exception)
            app.radio(key="map_layer").set_value("Economic tier").run()
            self.assertFalse(app.exception)
            app.radio(key="page").set_value("Industry simulator").run()
            self.assertFalse(app.exception)
            app.selectbox[0].set_value("Custom").run()
            for weight in WEIGHTS["Balanced"]:
                app.slider(key=f"weight_{weight}").set_value(0)
            app.run()
            self.assertTrue(app.warning)
            app.slider(key="weight_readiness").set_value(100).run()
            self.assertFalse(app.exception)
            self.assertEqual([metric.value for metric in app.metric], ["0.0%", "100.0%", "0.0%"])
            app.radio(key="page").set_value("District comparison").run()
            self.assertFalse(app.exception)
            app.selectbox[0].set_value("Bukit Mabong").run()
            self.assertIn("Bukit Mabong", app.dataframe[0].value.columns)
            self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
