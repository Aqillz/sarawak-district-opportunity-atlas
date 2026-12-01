"""Resolve district entities, validate source coverage and engineer indicators."""

import json
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from pypdf import PdfReader

HIES_YEAR = 2024
POPULATION_YEAR = 2025
GROWTH_YEAR = 2026
ESTABLISHMENT_YEAR = 2023

# Administrative roster from Sarawak Facts & Figures 2025, PDF pp. 16 and 20.
DIVISIONS = {
    "Kuching": ("Kuching", "Bau", "Lundu"),
    "Samarahan": ("Samarahan", "Simunjan", "Asajaya", "Gedong", "Sebuyau"),
    "Serian": ("Serian", "Tebedu", "Siburan"),
    "Sri Aman": ("Sri Aman", "Lubok Antu", "Pantu", "Lingga"),
    "Betong": ("Betong", "Saratok", "Pusa", "Kabong"),
    "Sarikei": ("Sarikei", "Maradong", "Julau", "Pakan"),
    "Sibu": ("Sibu", "Kanowit", "Selangau"),
    "Mukah": ("Mukah", "Dalat", "Matu", "Daro", "Tanjung Manis"),
    "Bintulu": ("Bintulu", "Tatau", "Sebauh"),
    "Kapit": ("Kapit", "Song", "Belaga", "Bukit Mabong"),
    "Miri": ("Miri", "Marudi", "Subis", "Beluru", "Telang Usan"),
    "Limbang": ("Limbang", "Lawas"),
}
DISTRICT_DIVISION = {district: division for division, names in DIVISIONS.items() for district in names}
SPLIT_PARENT = {
    "Gedong": "Simunjan", "Sebuyau": "Simunjan", "Siburan": "Serian",
    "Lingga": "Sri Aman", "Pantu": "Sri Aman",
}
HISTORICAL_DISTRICTS = set(DISTRICT_DIVISION) - SPLIT_PARENT.keys()
CHANGED_DISTRICTS = set(SPLIT_PARENT) | set(SPLIT_PARENT.values())


def district_key(name: str) -> str:
    """Normalize case, accents, punctuation and administrative prefixes."""
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold()
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized).strip()
    return re.sub(r"^(?:daerah(?: pentadbiran)?|district(?: of)?) ", "", normalized)


ALIASES = {district_key(name): name for name in DISTRICT_DIVISION}
ALIASES.update({
    "kota samarahan": "Samarahan", "meradong": "Maradong", "lubuk antu": "Lubok Antu",
    "tanjong manis": "Tanjung Manis", "tg manis": "Tanjung Manis", "sriaman": "Sri Aman",
    "telangusan": "Telang Usan", "bukitmabong": "Bukit Mabong",
})


def standardize_district(name: str) -> str:
    """Resolve a known name without merging historical parents and children."""
    if not isinstance(name, str) or district_key(name) not in ALIASES:
        raise ValueError(f"Unknown Sarawak district: {name!r}")
    return ALIASES[district_key(name)]


def validate_roster(names: pd.Series, expected: set[str], source: str) -> None:
    """Fail on duplicate keys or geographic coverage changes."""
    if names.duplicated().any() or set(names) != expected:
        raise ValueError(
            f"{source}: duplicates={names[names.duplicated()].tolist()}, "
            f"missing={sorted(expected - set(names))}, extra={sorted(set(names) - expected)}"
        )


def sarawak_year(path: Path, year: int) -> pd.DataFrame:
    """Select one reference year for Sarawak, including any aggregate rows."""
    frame = pd.read_csv(path)
    return frame.loc[frame["state"].eq("Sarawak") & frame["date"].eq(f"{year}-01-01")].copy()


def population_totals(path: Path) -> dict[int, pd.Series]:
    """Return population counts for fixed, explicitly validated geography vintages."""
    frame = pd.read_csv(path)
    totals = frame.loc[
        frame["state"].eq("Sarawak") & frame["sex"].eq("both")
        & frame["age"].eq("overall") & frame["ethnicity"].eq("overall")
    ].copy()
    series = {}
    for year in (ESTABLISHMENT_YEAR, POPULATION_YEAR, GROWTH_YEAR):
        selected = totals.loc[totals["date"].eq(f"{year}-01-01"), ["district", "population"]].copy()
        selected["district"] = selected["district"].map(standardize_district)
        expected = HISTORICAL_DISTRICTS if year == ESTABLISHMENT_YEAR else set(DISTRICT_DIVISION)
        validate_roster(selected["district"], expected, f"population {year}")
        if not selected["population"].gt(0).all():
            raise ValueError(f"Invalid population estimate in {year}")
        series[year] = selected.set_index("district")["population"].mul(1_000).round().astype(int)
    return series


def district_areas(path: Path) -> pd.DataFrame:
    """Extract official square kilometres from the two-column source table."""
    page = PdfReader(path).pages[19].extract_text(extraction_mode="layout")
    page = page.replace("\u2002", " ")
    if "Percentage Distribution by District" not in page:
        raise ValueError("Sarawak Facts & Figures district area table moved")
    lines = page.splitlines()
    pattern = re.compile(r"([A-Za-z][A-Za-z ]*?) {2,}([\d,]+) {2,}\d+\.\d+")
    rows = []
    for column in ([line[:70].strip() for line in lines], [line[70:].strip() for line in lines]):
        for index, cell in enumerate(column):
            match = pattern.fullmatch(cell)
            if match and not column[index + 1].startswith("Division"):
                name, area = match.groups()
                if district_key(name) in ALIASES:
                    rows.append((standardize_district(name), int(area.replace(",", ""))))
    frame = pd.DataFrame(rows, columns=["district", "area_km2"])
    validate_roster(frame["district"], set(DISTRICT_DIVISION), "official area table")
    return frame.assign(division=frame["district"].map(DISTRICT_DIVISION))


def establishment_counts(path: Path) -> pd.Series:
    """Extract 2023 active establishments from DOSM table 80, PDF pages 609–610."""
    reader = PdfReader(path)
    pages = [reader.pages[index].extract_text(extraction_mode="layout") for index in (608, 609)]
    if any("Number of establishments by administrative district" not in page for page in pages):
        raise ValueError("DOSM establishment table moved")
    rows = []
    total = None
    for name, count in re.findall(r"^\s*([A-Za-z][A-Za-z .]*?)\s{2,}(?:[\d,]+\s+){3}([\d,]+)$",
                                  "\n".join(pages), flags=re.MULTILINE):
        value = int(count.replace(",", ""))
        if name == "SARAWAK":
            total = value
        elif district_key(name) in ALIASES:
            rows.append((standardize_district(name), value))
    frame = pd.DataFrame(rows, columns=["district", "establishments_2023"])
    validate_roster(frame["district"], HISTORICAL_DISTRICTS, "establishment table")
    counts = frame.set_index("district")["establishments_2023"]
    if counts.sum() != total:
        raise ValueError("District establishment counts do not reconcile with the Sarawak total")
    return counts


def impute_division_medians(values: pd.Series, divisions: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Fill gaps from at least two observed peers or fall back to the state district median."""
    groups = values.groupby(divisions)
    local = divisions.map(groups.median()).where(divisions.map(groups.count()).ge(2))
    if not values.notna().any():
        raise ValueError("Imputation requires at least one observed district")
    status = np.select(
        [values.notna(), local.notna()], ["Observed", "Division median"], default="Sarawak district median"
    )
    return values.fillna(local).fillna(values.median()), pd.Series(status, index=values.index)


def build_district_table(raw: Path) -> pd.DataFrame:
    """Join verified source rows, preserve raw values and add analysis features."""
    districts = district_areas(raw / "facts_2025.pdf").set_index("district").sort_index()
    population = population_totals(raw / "population.csv")
    districts["population"] = population[POPULATION_YEAR]
    districts["population_2026"] = population[GROWTH_YEAR]
    districts["population_growth_pct"] = (districts["population_2026"] / districts["population"] - 1) * 100
    for source in ("hies", "amenities"):
        frame = sarawak_year(raw / f"{source}.csv", HIES_YEAR)
        frame = frame.loc[~frame["district"].eq("All Districts")].drop(columns=["date", "state"])
        frame["district"] = frame["district"].map(standardize_district)
        validate_roster(frame["district"], set(DISTRICT_DIVISION), source)
        districts = districts.join(frame.set_index("district"), validate="1:1")

    percentage = districts[["poverty", "piped_water", "electricity"]]
    if not (percentage.ge(0) & percentage.le(100)).all().all():
        raise ValueError("Poverty, piped water and electricity must be observed percentages in [0, 100]")
    if (not districts[["area_km2", "income_median", "expenditure_mean"]].gt(0).all().all()
            or not districts["gini"].between(0, 1).all()):
        raise ValueError("District area, income, expenditure or Gini has invalid values")

    counts = establishment_counts(raw / "gdp_district_2020.pdf")
    districts["establishments_2023_historical"] = counts
    comparable = (counts / population[ESTABLISHMENT_YEAR] * 1_000).drop(index=sorted(set(SPLIT_PARENT.values())))
    districts["establishments_per_1000_observed"] = comparable
    districts["establishments_per_1000"], districts["establishment_basis"] = impute_division_medians(
        districts["establishments_per_1000_observed"], districts["division"]
    )
    districts["boundary_change"] = np.select(
        [districts.index.isin(SPLIT_PARENT), districts.index.isin(SPLIT_PARENT.values())],
        ["New district", "Historical parent"], default=""
    )
    districts["density_per_km2"] = districts["population"] / districts["area_km2"]
    districts["purchasing_power_index"] = (
        100 * districts["income_median"] / districts["income_median"].median()
        * np.sqrt(districts["density_per_km2"] / districts["density_per_km2"].median())
    )
    districts["infrastructure_deficit"] = 100 - districts[["piped_water", "electricity"]].mean(axis=1)
    return districts.reset_index()


def division_land_titles(raw: Path, districts: pd.DataFrame) -> pd.DataFrame:
    """Keep commercial land-title density at its published division grain."""
    records = json.loads((raw / "land_titles.json").read_text(encoding="utf-8"))["result"]["records"]
    records = [row for row in records if row["Month"] == "December" and row["Year"] == 2021]
    land = pd.DataFrame({
        "division": row["Division"],
        "commercial_title_hectares": float(row["Commercial- Area in Hectares"].replace(",", "")),
        "commercial_titles": int(row["Commercial - No. of Titles"].replace(",", "")),
    } for row in records)
    validate_roster(land["division"], set(DIVISIONS), "division land titles")
    land = land.join(districts.groupby("division")["area_km2"].sum(), on="division")
    land["commercial_title_area_pct"] = land["commercial_title_hectares"] / land["area_km2"]
    return land.sort_values("division")
