# Fogo em Foco

**A website that turns satellite heat detections into an interactive 3D globe of the world.**

> **Live site:** not published yet. The public URL will be added here once the site is deployed. There is nothing to install or run to visit it: it works in a web browser.

## What you see

Fogo em Foco opens on a 3D globe. Each dot marks a heat detection recorded by a satellite in the last 24 hours.

- **Dot size and color** show the fire radiative power (FRP, in megawatts), a measure of how much energy the detection is radiating. The legend on the page lists the bands.
- **Top-right card** shows the total number of detections worldwide and when the latest one was recorded (São Paulo time).
- **Click any dot** to open its details: FRP, satellite, confidence, detection time and approximate coordinates.
- **Data trivia** at the bottom left rotates through quick facts computed from the current set of detections, such as the highest FRP or how many satellites are reporting.

## Where the data comes from

Detections come exclusively from **[NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/)**, using the VIIRS instruments (375 m) on the NOAA-20 and NOAA-21 satellites. The site's backend validates them and serves them as GeoJSON. The basemap tiles come from **OpenFreeMap**.

The panel also shows an older **daily history for Brazil**, collected from SIPAM/CENSIPAM before the site went global. It is no longer updated and is not comparable to the worldwide count. A global history will replace it.

Once a day, a job stores the previous days' worldwide detections and their totals per country. Country borders come from **[Natural Earth](https://www.naturalearthdata.com/)** (public domain, 1:50m). They are simplified, so a detection very close to a border can be counted in the neighboring country, and the way disputed areas are drawn is theirs, not a position of this project.

A few things worth knowing:

- A **heat detection is not a confirmed fire**. It is a thermal anomaly spotted from orbit.
- The **coordinates are estimates** based on the satellite pixel that recorded the heat.
- FRP is not a measure of fire severity, risk or size.
- The API response is cached for **10 minutes**, and the site loads the latest available data when you open or reload it.

## How it works

```mermaid
flowchart LR
    A[NASA FIRMS API] --> B[Backend adapter]
    B --> C[Validated worldwide GeoJSON]
    C --> D[Interactive 3D globe in the browser]
    E[OpenFreeMap tiles] --> D
```

| Layer | What it does | Built with |
|---|---|---|
| Frontend | Renders the globe, points, legend and detail card | React, TypeScript, MapLibre GL JS |
| Backend | Fetches FIRMS data, validates it, serves compressed GeoJSON | FastAPI (Python) |
| Packaging | One container serves the website and the API from the same address | Docker |

## Project links

- Organization: [Fogo-em-Foco](https://github.com/Fogo-em-Foco)
- Repository: [Fogo-em-Foco/fogoemfoco](https://github.com/Fogo-em-Foco/fogoemfoco)
- Live site: not published yet

## Note on the interface

The website is in Brazilian Portuguese for now; English is planned. This README is in English for an international audience.
