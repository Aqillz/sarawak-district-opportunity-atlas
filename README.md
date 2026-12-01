# Sarawak District Opportunity Atlas

**Geospatial market and infrastructure gap analysis for 45 administrative districts across 12 divisions.**

[Open the live dashboard](https://sarawak-district-opportunity-atlas.streamlit.app/)

An interactive Streamlit dashboard for retail expansion teams, telecommunications planners and public agencies. It combines district demand, basic utility access and a business establishment proxy into a transparent screening index.

![Animated Streamlit map preview showing opportunity scores, economic tiers and utility deficits](assets/atlas-preview.gif)

*Preview uses the bundled DOSM map. The dashboard loads the current 45-district hosted layer when available.*

## What the data shows

| Finding | Implication |
| --- | --- |
| **Samarahan (85.5) and Subis (83.7)** lead the balanced ranking. Both also rank first and second in the retail and telco presets. | Prioritize these for site-level screening. Bau is third under balanced weights and fourth in retail mode. District-level establishment density is an all-sector proxy. |
| **Bukit Mabong (60.4 pp), Pantu (37.6 pp), Selangau (36.4 pp) and Song (35.2 pp)** have the largest mean utility shortfalls. | Start by validating water service gaps in all four. In Bukit Mabong and Song, confirm electricity access and service continuity as well. |
| Utility deficits exhibit **positive spatial autocorrelation** (Global Moran’s I = 0.214, permutation p = 0.0104). | Compare programs across neighbouring districts for potential coordination. The global statistic tests overall similarity and gives no district-specific significance. |
| Three principal components explain **76.4%** of variance. The four-tier model has a silhouette of **0.303**, compared with **0.408** for two clusters. | Four tiers are a planning convention used to obtain more actionable profiles. The separation statistic favours two groups. |

[Read the analytical brief and methodology](reports/analysis.md) · [Download the baseline district data](data/processed/districts.csv) · [Review ranking sensitivity](data/processed/rank_sensitivity.csv)

## Dashboard

- **Geospatial explorer** switches between opportunity scores, economic tiers and utility deficits. District hover cards show population, household income and utility access.
- **Industry simulator** offers balanced, retail, telco and custom weights. The top ten update immediately, and the CSV includes all 45 ranks, the applied weights and establishment data provenance.
- **District comparison** compares any two districts against the median Sarawak district. A companion table identifies official state benchmarks where available. Cluster profiles, PCA, silhouette, inertia and Moran’s I are available in the same view.

## Run locally

Use Python 3.12 from the repository root. The processed snapshot is included, so the dashboard can start without running the pipeline first.

```bash
python -m venv .venv
# Activate .venv for your shell before installing.
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Rebuild from the official source endpoints and run the checks.

```bash
python -m src.pipeline
python -m unittest discover -s tests -v
```

Use `python -m src.pipeline --refresh` to re-download sources. The analysis uses explicit reference years. The diagnostics record source URLs and SHA-256 hashes. Downloads are cached locally and the pipeline checks district coverage, geometry validity, area agreement and reconciliation to the reported establishment total.

## Data and scoring

The balanced score is **40% market demand + 35% utility readiness + 25% competitive whitespace**. Demand combines population and a density-adjusted purchasing power index. Readiness averages household piped water and electricity access. Whitespace is the inverse percentile of 2023 all-sector establishments per 1,000 residents. Eight boundary-change districts use flagged median estimates for that input. Results support further investigation and depend on indicator selection and weights.

| Input | Reference period and scope | Source |
| --- | --- | --- |
| Population and one-year change | 2025 population and 2025–26 change on the 45-district roster. 2023 population denominates the historical establishment rate. | [OpenDOSM district population](https://open.dosm.gov.my/data-catalogue/population_district?state=sarawak) |
| Income, expenditure, inequality and poverty | 2024 household survey estimates. | [OpenDOSM districts](https://open.dosm.gov.my/data-catalogue/hies_district) · [OpenDOSM states](https://open.dosm.gov.my/data-catalogue/hies_state) |
| Utility access | 2024 household access to piped water and electricity. Sanitation is retained for audit, with five missing values. | [OpenDOSM basic amenities](https://open.dosm.gov.my/data-catalogue/hh_access_amenities) |
| Commercial activity proxy | 2023 active establishments, all sectors, on the historical 40-district footprint. | [DOSM district GDP, Table 80, PDF pp. 609–610](https://storage.dosm.gov.my/gdp/gdp_district_2020.pdf#page=609) |
| Area and district roster | Official Sarawak district land areas and division assignments. | [Sarawak Facts & Figures 2025, PDF pp. 16 and 20](https://premierdept.sarawak.gov.my/web/attachment/show/?docid=SVpDQmQwQ0lneWZsc2Y0ZFpPNmtiUT09OjqGXKPFbeEJLPt-dDPv0b2T#page=20) |
| Commercial land and internet context | Commercial title area is published by division (December 2021). Household internet access is published at state and urban/rural level (2025). | [Sarawak Data land titles](https://data.sarawak.gov.my/home/data/resource_data_explorer/010fc6e7-8d8c-4ee4-86ff-e2cfc56902fb/) · [OpenDOSM household internet](https://open.dosm.gov.my/data-catalogue/hh_access_internet) |
| District geometry | The 45-polygon hosted map was checked against the official area roster. The bundled DOSM fallback includes 37 comparable polygons and three historical parent footprints. | [Current hosted layer](https://www.arcgis.com/home/item.html?id=bf7e3dfc688b4ff9bbec1bf729bf77d7) · [DOSM fallback geometry](https://github.com/dosm-malaysia/data-open/tree/main/datasets/geodata) |

The OpenDOSM catalogue tables use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Bundled DOSM polygons were simplified under the [DOSM Open Data License](https://github.com/dosm-malaysia/data-open/blob/main/LICENSE.md). Data and information are subject to the Sarawak Government Open Data Terms of Use. [Sarawak Government Open Data Terms of Use](https://data.sarawak.gov.my/home/article/view/20)

## Repository and deployment

[Download the pipeline diagram (SVG)](assets/data-pipeline.svg)

```text
app.py                     Streamlit entry point
src/sources.py             Source registry, fetching and hashing
src/transform.py           Boundary crosswalk, validation and feature engineering
src/model.py               Score, PCA and K-means
src/spatial.py             Geometry verification and Moran’s I
src/pipeline.py            Reproducible data build
src/dashboard.py           Map and chart definitions
data/processed/            Dashboard snapshot, sensitivity and diagnostics
reports/analysis.md        Findings, formulas and interpretation
tests/                     Snapshot and app checks
```

For Streamlit Community Cloud, connect the public GitHub repository, select its default branch, set the entry point to `app.py` and use Python 3.12. The app uses the bundled snapshot and requires no secrets. [Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)

The included `Dockerfile` also supports Hugging Face Spaces. Choose the Docker SDK and set `sdk: docker` and `app_port: 7860` in the Space README’s YAML metadata. [Hugging Face Docker Spaces guide](https://huggingface.co/docs/hub/en/spaces-sdks-docker)
