# Fogo em Foco

**A satellite-powered website that turns heat detections into an interactive 3D globe of fires across Brazil.**

> **Live site:** not published yet. The public URL will be added here once the site is deployed. There is nothing to install or run to visit it: it works in a web browser.

## What you see

Fogo em Foco opens on a 3D globe centered on Brazil. Each dot marks a heat detection recorded by a satellite in the last 24 hours.

- **Dot size and color** show the fire radiative power (FRP, in megawatts), a measure of how much energy the detection is radiating. The legend on the page lists the bands.
- **Top-right card** shows the total number of detections, the state with the most detections, and when the latest one was recorded (São Paulo time).
- **Click any dot** to open its details: state, FRP, satellite, confidence, detection time and approximate coordinates.
- **Data trivia** at the bottom left rotates through quick facts computed from the current set of detections, such as the highest FRP or how many satellites are reporting.

## Where the data comes from

Detections come exclusively from the public **SIPAM/CENSIPAM** API (the satellite heat-focus service of Brazil's Amazon Protection System). The site's backend filters the results to Brazil and normalizes them for the map. The basemap tiles come from **OpenFreeMap**.

The panel also shows the **last 30 days**: a once-a-day job stores how many detections SIPAM/CENSIPAM recorded in Brazil on each São Paulo calendar day. These daily totals can differ from the rolling 24-hour count on the map.

A few things worth knowing:

- A **heat detection is not a confirmed fire**. It is a thermal anomaly spotted from orbit.
- The **coordinates are estimates** based on the satellite pixel that recorded the heat.
- FRP is not a measure of fire severity, risk or size.
- The API response is cached for **5 minutes**, and the site loads the latest available data when you open or reload it.

## How it works

```mermaid
flowchart LR
    A[SIPAM/CENSIPAM API] --> B[Backend adapter]
    B --> C[Filtered to Brazil and normalized]
    C --> D[Interactive 3D globe in the browser]
    E[OpenFreeMap tiles] --> D
```

| Layer | What it does | Built with |
|---|---|---|
| Frontend | Renders the globe, points, legend and detail card | React, TypeScript, MapLibre GL JS |
| Backend | Fetches SIPAM data, validates and filters it, serves a compact JSON API | FastAPI (Python) |
| Packaging | One container serves the website and the API from the same address | Docker |

## Project links

- Organization: [Fogo-em-Foco](https://github.com/Fogo-em-Foco)
- Repository: [Fogo-em-Foco/fogoemfoco](https://github.com/Fogo-em-Foco/fogoemfoco)
- Live site: not published yet

## Note on the interface

The website is in Brazilian Portuguese, since its audience is people following fires in Brazil. This README is in English for an international audience.
