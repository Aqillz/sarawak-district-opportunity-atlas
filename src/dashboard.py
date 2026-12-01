"""Plotly figures and display schema for the Sarawak opportunity atlas."""

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.model import PILLARS

TIERS = {1: "Urban hubs", 2: "Established regional markets", 3: "Smaller local markets", 4: "Low-density utility gaps"}
TIER_COLORS = dict(zip(TIERS.values(), ["#124858", "#069483", "#DDA447", "#A45F79"]))
SCORE_COLORS = [[0, "#E4F2F0"], [0.42, "#94CDC1"], [0.72, "#307F82"], [1, "#103D55"]]
GAP_COLORS = [[0, "#EEF2F2"], [0.40, "#EBC88F"], [0.72, "#CB8550"], [1, "#903B59"]]
LAYERS = {"Opportunity score": "opportunity_score", "Economic tier": "tier_name", "Utility deficit": "infrastructure_deficit"}


def base_chart(fig: go.Figure, height: int) -> go.Figure:
    """Apply consistent atlas chart styling."""
    return fig.update_layout(height=height, margin=dict(l=16, r=16, t=22, b=24),
                             font=dict(color="#183B49", family="Arial, sans-serif"),
                             paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")


def district_map(districts: pd.DataFrame, geojson: dict, layer: str, historical: bool) -> go.Figure:
    """Map a validated subset of districts and acknowledge historical parent footprints."""
    names = {feature["properties"]["district"] for feature in geojson["features"]}
    shown = districts.loc[districts["district"].isin(names)].copy()
    context = shown.iloc[0:0]
    if historical:
        context = shown.loc[shown["boundary_change"].eq("Historical parent")]
        shown = shown.loc[~shown["boundary_change"].eq("Historical parent")]
    hover = {
        "district": False, "division": True, "population": ":,d", "income_median": ":,.0f",
        "piped_water": ":.1f", "electricity": ":.1f", "opportunity_score": ":.1f",
        "infrastructure_deficit": ":.1f", "tier_name": layer != "Economic tier",
    }
    labels = {"income_median": "Median household income (RM)", "population": "Population (2025)",
              "piped_water": "Piped water (%)", "electricity": "Electricity (%)", "tier_name": "Economic tier",
              "infrastructure_deficit": "Utility deficit (pp)", "opportunity_score": "Opportunity score",
              "division": "Division"}
    fig = px.choropleth_map(
        shown, geojson=geojson, locations="district", featureidkey="properties.district", color=LAYERS[layer],
        hover_name="district", hover_data=hover, labels=labels, color_discrete_map=TIER_COLORS,
        color_continuous_scale=GAP_COLORS if layer == "Utility deficit" else SCORE_COLORS,
        range_color=(0, 65) if layer == "Utility deficit" else (0, 100),
        category_orders={"tier_name": list(TIERS.values())},
        center={"lon": 112.46, "lat": 2.65}, zoom=5.55,
    )
    fig.update_traces(marker_line_color="#F4FAFA", marker_line_width=1.0)
    if not context.empty:
        fig.add_trace(go.Choroplethmap(
            geojson=geojson, locations=context["district"], featureidkey="properties.district", z=[0] * len(context),
            colorscale=[[0, "#AAB9BE"], [1, "#AAB9BE"]], showscale=False, showlegend=False,
            marker_line_color="#FFFFFF", marker_line_width=1, hovertemplate="%{location} · historical footprint<extra></extra>",
        ))
    fig.update_layout(
        map_style={"version": 8, "sources": {}, "layers": [
            {"id": "background", "type": "background", "paint": {"background-color": "#E6F0F3"}}
        ]},
        legend=dict(orientation="h", y=0, x=0.03, yanchor="bottom", bgcolor="rgba(255,255,255,.94)", title_text=""),
        coloraxis_colorbar=dict(title="", thickness=12, len=0.65, x=0.95),
        margin=dict(l=0, r=0, t=0, b=0), height=500, font=dict(color="#183B49"),
    )
    return fig


def ranking_chart(top: pd.DataFrame, weights: pd.Series) -> go.Figure:
    """Show each weighted pillar contribution to the top ten scores."""
    sorted_top = top.iloc[::-1]
    fig = go.Figure()
    for pillar, color in zip(PILLARS, ["#12546E", "#008C7D", "#D8A34E"]):
        contribution = sorted_top[pillar] * weights[pillar]
        fig.add_bar(y=sorted_top["district"], x=contribution, name=PILLARS[pillar], orientation="h",
                    marker_color=color, hovertemplate=f"{PILLARS[pillar]}: %{{x:.1f}} points<extra></extra>")
    fig.update_layout(barmode="stack", xaxis=dict(range=[0, 100], title="Weighted opportunity score", gridcolor="#DCE7EA"),
                      legend=dict(orientation="h", x=0, y=1.12), margin_t=64)
    base_chart(fig, 430)
    return fig.update_layout(margin=dict(l=18, r=22, t=55, b=50))


def comparison_radar(frame: pd.DataFrame, selected: list[str]) -> go.Figure:
    """Compare district percentiles with the median percentile on each axis."""
    axes = {"population": "Population", "density_per_km2": "Density", "income_median": "Income",
            "piped_water": "Piped water", "electricity": "Electricity", "whitespace": "Whitespace"}
    values = frame.set_index("district")[list(axes)].copy()
    scaled = (values.rank() - 0.5) * 100 / len(values)
    benchmark = scaled.median()
    fig = go.Figure()
    pairs = [("Sarawak district median", benchmark, "#667983", "dot", False)]
    pairs += [(name, scaled.loc[name], color, "solid", True)
              for name, color in zip(selected, ["#008777", "#A05777"])]
    for name, ratings, color, dash, fill in pairs:
        fig.add_trace(go.Scatterpolar(
            r=np.r_[ratings, ratings.iloc[0]], theta=[*axes.values(), next(iter(axes.values()))], name=name,
            line=dict(color=color, width=2.5, dash=dash), opacity=0.86, fill="toself" if fill else None,
            hovertemplate="%{theta}: %{r:.0f}th percentile<extra>%{fullData.name}</extra>",
        ))
    fig.update_layout(polar=dict(bgcolor="#F7FBFC", radialaxis=dict(range=[0, 100], tickvals=[25, 50, 75, 100],
                                                                    gridcolor="#D7E5EA", ticks="")),
                      legend=dict(orientation="h", y=-0.08))
    return base_chart(fig, 400)
