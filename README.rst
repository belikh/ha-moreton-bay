.. raw:: html

   <p align="right">
     <picture>
       <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/graphics/logo/jupiter-logo-dark.svg">
       <img alt="jupiter.au" src="https://raw.githubusercontent.com/belikh/design/latest/packages/graphics/logo/jupiter-logo-light.svg" width="260">
     </picture>
   </p>

   <h1>City of Moreton Bay</h1>

.. meta::
   :description: Home Assistant integration for the City of Moreton Bay, Queensland: waste and recycling calendars, live rainfall and creek flood gauges, QFD bushfire warnings, road closures, DESI storm tides and wave buoys, Seqwater dams, property overlays, and QLD holidays.

Home Assistant integration for the **City of Moreton Bay**, Queensland. Every feed is public and token-free, with no API keys, add-ons, or MQTT broker.

`Install`_ · `Configuration`_ · `Entities`_ · `Automations`_ · `Develop`_

|

.. raw:: html

   <p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-dark.svg"><img alt="" src="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-light.svg" width="50%"></picture></p>

Install
-------

1. In HACS, add a custom repository: ``https://github.com/belikh/ha-moreton-bay``, type **Integration**.
2. Install **City of Moreton Bay** and restart Home Assistant.
3. Go to **Settings > Devices & Services > Add integration** and pick **City of Moreton Bay**.

|

Configuration
-------------

Setup is a two-step flow with native **Reconfigure** and **Options** support.

.. list-table::
   :header-rows: 1

   * - Step
     - Fields
   * - |pin-l| |pin-d| Location
     - Home Assistant zone (default ``zone.home``), local search radius (1–50 km, default 5 km), bushfire warning radius (5–100 km, default 25 km), and optional manual waste address (leave blank to auto-detect from zone coordinates).
   * - |check-l| |check-d| Confirm
     - Review the matched Council address, bin day, and recycle week, or override the address / continue without a bin schedule.

Adjust zone, radii, address, or tiered polling intervals (Emergency: 10 min, Coastal: 30 min, Community/Waste: 6 h) anytime under **Configure** or **Reconfigure**.

|

Entities
--------

Entities are grouped into 7 Home Assistant service devices:

.. list-table::
   :header-rows: 1

   * - Device
     - Platforms
     - What you get
   * - |calendar-l| |calendar-d| Waste
     - sensor, binary_sensor, calendar
     - Next bin / recycling / garden organics collection dates, bin day, this week's bins, put-bins-out-tonight alerts, and ``Waste collection`` calendar (``MBRC_Waste``).
   * - |alert-l| |alert-d| Emergency
     - sensor, binary_sensor, geo_location
     - Live QFD bushfire warnings, Council road closures + QLDTraffic mirror, open disaster/sandbag facilities, nearest evacuation centre, and dynamic **Map pins** for active fires & road incidents.
   * - |block-l| |block-d| Flood & Rain
     - sensor, binary_sensor
     - Nearest Council rainfall gauge (1h / 24h mm + 3h/6h/12h attributes) and creek/river water-level gauge (m, flood thresholds, margin, ``Local flood alert``).
   * - |refresh-l| |refresh-d| Coast & Water
     - sensor
     - Nearest QLD DESI storm-tide gauge (Scarborough, Donnybrook, Whyte Island, Tangalooma: tide and storm surge residual), wave buoy (Woorim, North Moreton Bay, Brisbane Mk4: wave height and sea temp), and Seqwater dam levels (North Pine, Sideling Creek, Wivenhoe, Somerset).
   * - |file-l| |file-d| Community
     - sensor
     - Nearby development applications (MyStreet), capital projects, planned burns, nearest waste facility, and nearest off-leash dog park.
   * - |home-l| |home-d| Property
     - sensor
     - Council division, suburb/district, planning zone, and planning-scheme hazard overlays (flood, bushfire, storm tide, overland flow, landslide).
   * - |bell-l| |bell-d| Holidays
     - binary_sensor, calendar
     - ``QLD public holiday``, ``QLD school holidays``, and combined ``QLD holidays`` calendar (Nager.Date + QLD Department of Education ICS).

.. raw:: html

   <table>
     <tr align="left"><th>Note</th></tr>
     <tr><td>

General waste is weekly; recycling and garden organics alternate fortnightly (``WEEK 1`` / ``WEEK 2``). Public-holiday bin shifts are not modelled separately. Queensland school-holiday parsing keeps ``School Holidays`` periods only and drops public-holiday and student-free entries from the Department of Education ICS feed. Transient HTTP 429 and 5xx failures retry with exponential backoff.

.. raw:: html

   </td></tr>
   </table>

|

Automations
-----------

.. code-block:: yaml

   alias: "Moreton Bay: Bin Night Reminder"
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
         message: "Collection tomorrow: {{ states('sensor.moreton_bay_waste_this_week_s_bins') }}"

.. code-block:: yaml

   alias: "Moreton Bay: Emergency Alert"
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
         message: "{{ trigger.to_state.attributes.friendly_name }} is active."

|

Develop
-------

.. code-block:: sh

   uv sync
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy custom_components tests
   uv run pytest

The ``ci``, ``hacs``, and ``hassfest`` workflows in ``.github/workflows/`` validate linting, formatting, typing, JSON and translation parity, tests, HACS, and Home Assistant compliance on GitHub.

|

.. raw:: html

   <p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-dark.svg"><img alt="" src="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-light.svg" width="50%"></picture></p>

Licence
-------

MIT. Unofficial; not endorsed by City of Moreton Bay or the Queensland Government.
Data: City of Moreton Bay Open Data (CC BY 4.0), Queensland Fire Department (QFD), Queensland DESI Storm Tides & Wave Buoys (CC BY 4.0), Queensland Department of Education, Seqwater, and Nager.Date.

|

.. raw:: html

   <p align="right"><sub>jupiter.au</sub></p>

.. |pin-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/pin-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |pin-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/pin-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |home-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/home-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |home-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/home-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |check-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/check-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |check-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/check-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |database-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/database-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |database-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/database-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |calendar-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/calendar-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |calendar-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/calendar-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |refresh-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/refresh-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |refresh-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/refresh-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |bell-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/bell-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |bell-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/bell-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |file-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/file-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |file-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/file-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |block-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/block-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |block-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/block-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |alert-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/alert-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |alert-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/alert-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
