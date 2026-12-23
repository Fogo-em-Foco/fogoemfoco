# Fogo em Foco

**A website that turns satellite heat detections into an interactive 3D globe of the world.**

> **Live site:** not published yet. The public URL will be added here once the site is deployed. There is nothing to install or run to visit it: it works in a web browser.

## What you see

Fogo em Foco opens on a 3D globe. Each dot marks a heat detection recorded by a satellite in the last 24 hours.

- **Dot size and color** show the fire radiative power (FRP, in megawatts), a measure of how much energy the detection is radiating. The legend on the page lists the bands.
- **The side panel** shows the total number of detections worldwide and when the latest one was recorded (UTC). It can be closed, and starts closed on phones.
- **Click any dot** to open its details: FRP, satellite, confidence, day or night, detection time and approximate coordinates.
- **Data facts** in the panel rotate through quick facts computed from the current set of detections, such as the highest FRP or the share recorded at night.
- **English or Portuguese**, at `/en/` and `/pt/`. The root address opens in English.

## Where the data comes from

Detections come exclusively from **[NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/)**, using the VIIRS instruments (375 m) on the NOAA-20 and NOAA-21 satellites. The site's backend validates them and serves them as GeoJSON. Borders and names come from **[Mapbox](https://www.mapbox.com/)**, with OpenStreetMap data. The Earth picture is NASA's **[Blue Marble: Next Generation](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry)** (December 2004), a fixed image served by the site itself. Closer in, it gives way to NASA's Landsat mosaic of 2000 (30 m), loaded as fixed tiles from **[NASA GIBS](https://nasa-gibs.github.io/gibs-api-docs/)**. Neither is live, and neither shows the Earth as it is today.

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
    E[Mapbox basemap] --> D
```

| Layer | What it does | Built with |
|---|---|---|
| Frontend | Renders the globe, points, legend and detail card | React, TypeScript, Mapbox GL JS |
| Backend | Fetches FIRMS data, validates it, serves compressed GeoJSON | FastAPI (Python) |
| Packaging | One container serves the website and the API from the same address | Docker |

## Project links

- Organization: [Fogo-em-Foco](https://github.com/Fogo-em-Foco)
- Repository: [Fogo-em-Foco/fogoemfoco](https://github.com/Fogo-em-Foco/fogoemfoco)
- Live site: not published yet

## Note on the interface

The website is available in English and Brazilian Portuguese. This README is in English for an international audience.
