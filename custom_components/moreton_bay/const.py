"""Constants for the City of Moreton Bay integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "moreton_bay"
MANUFACTURER = "City of Moreton Bay"
MODEL = "Moreton Bay Open Data"

# Config & options keys
CONF_ZONE = "zone"
CONF_ADDRESS = "address"
CONF_RADIUS_KM = "radius_km"
CONF_BUSHFIRE_RADIUS_KM = "bushfire_radius_km"
CONF_EMERGENCY_INTERVAL_MIN = "emergency_interval_min"
CONF_COAST_INTERVAL_MIN = "coast_interval_min"
CONF_COMMUNITY_INTERVAL_HOURS = "community_interval_hours"
CONF_SCAN_INTERVAL = "scan_interval_hours"

# Defaults
DEFAULT_ZONE = "zone.home"
DEFAULT_RADIUS_KM = 5.0
DEFAULT_BUSHFIRE_RADIUS_KM = 25.0
DEFAULT_EMERGENCY_INTERVAL = timedelta(minutes=10)
DEFAULT_COAST_INTERVAL = timedelta(minutes=30)
DEFAULT_COMMUNITY_INTERVAL = timedelta(hours=6)
DEFAULT_DAM_REFRESH_INTERVAL = timedelta(hours=6)
DEFAULT_SCAN_INTERVAL = DEFAULT_COMMUNITY_INTERVAL

MIN_SCAN_INTERVAL_HOURS = 1
MAX_SCAN_INTERVAL_HOURS = 48
MIN_EMERGENCY_INTERVAL_MIN = 5
MAX_EMERGENCY_INTERVAL_MIN = 60
MIN_COAST_INTERVAL_MIN = 15
MAX_COAST_INTERVAL_MIN = 180

# HTTP client tuning
HTTP_TIMEOUT_SECONDS = 15
MAX_CONCURRENT_REQUESTS = 6
HTTP_MAX_RETRIES = 2
HTTP_RETRY_BASE_DELAY = 0.5
RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
USER_AGENT = "HomeAssistant-MoretonBay/1.1 (+https://github.com/belikh/ha-moreton-bay)"

# Device group keys
DEVICE_WASTE = "waste"
DEVICE_EMERGENCY = "emergency"
DEVICE_FLOOD = "flood"
DEVICE_COAST = "coast"
DEVICE_COMMUNITY = "community"
DEVICE_PROPERTY = "property"
DEVICE_HOLIDAYS = "holidays"

# ArcGIS City of Moreton Bay Open Data
ARCGIS_ORG_ID = "152ojN3Ts9H3cdtl"
ARCGIS_BASE_URL = (
    f"https://services-ap1.arcgis.com/{ARCGIS_ORG_ID}/arcgis/rest/services"
)

# Waste collection
MBRC_WASTE_URL = f"{ARCGIS_BASE_URL}/MBRC_Waste/FeatureServer"
MBRC_WASTE_LAYER = 0
URL_WASTE = f"{MBRC_WASTE_URL}/{MBRC_WASTE_LAYER}/query"

# Live rainfall & creek/river water levels
URL_RAINFALL = f"{ARCGIS_BASE_URL}/Rainfall_and_Waterlevel_View/FeatureServer/0/query"
URL_WATER_LEVEL = (
    f"{ARCGIS_BASE_URL}/Rainfall_and_Waterlevel_View/FeatureServer/1/query"
)

# QFD live bushfire warnings
URL_QFD_BUSHFIRE = (
    "https://publiccontent-gis-psba-qld-gov-au.s3.amazonaws.com/"
    "content/Feeds/BushfireCurrentIncidents/bushfireAlert.json"
)

# Road closures & QLDTraffic mirror
URL_ROAD_CLOSURES = f"{ARCGIS_BASE_URL}/RoadClosureProdView/FeatureServer/0/query"
URL_QLD_TRAFFIC_BASE = (
    f"{ARCGIS_BASE_URL}/QLD_Traffic_Road_Condition_Information_View/FeatureServer"
)
QLD_TRAFFIC_LAYERS = (0, 1, 2)

# Disaster facilities, sandbag stations & evacuation centres
URL_DISASTER_OPEN = (
    f"{ARCGIS_BASE_URL}/CMB_Disaster_Facilities_(Open)/FeatureServer/0/query"
)
URL_SANDBAG_OPEN = (
    f"{ARCGIS_BASE_URL}/"
    "MBRC_Sandbag_Locations_and_Evacuation_Centres_(Open)/FeatureServer/0/query"
)
URL_DISASTER_ALL = (
    f"{ARCGIS_BASE_URL}/CMB_Disaster_Facilities_(All)/FeatureServer/0/query"
)

# QLD DESI coastal storm tides & wave buoys
URL_STORM_TIDES_CSV = (
    "https://apps.des.qld.gov.au/data-sets/storm-tides/stdtide-7dayopdata.csv"
)
URL_WAVE_BUOYS_CSV = "https://apps.des.qld.gov.au/data-sets/waves/wave-7dayopdata.csv"

STORM_TIDE_SITES: tuple[str, ...] = (
    "scarborough",
    "donnybrook",
    "whyteislandnx",
    "tangalooma",
)
WAVE_BUOY_SITES: tuple[str, ...] = (
    "north moreton bay",
    "woorim",
    "brisbane mk4",
)
STORM_TIDE_SENTINEL = -99.0
WAVE_BUOY_SENTINEL = -99.9

# Seqwater dam levels
URL_SEQWATER_DAMS = "https://www.seqwater.com.au/dam-levels"
SEQWATER_TARGET_DAMS: dict[str, str] = {
    "north_pine": "North Pine",
    "sideling_creek": "Sideling Creek",
    "wivenhoe": "Wivenhoe",
    "somerset": "Somerset",
}

# QLD public & school holidays
URL_NAGER_HOLIDAYS = "https://date.nager.at/api/v3/PublicHolidays/{year}/AU"
URL_QLD_SCHOOL_HOLIDAYS_ICS = (
    "https://education.qld.gov.au/about/Documents/qld-school-holidays.ics"
)
QLD_COUNTY_CODE = "AU-QLD"

# Community & local living
URL_DEV_APPLICATIONS = f"{ARCGIS_BASE_URL}/MyStreet/FeatureServer/0/query"
URL_CAPITAL_PROJECTS = f"{ARCGIS_BASE_URL}/MyStreet/FeatureServer/1/query"
URL_PLANNED_BURNS = f"{ARCGIS_BASE_URL}/Planned_Burns/FeatureServer/1/query"
URL_WASTE_FACILITIES = f"{ARCGIS_BASE_URL}/MBRC_WasteFacilities/FeatureServer/0/query"
URL_DOG_PARKS = f"{ARCGIS_BASE_URL}/Dog_Parks/FeatureServer/0/query"

# Property profile & planning overlays
URL_DIVISIONS = f"{ARCGIS_BASE_URL}/Divisions_2020/FeatureServer/0/query"
URL_SUBURBS = f"{ARCGIS_BASE_URL}/MBRC_Statutory_Boundaries/FeatureServer/0/query"
URL_PLANNING_ZONES = (
    f"{ARCGIS_BASE_URL}/ZM_Zones_WebMercator_OpenData/FeatureServer/0/query"
)
URL_HAZARD_FLOOD = (
    f"{ARCGIS_BASE_URL}/OM_Flood_Hazard_WebMercator_OpenData/FeatureServer/0/query"
)
URL_HAZARD_BUSHFIRE = (
    f"{ARCGIS_BASE_URL}/MBRC_PlanningScheme_OM_BushfireHazard/FeatureServer/0/query"
)
URL_HAZARD_STORM_TIDE = (
    f"{ARCGIS_BASE_URL}/"
    "OM_Coastal_Hazard_Storm_Tide_WebMercator_OpenData/FeatureServer/0/query"
)
URL_HAZARD_OVERLAND_FLOW = (
    f"{ARCGIS_BASE_URL}/"
    "OM_Overland_Flow_Path_WebMercator_OpenData/FeatureServer/0/query"
)
URL_HAZARD_LANDSLIDE = (
    f"{ARCGIS_BASE_URL}/"
    "MBRC_PlanningScheme_LandslideHazardOverlay/FeatureServer/0/query"
)
