"""Streamlit entry point for the Sarawak District Opportunity Atlas."""

import json
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd
import plotly.express as px
import streamlit as st

from src.dashboard import (LAYERS, TIERS, TIER_COLORS, base_chart, comparison_radar, district_map, ranking_chart)
from src.model import FEATURES, PILLARS, WEIGHTS, normalized_weights, rank_districts
from src.sources import CURRENT_BOUNDARY_ITEM, CURRENT_BOUNDARY_URL, FACTS_URL
from src.spatial import prepare_boundaries, web_geojson
from src.transform import DISTRICT_DIVISION

DATA = Path(__file__).resolve().parent / "data/processed"
PAGES = ("Geospatial explorer", "Industry simulator", "District comparison")
TABLE_COLUMNS = {
    "rank": "Rank", "district": "District", "division": "Division", "tier_name": "Economic tier",
    "opportunity_score": "Score", "demand": "Demand", "readiness": "Readiness", "whitespace": "Whitespace",
    "population": "Population", "income_median": "Median income (RM)", "piped_water": "Piped water (%)",
    "electricity": "Electricity (%)", "infrastructure_deficit": "Utility deficit (pp)",
    "establishment_basis": "Establishment data",
}

STYLE = """
<style>
[data-testid="stHeader"] {background: rgba(244,247,248,.94)}
[data-testid="stSidebar"] {border-right: 1px solid #d9e5ea}
[data-testid="stSidebar"] [role="radiogroup"] {gap: .38rem}
.block-container {padding-top: 3.9rem; padding-bottom: 3rem; max-width: 1480px}
.atlas-hero {background: linear-gradient(116deg,#102e3e 4%,#124b54 72%,#1c6963 100%); color: #f3fafb;
  border-radius: 1.05rem; padding: 1.65rem 2rem 1.8rem; margin: .1rem 0 1.05rem; border-bottom: 4px solid #58a998}
.atlas-hero p {color:#ddedef; margin:0; font-size:1rem; max-width: 52rem}
.atlas-hero .atlas-context {font-size:.84rem; color:#b7e0d7; font-weight:650; letter-spacing:.055em}
.atlas-hero h1 {color:#fff; font-size:clamp(1.9rem,3.6vw,3.25rem); line-height:1.10; letter-spacing:-.04em;
  margin:.42rem 0 .66rem; padding:0; font-weight:760}
[data-testid="stMetric"] {background:#fff; border:1px solid #dce8eb; border-radius:.75rem; padding:.8rem .95rem}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:#dce8eb}
@media (max-width: 720px) {.atlas-hero {padding:1.25rem} .block-container {padding-top:2.4rem}}
</style>
"""


@st.cache_data
def load_data() -> tuple[pd.DataFrame, dict]:
    """Load the dashboard's fixed reference cohort and analytical diagnostics."""
    districts = pd.read_csv(DATA / "districts.csv", keep_default_na=False, na_values=[""])
    return districts.assign(tier_name=districts["tier"].map(TIERS)), json.loads(
        (DATA / "diagnostics.json").read_text(encoding="utf-8"))


@st.cache_data(ttl=3_600)
def map_boundaries() -> tuple[dict, bool]:
    """Use the current map when available and retain a licensed offline fallback."""
    current = DATA / "boundaries_current.geojson"
    if current.exists():
        return json.loads(current.read_bytes()), False
    try:
        request = Request(CURRENT_BOUNDARY_URL, headers={"User-Agent": "SarawakDistrictAnalysis/1.0"})
        with urlopen(request, timeout=7) as response:
            features = json.load(response)
        return web_geojson(prepare_boundaries(features, set(DISTRICT_DIVISION))), False
    except (OSError, KeyError, ValueError):
        return json.loads((DATA / "boundaries_dosm.geojson").read_bytes()), True


def hero() -> None:
    st.html(
        '<header class="atlas-hero"><p class="atlas-context">SARAWAK · DISTRICT INTELLIGENCE</p>'
        '<h1>Sarawak District Opportunity Atlas</h1>'
        '<p>Compare market demand and basic utility access across Sarawak’s 45 administrative districts.</p></header>'
    )


def result_table(frame: pd.DataFrame, columns: list[str], *, height: int | str = "auto") -> None:
    table = frame[columns].rename(columns=TABLE_COLUMNS)
    config = {"Score": st.column_config.ProgressColumn("Score / 100", min_value=0, max_value=100, format="%.1f")}
    for column in ["Piped water (%)", "Electricity (%)", "Utility deficit (pp)", "Demand", "Readiness", "Whitespace"]:
        config[column] = st.column_config.NumberColumn(format="%.1f")
    st.dataframe(table, column_config=config, hide_index=True, width="stretch", height=height)


def explore(frame: pd.DataFrame, meta: dict) -> None:
    state = meta["state_benchmarks"]
    cards = st.columns(4)
    cards[0].metric("Administrative districts", meta["district_count"])
    cards[1].metric("Population · 2025", f"{meta['population'] / 1e6:.2f}M")
    cards[2].metric("State median income · 2024", f"RM {state['income_median']:,}")
    cards[3].metric("State piped water access · 2024", f"{state['piped_water']:.1f}%")

    map_panel, shortlist = st.columns([2.1, 1], gap="medium")
    with map_panel:
        with st.container(border=True):
            st.subheader("Geospatial explorer")
            layer = st.radio("Map layer", list(LAYERS), horizontal=True, label_visibility="collapsed", key="map_layer")
            geometry, historical = map_boundaries()
            if historical:
                st.info("Current polygons are temporarily unavailable. The DOSM fallback shows 37 comparable districts and "
                        "three gray historical parent footprints. The tables cover all 45 districts.")
            st.plotly_chart(district_map(frame, geometry, layer, historical), key=f"atlas_map_{layer}", width="stretch", theme=None,
                            config={"displaylogo": False, "scrollZoom": False})
            attribution = "DOSM administrative geodata" if historical else "Sarawak Districts hosted layer on ArcGIS"
            st.caption(f"{attribution} · Move over a district to see its indicators. Map boundaries are for analysis.")
    with shortlist:
        with st.container(border=True):
            st.subheader("Priority shortlist")
            st.caption("Balanced weights · 40% demand, 35% readiness, 25% whitespace")
            result_table(frame.head(6), ["rank", "district", "opportunity_score"], height=250)
        with st.container(border=True):
            st.subheader("Largest utility deficits")
            st.caption("Average shortfall in piped water and electricity access")
            gaps = frame.nlargest(4, "infrastructure_deficit")
            result_table(gaps, ["district", "infrastructure_deficit"], height=172)

    with st.expander("All districts and coverage"):
        selected = st.selectbox("Filter by division", ["All divisions", *sorted(frame["division"].unique())])
        subset = frame if selected == "All divisions" else frame.loc[frame["division"].eq(selected)]
        result_table(subset, ["rank", "district", "division", "tier_name", "opportunity_score", "population",
                              "income_median", "piped_water", "electricity", "establishment_basis"], height=400)
        st.download_button("Download district indicators", frame.to_csv(index=False), "sarawak-districts.csv", "text/csv")


def simulate(frame: pd.DataFrame) -> None:
    with st.sidebar:
        st.divider()
        preset = st.selectbox("Industry weights", [*WEIGHTS, "Custom"])
        weights = WEIGHTS.get(preset, WEIGHTS["Balanced"])
        if preset == "Custom":
            weights = {key: st.slider(label, 0, 100, value=weights[key], key=f"weight_{key}")
                       for key, label in PILLARS.items()}
        neutral = st.toggle("Use neutral whitespace for imputed districts", value=False)
        st.caption("Telco mode gives utility readiness more weight. District broadband coverage is unavailable in this dataset.")
    st.header("Industry weight simulator")
    try:
        mix = normalized_weights(weights)
    except ValueError as error:
        st.warning(str(error))
        return
    ranked = rank_districts(frame, weights, neutral_imputed=neutral)
    top = ranked.head(10)
    cards = st.columns(3)
    for card, (key, label) in zip(cards, PILLARS.items()):
        card.metric(label, f"{mix[key]:.1%}")
    chart_panel, table_panel = st.columns([1.25, 1], gap="medium")
    with chart_panel:
        with st.container(border=True):
            st.subheader("Top 10 weighted scores")
            st.plotly_chart(ranking_chart(top, mix), width="stretch", theme=None)
    with table_panel:
        with st.container(border=True):
            st.subheader("Ranked districts")
            result_table(top, ["rank", "district", "opportunity_score", "establishment_basis"], height=380)
            report = ranked.assign(scenario=preset, neutral_imputed_whitespace=neutral,
                                   **{f"weight_{key}": mix[key] for key in PILLARS})
            st.download_button("Download all 45 ranks", report.to_csv(index=False), "sarawak-ranked-districts.csv", "text/csv")
    st.caption("Scores use relative demand and all-sector establishment density. The utility component uses absolute access rates.")


def compare(frame: pd.DataFrame, meta: dict) -> None:
    st.header("District comparison & cluster profiles")
    names = sorted(frame["district"])
    first, second = st.columns(2)
    left = first.selectbox("District A", names, index=names.index("Samarahan"))
    others = [name for name in names if name != left]
    right = second.selectbox("District B", others, index=others.index("Subis") if left != "Subis" else others.index("Samarahan"))
    selected = [left, right]
    subset = frame.set_index("district").loc[selected].reset_index()
    radar, facts = st.columns([1.15, 1], gap="medium")
    with radar:
        with st.container(border=True):
            st.subheader("Sarawak district median benchmark")
            st.caption("All axes show percentiles across 45 districts. The benchmark gives each district equal weight.")
            st.plotly_chart(comparison_radar(frame, selected), width="stretch", theme=None)
    with facts:
        with st.container(border=True):
            st.subheader("District indicators")
            metrics = {
                "population": "Population · 2025", "density_per_km2": "People / km² · 2025",
                "income_median": "Median household income (RM) · 2024", "poverty": "Poverty (%) · 2024",
                "piped_water": "Piped water access (%) · 2024", "electricity": "Electricity access (%) · 2024",
                "establishment_basis": "Establishment data", "tier_name": "Economic tier",
            }
            details = subset.set_index("district")[list(metrics)].T
            details = details.assign(**{"Sarawak state": pd.Series(meta["state_benchmarks"])}).astype(object)
            for key in metrics:
                for column in details:
                    value = details.at[key, column]
                    if pd.isna(value):
                        details.at[key, column] = "—"
                    elif key in ["population", "income_median"]:
                        details.at[key, column] = f"{value:,.0f}"
                    elif key in ["density_per_km2", "poverty", "piped_water", "electricity"]:
                        details.at[key, column] = f"{value:,.2f}"
            st.dataframe(details.rename(index=metrics).rename_axis("Indicator").reset_index(), hide_index=True, width="stretch")
            st.download_button("Download district comparison", subset.to_csv(index=False), "sarawak-district-comparison.csv",
                               "text/csv")

    st.subheader("Economic tiers")
    profiles = pd.read_csv(DATA / "cluster_profiles.csv").assign(Tier=lambda x: x["tier"].map(TIERS))
    columns = {"Tier": "Economic tier", "districts": "Districts", "population_median": "Population",
               "density_median": "People / km²", "income_median": "Income (RM)", "water_median": "Water (%)",
               "electricity_median": "Electricity (%)"}
    st.caption("Cluster medians from the four-tier segmentation")
    st.dataframe(profiles[list(columns)].rename(columns=columns), hide_index=True, width="stretch",
                 column_config={key: st.column_config.NumberColumn(format="%.1f")
                                for key in ["People / km²", "Water (%)", "Electricity (%)"]})
    with st.expander("Segmentation and spatial diagnostics"):
        retained = meta["pca_retained"]
        variance = sum(meta["pca_variance"][:retained])
        k4 = next(row["silhouette"] for row in meta["kmeans"] if row["k"] == 4)
        st.write(f"The first {retained} principal components explain {variance:.1%} of variance. "
                 f"The four-tier model has silhouette {k4:.3f}. The highest tested silhouette occurs at k={meta['best_silhouette_k']}.")
        scatter = px.scatter(frame, x="pc1", y="pc2", color="tier_name", hover_name="district",
                             color_discrete_map=TIER_COLORS, labels={"pc1": "PC1", "pc2": "PC2", "tier_name": "Economic tier"})
        st.plotly_chart(base_chart(scatter, 380), width="stretch", theme=None)
        metrics = pd.DataFrame(meta["kmeans"])
        col1, col2 = st.columns(2)
        for column, indicator, label in [(col1, "inertia", "Within-cluster inertia"), (col2, "silhouette", "Silhouette score")]:
            chart = px.line(metrics, x="k", y=indicator, markers=True, labels={"k": "Clusters", indicator: label})
            column.plotly_chart(base_chart(chart, 265), width="stretch", theme=None)
        st.dataframe(pd.DataFrame(meta["moran"])[["k", "n", "i", "p_value", "permutations"]].rename(
            columns={"k": "Nearest neighbours", "n": "Districts", "i": "Moran's I", "p_value": "Permutation p-value",
                     "permutations": "Permutations"}), width="stretch", hide_index=True)
        loadings = pd.DataFrame(meta["pca_loadings"]).rename(index=FEATURES).iloc[:, :retained]
        st.dataframe(loadings, width="stretch")


def source_notes(meta: dict) -> None:
    with st.expander("Data sources and coverage"):
        st.markdown(
            "[District population](https://open.dosm.gov.my/data-catalogue/population_district?state=sarawak) · "
            "[Household income and expenditure](https://open.dosm.gov.my/data-catalogue/hies_district) · "
            "[Basic amenities](https://open.dosm.gov.my/data-catalogue/hh_access_amenities) · "
            "[Establishments, Table 80](https://storage.dosm.gov.my/gdp/gdp_district_2020.pdf#page=609) · "
            f"[Published district areas]({FACTS_URL}#page=20) · [Current map layer]({CURRENT_BOUNDARY_ITEM}) · "
            "[DOSM fallback map](https://github.com/dosm-malaysia/data-open/tree/main/datasets/geodata)"
        )
        st.write("The district score combines 2025 population, 2024 household statistics and a 2023 establishment proxy. "
                 "Eight districts use median establishment rates because of historical boundary changes. Electricity is household "
                 "access. Supply continuity and broadband penetration are outside the score.")
        internet = meta["state_internet_by_strata_2025"]
        st.write(f"Sarawak household internet access in 2025 was {internet['overall']:.1f}% overall, "
                 f"{internet['urban']:.1f}% urban and {internet['rural']:.1f}% rural. "
                 "[OpenDOSM internet access](https://open.dosm.gov.my/data-catalogue/hh_access_internet)")
        land = pd.read_csv(DATA / "division_land_titles.csv")
        st.write("Commercial title area share is available by division for December 2021. "
                 "[Sarawak Data land titles](https://data.sarawak.gov.my/home/data/resource_data_explorer/010fc6e7-8d8c-4ee4-86ff-e2cfc56902fb/)")
        st.dataframe(land[["division", "commercial_title_hectares", "commercial_title_area_pct"]].rename(
            columns={"division": "Division", "commercial_title_hectares": "Commercial title area (ha)",
                     "commercial_title_area_pct": "Division area share (%)"}), hide_index=True, width="stretch",
            column_config={"Division area share (%)": st.column_config.NumberColumn(format="%.3f")})
        st.caption("Data and information are subject to the Sarawak Government Open Data Terms of Use. "
                   "https://data.sarawak.gov.my/home/article/view/20")


def main() -> None:
    st.set_page_config(page_title="Sarawak District Opportunity Atlas", page_icon="🗺️", layout="wide",
                       initial_sidebar_state="expanded")
    st.html(STYLE)
    with st.sidebar:
        st.header("Sarawak atlas")
        st.caption("District analysis dashboard")
        page = st.radio("Navigate", PAGES, label_visibility="collapsed", key="page")
    frame, metadata = load_data()
    hero()
    if page == PAGES[0]:
        explore(frame, metadata)
    elif page == PAGES[1]:
        simulate(frame)
    else:
        compare(frame, metadata)
    source_notes(metadata)


if __name__ == "__main__":
    main()
