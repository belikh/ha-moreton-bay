# City of Moreton Bay

Home Assistant integration for the City of Moreton Bay, Queensland. All feeds are public and token-free, so you need no API keys, add-ons, or MQTT broker.

## What you get

- **Waste**: next general waste, recycling, and garden organics dates, bin day, this week's bins, put-out-tonight alerts, and the `Waste collection` calendar.
- **Emergency**: live QFD bushfire warnings, Council road closures and QLDTraffic incidents, open disaster and sandbag facilities, nearest evacuation centre, and dynamic map pins.
- **Flood and rain**: nearest Council rainfall gauge (1 h and 24 h totals) and creek or river water-level gauge with flood thresholds and `Local flood alert`.
- **Coast and water**: nearest QLD DESI storm-tide gauge, wave buoy, and Seqwater dam levels (North Pine, Sideling Creek, Wivenhoe, Somerset).
- **Community**: nearby development applications, capital projects, planned burns, nearest waste facility, and nearest off-leash dog park.
- **Property**: Council division, suburb, planning zone, and hazard overlays (flood, bushfire, storm tide, overland flow, landslide).
- **Holidays**: `QLD public holiday`, `QLD school holidays` (filtered to `School Holidays` periods), and the `QLD holidays` calendar.

## Setup

1. Install **City of Moreton Bay** from HACS and restart Home Assistant.
2. Open **Settings > Devices & Services > Add integration** and pick **City of Moreton Bay**.
3. Pick your Home Assistant zone, radii, and optional waste address, then confirm the matched Council schedule.

You can adjust the zone, radii, address, and polling intervals anytime under **Configure** or **Reconfigure**. Full documentation is in [README.rst](https://github.com/belikh/ha-moreton-bay#readme).
