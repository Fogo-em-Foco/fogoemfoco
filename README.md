# Fire in Focus

*Fogo em Foco, in Portuguese.*

**A website that turns satellite heat detections into an interactive 3D globe of the world.**

> **Live site:** [fireinfocus.ferds.dev](https://fireinfocus.ferds.dev) in English, [fogoemfoco.ferds.dev](https://fogoemfoco.ferds.dev) in Portuguese. There is nothing to install: it works in a web browser.

![The globe with the detections of 25 December 2026](images/detections.jpg)

## What you see

Fire in Focus opens on a 3D globe. Each dot marks a heat detection recorded by a satellite on the chosen day, today by default. Days follow UTC.

- **Dot size and color** show the fire radiative power (FRP, in megawatts), a measure of how much energy the detection is radiating. The legend on the page lists the bands.
- **The row of icons** on the left (at the bottom on phones) opens one small panel at a time; click the same icon to close it. The first one, open by default on computers, shows the current time, the total number of detections worldwide and, for today, when the latest one was recorded (UTC, with GMT-3 as a reference). A dot on an icon means that its layer is on. The sun or moon button switches between the light theme, the default, and the dark one, and the browser remembers the choice.
- **The day bar** goes from today back to the previous 29 days: drag it and release to load that day.
- **Show dots on the globe**, a switch in the same panel, hides or shows the detections. The totals stay.
- **Click any dot** to open its details: FRP, satellite, confidence, day or night, detection time and approximate coordinates.
- **Satellite tracks**, off by default, draw where NOAA-20 and NOAA-21 passed: the last orbit with the satellites moving for today, or every orbit of a past day. Positions are calculated from the orbits published by [CelesTrak](https://celestrak.org/) and are approximate.
- **Wind**, off by default, shows the wind 10 m above the ground as thin moving lines, brighter where it is stronger, over a light color that only appears from 15 km/h and is full at 50 km/h: the forecast for the current hour, or the estimate for 12:00 UTC of a past day. It comes from NOAA's [GFS model](https://registry.opendata.aws/noaa-gfs-bdp-pds/), whose latest run can be some hours old, with one point per degree (about 110 km), so it is not the exact wind at a detection. The movement is sped up to be visible, in proportion to the wind; up close, zooming in no longer makes it faster. The look follows [earth.nullschool.net](https://earth.nullschool.net), with values from its [open-source code](https://github.com/cambecc/earth) (MIT). With reduced motion on in the device or browser, the wind stays off and a short notice explains how to turn that option off.
- **Forecast** of the next three days, experimental and off by default, is not on the public site yet: it only appears on preview deployments until the [final test](#forecast-experimental-not-on-the-public-site-yet).
- **Facts and countries** have a panel each. Up to 20 facts, such as the highest FRP or the share recorded at night, take turns; click or tap the right or left half of the card for the next or previous one. The countries panel lists the five countries or territories with the most detections. Everything is calculated from the detections of the day on screen, so today's numbers change as new data arrives. The ranking counts detections, not burned area.
- **English or Portuguese**, one address each: fireinfocus.ferds.dev and fogoemfoco.ferds.dev. The language button leads to the other one, on the same day. A day has its own address, such as `fireinfocus.ferds.dev/en/20122026` (DDMMYYYY). On preview deployments and locally, both languages share one address, at `/en/` and `/pt/`.

![The wind layer: moving lines over a light color where the wind is stronger](images/wind.jpg)

## Where the data comes from

Detections come exclusively from **[NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/)**, using the VIIRS instruments (375 m) on the NOAA-20 and NOAA-21 satellites. The site's backend validates them and serves them as GeoJSON. Borders and names come from **[Mapbox](https://www.mapbox.com/)**, with OpenStreetMap data. The Earth picture is NASA's **[Blue Marble: Next Generation](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry)** (December 2004), a fixed image served by the site itself. Closer in, it gives way to NASA's Landsat mosaic of 2000 (30 m), loaded as fixed tiles from **[NASA GIBS](https://nasa-gibs.github.io/gibs-api-docs/)**. Neither is live, and neither shows the Earth as it is today.

Once a day, a job stores the previous days' worldwide detections and their totals per country. Past days on the site come from this copy, or from NASA FIRMS if one is missing. Country borders come from **[Natural Earth](https://www.naturalearthdata.com/)** (public domain, 1:50m). They are simplified, so a detection very close to a border can be counted in the neighboring country, and the way disputed areas are drawn is theirs, not a position of this project.

A few things worth knowing:

- A **heat detection is not a confirmed fire**. It is a thermal anomaly spotted from orbit.
- The **coordinates are estimates** based on the satellite pixel that recorded the heat.
- FRP is not a measure of fire severity, risk or size.
- Today starts at 00:00 UTC (21:00 in GMT-3), so the globe is nearly empty in the first hours of the day.
- The API response is cached for **10 minutes**, and today's data is refreshed on the page at the same pace. Past days are also kept on Vercel's network: for a day once they are final, for 10 minutes while the daily job may still update them (an expired copy can be shown once while a new one is fetched).

## How it works

```mermaid
flowchart LR
    subgraph Sources
        A[NASA FIRMS<br>detections]
        F[CelesTrak<br>orbits]
        G[NOAA GFS<br>wind and weather]
    end
    subgraph Vercel
        J[Two daily jobs]
        B[FastAPI backend]
    end
    M[Offline study in ml/<br>trains the models] -- frozen models --> J
    A & G --> J
    J -- past days and forecasts --> H[(Postgres)]
    A & F & G --> B
    H --> B
    B --> D[3D globe<br>in the browser]
    E[Mapbox and<br>NASA imagery] --> D
```

| Layer | What it does | Built with |
|---|---|---|
| Frontend | Renders the globe, points, legend and detail card | React, TypeScript, Mapbox GL JS |
| Backend | Fetches and validates detections, orbits and wind; counts countries; serves compressed data | FastAPI (Python) |
| Storage | Keeps the last 35 days of detections, the daily totals, and the experimental forecast with its own inputs | Postgres (Supabase) |
| Hosting | Serves the website and the API from the same address, with two daily jobs | Vercel; a Docker image also works |

## Forecast (experimental, not on the public site yet)

The [`ml/`](ml/README.md) folder holds an offline study: can we estimate where the satellites will record a new detection on the next UTC day? It uses H3 hexagons, LightGBM, two years of NASA FIRMS detections and NOAA weather forecasts issued the day before. [The latest report](ml/INPUTS.md) compares every test so far, and [another one](ml/AHEAD.md) measures how much is lost by looking further ahead. The final test has not been run yet.

Once a day, a second job stores a forecast of the day that has just started and of each of the next three, with one model per day. The screen shows only the next three: tomorrow comes first. A stored forecast never changes, so it can be checked later. On preview deployments, the globe can show it as violet hexagons, lighter where the chance is higher; while it is on, the detections only appear up close. To see it locally, run the API with `FORECAST_LAYER=on` and the Vite dev server. It is a forecast of satellite detections, not of fire and not a fire risk.

![The experimental forecast for 27 December 2026, on a local copy of the site](images/forecast.jpg)

## Project links

- Organization: [Fogo-em-Foco](https://github.com/Fogo-em-Foco)
- Repository: [Fogo-em-Foco/fire-in-focus](https://github.com/Fogo-em-Foco/fire-in-focus)
- Live site: [fireinfocus.ferds.dev](https://fireinfocus.ferds.dev) (English), [fogoemfoco.ferds.dev](https://fogoemfoco.ferds.dev) (Portuguese)

## Note on the interface

The website is available in English and Brazilian Portuguese. This README is in English for an international audience.
