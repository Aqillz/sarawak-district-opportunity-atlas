"""Published inputs and a refreshable, local download cache."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FACTS_URL = (
    "https://premierdept.sarawak.gov.my/web/attachment/show/"
    "?docid=SVpDQmQwQ0lneWZsc2Y0ZFpPNmtiUT09OjqGXKPFbeEJLPt-dDPv0b2T"
)
CURRENT_BOUNDARY_ITEM = "https://www.arcgis.com/home/item.html?id=bf7e3dfc688b4ff9bbec1bf729bf77d7"
CURRENT_BOUNDARY_URL = (
    "https://services9.arcgis.com/DR4sV45wxgDOENGl/arcgis/rest/services/"
    "Sarawak_Districts/FeatureServer/0/query?"
    + urlencode({"where": "1=1", "outFields": "name", "outSR": 4326, "f": "geojson"})
)
SOURCES = {
    "population.csv": "https://storage.dosm.gov.my/population/population_district.csv",
    "hies.csv": "https://storage.dosm.gov.my/hies/hies_district.csv",
    "hies_state.csv": "https://storage.dosm.gov.my/hies/hies_state.csv",
    "amenities.csv": "https://storage.dosm.gov.my/hies/hh_access_amenities.csv",
    "ict.csv": "https://storage.dosm.gov.my/icths/hh_access_internet.csv",
    "gdp_district_2020.pdf": "https://storage.dosm.gov.my/gdp/gdp_district_2020.pdf",
    "facts_2025.pdf": FACTS_URL,
    "land_titles.json": (
        "https://catalog.sarawak.gov.my/api/3/action/datastore_search"
        "?resource_id=010fc6e7-8d8c-4ee4-86ff-e2cfc56902fb&limit=100"
    ),
    "boundaries.geojson": (
        "https://raw.githubusercontent.com/dosm-malaysia/data-open/"
        "b057365ccbf26cbe3db1c043668f6a0efe811cb2/datasets/geodata/administrative_2_district.geojson"
    ),
    "sarawak_boundaries.geojson": CURRENT_BOUNDARY_URL,
}


def fetch_source(raw: Path, name: str, refresh: bool) -> str:
    """Download a source atomically and return its SHA-256 digest."""
    target = raw / name
    if refresh or not target.exists():
        request = Request(SOURCES[name], headers={"User-Agent": "SarawakDistrictAnalysis/1.0"})
        with NamedTemporaryFile(dir=raw, delete=False) as pending:
            temporary = Path(pending.name)
        try:
            with urlopen(request, timeout=90) as source, temporary.open("wb") as output:
                copyfileobj(source, output)
            temporary.replace(target)
        except OSError as error:
            raise RuntimeError(f"Could not fetch {name} from {SOURCES[name]}") from error
        finally:
            temporary.unlink(missing_ok=True)
    with target.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def fetch_inputs(raw: Path, refresh: bool = False) -> dict[str, dict[str, str]]:
    """Fetch missing or refreshed sources and return their provenance."""
    raw.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        downloads = {name: pool.submit(fetch_source, raw, name, refresh) for name in SOURCES}
        return {
            name: {"url": SOURCES[name], "sha256": future.result()}
            for name, future in downloads.items()
        }
