# City of Moreton Bay for Home Assistant

[![HACS Validation](https://github.com/belikh/ha-moreton-bay/actions/workflows/hacs.yaml/badge.svg)](https://github.com/belikh/ha-moreton-bay/actions/workflows/hacs.yaml)
[![CI](https://github.com/belikh/ha-moreton-bay/actions/workflows/ci.yaml/badge.svg)](https://github.com/belikh/ha-moreton-bay/actions/workflows/ci.yaml)

Home Assistant custom integration for the **City of Moreton Bay** — Queensland, Australia.

Built entirely on **public, token-free** open data feeds (no API keys, no add-ons, no MQTT broker). Point it at any Home Assistant `zone` and it automatically resolves your local property waste schedule, nearest telemetry gauges, emergency warnings, coastal conditions, Seqwater dam levels, planning overlays, and Queensland holidays.

---

## Features

Entities are organized into seven Home Assistant devices per configured zone:

### 1. Waste & Recycling (+ Calendar)
- **Auto-detected from your zone coordinates** (with optional manual address override) using the City of Moreton Bay `MBRC_Waste` dataset (216,000+ properties).
- **Sensors**: Next bin collection, Next recycling collection, Next organics collection, Bin day, This week's bins.
- **Binary sensors**: Put bins out tonight, Recycling out tonight, Organics out tonight.
- **Calendar**: `Waste collection` calendar showing upcoming general waste, recycling, and garden organics collection days.

### 2. Emergency & Road Alerts (+ Map Pins)
- **QFD Bushfire Warnings**: Live Queensland Fire Department bushfire warnings within your configurable bushfire radius (default 25 km), exposed as count sensors, `Bushfire warning nearby` binary sensor, and live **Map (`geo_location`) pins**.
- **Road Closures & QLDTraffic**: Combined City of Moreton Bay road closures and QLDTraffic road condition incidents within your local radius (default 5 km), exposed as count sensors, `Flooded roads nearby` binary sensor, and **Map (`geo_location`) pins**.
- **Disaster Facilities & Sandbags**: Open evacuation centres and sandbag stations (`Open disaster facilities` sensor, `Disaster facilities open` binary sensor, and `Nearest evacuation centre` sensor).

### 3. Live Rain & Creek/River Flood Gauges
- **Nearest Rainfall Gauge**: Live 1-hour and 24-hour rainfall totals (mm), plus 3h / 6h / 12h readings in attributes.
- **Nearest Creek/River Water Level Gauge**: Live water level (m) with minor/moderate/major/extreme flood thresholds, flood margin, and `Local flood alert` binary sensor.

### 4. Coastal & Water (DESI Storm Tides, Wave Buoys & Seqwater Dams)
- **DESI Storm Tides**: Nearest Moreton Bay tide gauge (Scarborough, Donnybrook, Whyte Island, Tangalooma) — `Storm tide level` and `Storm tide residual`.
- **DESI Wave Buoys**: Nearest coastal wave buoy (North Moreton Bay, Woorim, Brisbane Mk4) — significant `Wave height` and `Sea temperature` (with peak wave height, period, and direction attributes).
- **Seqwater Dam Levels**: Current storage percentage for **North Pine**, **Sideling Creek**, **Wivenhoe**, and **Somerset** dams.

### 5. Community & Local Living
- **Development Applications**, **Capital Projects**, and **Planned Burns** within your configured local radius (count sensors with detailed item lists in attributes).
- **Nearest Waste Facility** and **Nearest Dog Park** with distance, suburb, and address attributes.

### 6. Property & Planning Profile
- Spatial lookup of your **Council Division**, **Suburb / District**, **Planning Zone**, and **Planning Scheme Hazard Overlays** (Flood, Bushfire, Storm Tide, Overland Flow, and Landslide).

### 7. Queensland Public & School Holidays (+ Calendar)
- **Binary sensors**: `QLD public holiday` and `QLD school holidays`.
- **Calendar**: `QLD holidays` combining Queensland public holidays (Nager.Date) and Queensland Department of Education state school holiday periods.

---

## Installation (HACS)

1. Open **HACS** in Home Assistant.
2. Open the menu (top right) → **Custom repositories**.
3. Add `https://github.com/belikh/ha-moreton-bay` with category **Integration**.
4. Search for **City of Moreton Bay**, install it, and restart Home Assistant.

---

## Configuration & Options

1. Go to **Settings → Devices & Services → Add Integration** and search for **City of Moreton Bay**.
2. Choose a Home Assistant **Zone** (defaults to `zone.home`), set your **Local radius** (1–50 km, default 5 km) and **Bushfire warning radius** (5–100 km, default 25 km), and leave **Waste address** blank to auto-detect from the zone coordinates (or enter an address manually).
3. On the confirmation screen, verify the matched Council address, bin day, and recycle week — or override the address / continue without a bin schedule.

### Reconfigure & Options

- Use **Reconfigure** from the integration menu to change the zone, radii, or waste address at any time.
- Use **Configure** (Options) to adjust the zone, radii, waste address, or tiered polling intervals:
  - **Emergency & gauges**: 5–60 minutes (default **10 min**)
  - **Coastal storm tides & wave buoys**: 15–180 minutes (default **30 min**; Seqwater dams refresh every 6 h)
  - **Community, waste, property & holidays**: 1–48 hours (default **6 h**)

---

## Example Automations

### Bin-night notification

```yaml
alias: "Moreton Bay — Bin Night Reminder"
trigger:
  - platform: time
    at: "18:00:00"
condition:
  - condition: state
    entity_id: binary_sensor.moreton_bay_waste_put_bins_out_tonight
    state: "on"
action:
  - action: notify.mobile_app_phone
    data:
      title: "Put the bins out tonight"
      message: >-
        Collection tomorrow: {{ states('sensor.moreton_bay_waste_this_week_s_bins') }}
```

### Nearby bushfire or local flood alert

```yaml
alias: "Moreton Bay — Emergency Alert"
trigger:
  - platform: state
    entity_id:
      - binary_sensor.moreton_bay_emergency_bushfire_warning_nearby
      - binary_sensor.moreton_bay_flood_rain_local_flood_alert
    to: "on"
action:
  - action: notify.mobile_app_phone
    data:
      title: "Moreton Bay Emergency Alert"
      message: >-
        {{ trigger.to_state.attributes.friendly_name }} is active.
        Check the Home Assistant map for live incident pins.
```

---

## Data Attribution

This integration is unofficial and is not endorsed by City of Moreton Bay or the Queensland Government.

- **City of Moreton Bay Open Data** (Waste, Rainfall & Water Level Gauges, Road Closures, QLDTraffic Mirror, Disaster Facilities, Sandbag Stations, MyStreet DAs & Capital Projects, Planned Burns, Waste Facilities, Dog Parks, Divisions, Planning Zones & Hazard Overlays) — © City of Moreton Bay, licensed under [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Queensland Fire Department (QFD)** — Live Bushfire Current Incidents GeoJSON feed, © State of Queensland.
- **Queensland Department of Environment, Science and Innovation (DESI)** — Coastal Storm Tide & Wave Buoy 7-day operational CSV datasets, © State of Queensland ([CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
- **Queensland Department of Education** — State school holiday calendar (`.ics`), © State of Queensland.
- **Seqwater** — South East Queensland dam storage levels (`seqwater.com.au/dam-levels`).
- **Nager.Date** — Australian / Queensland public holiday dates (`date.nager.at`).

---

## Development

```bash
uv sync
uv run ruff check .
uv run mypy custom_components tests
uv run pytest
```

## Licence

MIT. See [LICENSE](LICENSE).
