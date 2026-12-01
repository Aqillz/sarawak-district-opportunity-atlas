# Sarawak district opportunity and infrastructure gaps

## Decision brief

The balanced screening model ranks **Samarahan, Subis and Bau** highest among 45 districts. Samarahan combines a 2025 population of 136,500, median monthly household income of RM6,785 and estimated household access of 100% to both measured utilities. Subis ranks second despite lower estimated piped water access (90.6%). Bau combines 54,100 residents with estimated piped water access of 94.5% and electricity access of 100%. These three districts have observed historical establishment rates. Survey estimates of 100% are subject to sampling and rounding.

| Balanced rank | District | Score / 100 | Retail rank | Telco rank | Establishments input |
| ---: | --- | ---: | ---: | ---: | --- |
| 1 | Samarahan | 85.5 | 1 | 1 | Observed |
| 2 | Subis | 83.7 | 2 | 2 | Observed |
| 3 | Bau | 78.5 | 4 | 3 | Observed |
| 4 | Serian | 78.3 | 3 | 7 | Sarawak district median |
| 5 | Sri Aman | 78.1 | 5 | 5 | Sarawak district median |
| 6 | Asajaya | 77.5 | 7 | 4 | Observed |
| 7 | Siburan | 76.5 | 9 | 9 | Sarawak district median |
| 8 | Mukah | 76.1 | 11 | 11 | Observed |
| 9 | Dalat | 75.5 | 13 | 13 | Observed |
| 10 | Kuching | 74.8 | 6 | 6 | Observed |

- **Retail.** Compare store catchments, direct competitors and stock replenishment routes in Samarahan, Subis and Bau. Replacing imputed whitespace with 25 versus 75 moves Serian from 12th to second and Sri Aman from 13th to third in the balanced ranking. Samarahan remains first. Subis ranges from second to fourth. The bounds are stress scenarios, with all imputed rates stressed together.
- **Telecommunications.** Use the telco preset as an initial basic utility screen. Assess existing network footprint, fibre routes, backhaul and subscriber demand before making rollout choices. 2025 household internet access was 99.5% in urban Sarawak and 81.1% in rural Sarawak, an 18.4 pp difference. This observed state-level split does not enter district scores. [OpenDOSM household internet access](https://open.dosm.gov.my/data-catalogue/hh_access_internet)
- **Public infrastructure.** Bukit Mabong has the largest measured combined shortfall (60.4 pp, 25.0% piped water and 54.2% electricity access). Pantu is next (37.6 pp) with piped water access at 24.8%. Selangau (36.4 pp) and Song (35.2 pp) follow. Use service asset inventories and settlement-level records to estimate households affected, cost and the work required. [OpenDOSM basic amenities](https://open.dosm.gov.my/data-catalogue/hh_access_amenities)

## Geography and missing values

The analysis uses the state’s 45-district roster and published land areas. The 2025 population series is the first year in the supplied population file to cover all 45 districts. Growth is year-over-year change from 2025 to 2026, with the same roster in both years. Population is published in thousands and converted to people. It can therefore be rounded to the nearest 100. The household survey indicators are from 2024. [Sarawak Facts & Figures 2025](https://premierdept.sarawak.gov.my/web/attachment/show/?docid=SVpDQmQwQ0lneWZsc2Y0ZFpPNmtiUT09OjqGXKPFbeEJLPt-dDPv0b2T#page=20) · [OpenDOSM district population](https://open.dosm.gov.my/data-catalogue/population_district?state=sarawak)

District names are resolved with explicit aliases, and source joins reject unexpected names, duplicates and coverage gaps. The business register and the matching 2023 population use 40 district footprints. The five newer districts are Gedong, Lingga, Pantu, Sebuyau and Siburan. The older Simunjan, Sri Aman and Serian footprints include territory of their newly separated districts. Their historical establishment counts are preserved as vintage observations. Rates for all eight changed footprints use the median of at least two observed division peers, with the median across observed Sarawak districts as the fallback. This yields 37 observed rates, three division medians and five Sarawak district medians. The historical district counts reconcile to 76,992 establishments. [DOSM boundary changes](https://www.dosm.gov.my/uploads/content-downloads/file_20221107000029.pdf#page=10) · [DOSM Table 80](https://storage.dosm.gov.my/gdp/gdp_district_2020.pdf#page=609)

Water and electricity access are observed for all 45 districts. Electricity is recorded as household access without a 24-hour service measure. Sanitation is omitted from modelling because five districts lack estimates and observed values have little spread. Verified commercial title area is available by division and retained at that grain in `division_land_titles.csv`. [OpenDOSM basic amenities](https://open.dosm.gov.my/data-catalogue/hh_access_amenities) · [Sarawak Data land titles](https://data.sarawak.gov.my/home/data/resource_data_explorer/010fc6e7-8d8c-4ee4-86ff-e2cfc56902fb/)

## Indicator construction

| Indicator | Method |
| --- | --- |
| Population density | 2025 population divided by the published district area (km²). |
| Purchasing power index | `100 × (median household income / district median income benchmark) × √(population density / district median density benchmark)`. The square root dampens extreme density differences. The index compares districts within Sarawak. |
| Commercial title area share | `100 × (commercial title hectares / 100) / division area km²`. Division area is the sum of the published district areas and can differ slightly from published division totals due to rounding. |
| Utility deficit | `100 − mean(piped water %, electricity %)`, in percentage points. District median deficit is 4.7 pp. |
| Market demand | Mean of empirical mid-percentiles for 2025 population and the purchasing power index. |
| Utility readiness | Mean of the two observed utility access rates, on their original 0–100 scale. |
| Competitive whitespace | `100 − empirical mid-percentile(2023 establishments per 1,000 residents)` using the 37 comparable observations as the reference. An imputed rate is scored against that same reference. An alternative scenario sets whitespace to 50 for imputed districts. |
| Composite score | `Σ (pillar × normalized weight)`. Balanced uses 40/35/25, retail 55/20/25 and telco 30/55/15. Custom weights are normalized to sum to one. Ties resolve alphabetically. |

The official Sarawak household median income is RM5,504 in 2024. The unweighted median across the 45 district medians is RM3,977. The radar uses the district distribution as its reference, while published state aggregates are reported as such. [OpenDOSM state household statistics](https://open.dosm.gov.my/data-catalogue/hies_state)

## Statistical diagnostics

The EDA summary reports observations, missing values, quartiles and Tukey outlier counts in original units. Population, density and establishments per 1,000 undergo `log1p` transformations before `StandardScaler`. The ten features include those three variables, annual population change, median income, mean expenditure, Gini, poverty, piped water access and electricity access. PCA retains the smallest number of components reaching 75% variance. PC1 (43.8%) is most associated with population, income, spending and density. PC2 (16.0%) is most associated with population change, Gini and electricity access in opposing directions. PC3 (15.6%) is most associated with poverty. Component signs are arbitrary.

K-means on the retained components was evaluated for two through eight clusters. Inertia falls from 211.9 at two clusters to 118.4 at four. Silhouette is highest at two clusters (0.408) versus 0.303 at four, and five through eight introduce singleton clusters. The dashboard retains four planning tiers from the blueprint. All five seed checks produced the same four-cluster partition by adjusted Rand index. This checks initialization stability, with sensitivity to source and feature choices still possible.

| Tier | Districts | Median population | Median density per km² | Median piped water access |
| --- | ---: | ---: | ---: | ---: |
| Urban hubs | 5 | 256,300 | 116.9 | 99.4% |
| Established regional markets | 17 | 35,100 | 19.0 | 94.5% |
| Smaller local markets | 15 | 19,200 | 17.3 | 90.6% |
| Low-density utility gaps | 8 | 19,600 | 4.0 | 58.5% |

Global Moran’s I uses observed utility deficit and symmetrized, row-standardized centroid nearest-neighbour weights in EPSG:6933. For 45 districts, four neighbours gives **I = 0.214, p = 0.0104** and six neighbours gives **I = 0.188, p = 0.0086**. Both use 4,999 two-sided random permutations centered on the null expectation. Results indicate similar gaps among neighbours at the whole-state level. A local statistic with multiple-testing correction would be needed to identify significant individual clusters.

## Files for review

- [District indicators and baseline rankings](../data/processed/districts.csv)
- [Weight and imputation sensitivity](../data/processed/rank_sensitivity.csv)
- [EDA distribution summaries](../data/processed/feature_summary.csv)
- [Cluster profiles](../data/processed/cluster_profiles.csv)
- [Source hashes, PCA loadings, clustering diagnostics and Moran’s I](../data/processed/diagnostics.json)
- [Division-level commercial title context](../data/processed/division_land_titles.csv)
