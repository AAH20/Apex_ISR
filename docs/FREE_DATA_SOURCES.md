# Free APIs & Data Sources for ARGOS ATLAS, God's Eye View and OSIRIS

Research snapshot: **2026-12-19** · Catalog: [`free-data-sources.json`](free-data-sources.json) (104 sources) · Live probe: [`free-data-sources-probe.json`](free-data-sources-probe.json) (44/47 keyless endpoints returned HTTP 200)

This file answers one question: **which free APIs and public data sources power (or could power) the competitor projects — and what should Apex ISR wire next?**

- It maps every major layer of **ARGOS ATLAS**, **God's Eye View** and **OSIRIS (Osiris Live)** to concrete free sources.
- It records auth model, free limits, licence/commercial constraints, competitor usage and a dated reachability probe for keyless endpoints.
- It is honest about what is *not* free: global live AIS, high-resolution/SAR imagery, Forbes/private-wealth data, Liveuamap items, 200k-camera aggregation.

## The three competitors

| Project | What it is | Named sources / layers |
|---|---|---|
| [ARGOS ATLAS](https://argosatlas.com) | Free account, browser map; 233k+ public cameras, ADS-B flights, AIS ships, 16+ frontlines, verified events, sanctions, infrastructure, AI intelligence, VIP/companies, live hazards. | Official camera portals (DOTs/mobility), OpenStreetMap, Natural Earth, OurAirports, GeoConfirmed, GDELT, UCDP, USGS, NASA, WHO, World Bank, OFAC/EU/UK/Canada sanctions lists |
| [God's Eye View](https://godseyeview.ai) · [repo](https://github.com/bilawalsidhu/gods-eye-view) | MIT open-source 3D globe; keyless by default; 15+ live layers incl. flights, ships, satellites, hazards, weather, cameras, transit, radio, launches, street-level imagery; MCP server. | CelesTrak, adsb.lol, OpenSky, AISStream, USGS, NASA FIRMS, NASA GIBS, Element 84 Earth Search, NOAA (GFS, nowCOAST, NHC), ECMWF Open Data, Launch Library 2, OurAirports, natural earth / OSM / Esri, city/state DOT cameras, Radio Browser, GBFS, GDELT, Open-Meteo, OpenAQ |
| [OSIRIS (Osiris Live)](https://osirisai.live) · [repo](https://github.com/simplifaisoul/osiris) | MIT Next.js real-time OSINT dashboard; ~71 keyless HTTP endpoints; RECON tools; flights, CCTV, seismic, fires, weather, satellites, cyber, crypto, sanctions; 15 conflict zones; 23 news streams. | OpenSky, N2YO, USGS, NASA FIRMS, NASA EONET, GDACS, CCTV agency portals (TfL, WSDOT, Caltrans, ODOT, MDOT, TxDOT, HK, Taiwan, NZTA, Rijkswaterstaat), OpenSanctions, NVD, blockstream.info, Blockscout, GDELT |

## Feature → source map

Legend: **ARGOS** = ARGOS ATLAS · **GEV** = God's Eye View · **OSIRIS** = OSIRIS (Osiris Live).

| Layer | ARGOS ATLAS | God's Eye View | OSIRIS | Free sources we can use |
|---|---|---|---|---|
| Live flights / military / ADS-B | ADS-B network aggregate | OpenSky + adsb.lol (+adsbdb, Planespotters) | OpenSky | OpenSky (non-commercial), adsb.lol (ODbL, keyless), adsbdb, FAA NAS, OurAirports |
| Ships / AIS | AIS aggregate + sanctioned vessels | AISStream (closing 31 Dec 2026) + EMODnet shipwrecks | Static ports/chokepoints + optional AISStream | AISHub (contributor feed), Digitraffic AIS (FI), NOAA MarineCadastre (US), EMODnet, GFW, NGA WPI |
| Satellites / passes / space weather | ISS + satellite passes | CelesTrak (+ SeeSat-L classified), Launch Library 2 | N2YO + NOAA SWPC | CelesTrak, Space-Track, N2YO, Where the ISS at?, TLE API, NOAA SWPC, Launch Library 2 |
| Cameras / CCTV | 233k official portals | ~7.3k across 20+ DOT/city portals | 17k+ across TfL/WSDOT/Caltrans/TxDOT/HK/Taiwan/NZTA/Rijkswaterstaat | TfL (free key), Caltrans (keyless), WSDOT (free key), TxDOT, NYC DOT (agreement), HK/Singapore open data, NSW, DriveBC, Ontario 511, Digitraffic FI, Windy Webcams (free tier), YouTube API |
| Verified conflict events | GeoConfirmed; 16+ frontlines; UCDP history | GDELT events (+ Liveuamap paid) | 15 curated zones + GDELT + news feeds | GeoConfirmed (keyless), GDELT (keyless, cite), UCDP (token), ACLED (non-commercial), ReliefWeb (appname), GDACS |
| Fires | NASA FIRMS | NASA FIRMS | NASA FIRMS | NASA FIRMS (free MAP_KEY, 5k/10 min) |
| Earthquakes / hazards | USGS, GDACS, NHC, WHO | USGS, GDACS, NHC/JTWC, GDACS/EONET | USGS, NASA EONET, GDACS | USGS GeoJSON, NASA EONET, GDACS, NOAA NHC, WHO DON API, JTWC RSS |
| Weather / wind / radar / clouds | Official weather warnings | NOAA GFS, ECMWF IFS, NOAA nowCOAST, NHC/CPHC, JTWC | NASA EONET, severe events | Open-Meteo (non-commercial), NWS API, NOAA GFS, ECMWF Open Data, nowCOAST, NHC, GDACS |
| Air quality | — | OpenAQ / EEA | — | Open-Meteo Air Quality (non-commercial), OpenAQ (free key), EEA |
| Sanctions & entities | OFAC, EU, UK, Canada lists | — | OpenSanctions (OFAC mirror) | OFAC SDN, UN, UK OFSI, EU consolidated, Canada, OpenSanctions (CC BY-NC), GLEIF, SEC EDGAR, Companies House |
| Infrastructure | OSM, Natural Earth, OurAirports, power plants (WRI), ports, data centres, dams, submarine cables | OSM, Natural Earth, Esri | static zones only | OSM/Overpass (ODbL), WRI GPPT (CC BY 4.0), GEM, GRanD, OurAirports, NGA WPI, OSM cables / TeleGeography (non-commercial) |
| People / companies / markets | Forbes net worth, company list, jets/yachts, stock quotes | — | — | No free Forbes API — use GLEIF, SEC EDGAR, Companies House, World Bank, Wikidata + free market tiers (Alpha Vantage/Finnhub) |
| Street-level imagery / recent satellite | — (cameras only) | Mapillary, KartaView, Panoramax, Google Street View; Sentinel-2 via Earth Search | — | Mapillary (free token, CC BY-SA), KartaView, Panoramax, Wikimedia Commons, NASA GIBS, Element 84 Earth Search, Copernicus CDSE |
| Transit / bikes / routing / radio | — | GBFS, agency GTFS-RT, Valhalla (FOSSGIS), Radio Browser | — | GBFS, GTFS-RT agency feeds, Valhalla FOSSGIS, OSRM demo, Photon, Radio Browser |
| Cyber / OSINT recon | — | — | NVD, OFAC, OpenSanctions, blockstream.info, Blockscout, custom scanner | NVD, CISA KEV, FIRST EPSS, Shodan InternetDB, crt.sh, RDAP, RIPEstat, DoH, GitHub API, OTX, URLScan, abuse.ch, VirusTotal (NC) |
| AI analyst / voice | ARGOS AI (proprietary) | OpenAI / Gemini (metered) | Bring-your-own key (OpenAI, Anthropic, Gemini, OpenRouter, Groq, ...) | Gemini free tier, Groq free tier, OpenRouter `:free` models, local Ollama/llama.cpp/whisper.cpp |

## Master catalog

`Auth` is what you must do to use the source; `Status` is from the keyless probe run on 2026-12-19 (see [Probe results](#probe-results)). Limits are as published at check time — re-verify before relying on them.

### Orbital & space (19)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [CelesTrak GP Data (TLE / OMM JSON / SATCAT)](https://celestrak.org/NORAD/elements/) | none | Keyless; JSON, TLE, OMM and SATCAT formats; groups (stations, Starlink, GPS, ...). No published quota; cache TLEs and do not hot-loop | US Government-origin data; no licence asserted; cite CelesTrak (Dr T.S. Kelso) · yes (attribution) | GEV, Apex ISR | **verified live** |
| [Space-Track.org API (TLE, SATCAT, CDM, decay)](https://www.space-track.org/documentation) | free account | Free account with API access. Rate-limited per account; use a descriptive user agent and one session | Space-Track / USSTRATCOM usage agreement (registration required; redistribution terms) · review terms | — | documented |
| [N2YO REST API v1](https://www.n2yo.com/api/) | free key | Free API key from the profile page. Free per-hour limits by verb: TLE 1,000; positions 1,000; visual passes 100; radio passes 100; above 100 | N2YO API terms (free tier; higher/commercial volume by arrangement) · review terms | OSIRIS | documented |
| [Where the ISS at? API](https://wheretheiss.at/w/developer) | none | Keyless JSON (ISS + other catalog objects). Public API; be polite, no stated hard quota | Free API (TLEs via CelesTrak); no formal licence · yes | — | **verified live** |
| [TLE API (ivanstanojevic.me)](https://tle.ivanstanojevic.me/) | none | Keyless JSON/TLE for any NORAD id. Public; no stated quota; CelesTrak-sourced | CelesTrak-derived data; keep attribution · yes (attribution) | — | **verified live** |
| [The Space Devs — Launch Library 2 (v2.3.0)](https://thespacedevs.com/llapi) | none | Keyless REST API for launches, astronauts, stations, events. 15 calls/hour anonymous; use lldev.thespacedevs.com for development; paid token raises limits | The Space Devs terms of use (attribution; data may be shared) · yes (attribution) | GEV | **verified live** |
| [NASA FIRMS Active Fire Data API](https://firms.modaps.eosdis.nasa.gov/api/) | free key | Free MAP_KEY by email; VIIRS/MODIS area + country CSV/JSON APIs. 5,000 transactions per 10 minutes per MAP_KEY | NASA data, public domain; attribution requested · yes | ARGOS, GEV, OSIRIS | documented |
| [NASA EONET Natural Events API v3](https://eonet.gsfc.nasa.gov/docs/v3) | none | Keyless JSON (wildfires, storms, volcanoes, icebergs, ...). No published quota; cache category/event IDs | NASA public domain · yes | OSIRIS | **verified live** |
| [NOAA SWPC Space Weather JSON feeds](https://services.swpc.noaa.gov/) | none | Keyless JSON (planetary K-index, solar wind, flares, ...). No key; poll no more than once per minute | NOAA public domain · yes | OSIRIS | **verified live** |
| [USGS Earthquake Catalog API / GeoJSON feeds](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php) | none | Keyless GeoJSON real-time feeds (M2.5+, all day/week/month) plus query API. No key; cache feeds; comma-separated requests | USGS public domain · yes | ARGOS, GEV, OSIRIS | **verified live** |
| [NOAA NHC / CPHC Tropical Cyclone feeds](https://www.nhc.noaa.gov/) | none | Keyless JSON (CurrentStorms.json) + GIS MapServer (cones, tracks, warnings). No key; cache; refresh every few minutes | NOAA/NWS public data · yes | GEV, ARGOS | **verified live** |
| [Joint Typhoon Warning Center RSS / TCW / KMZ](https://www.metoc.navy.mil/jtwc/jtwc.html) | none | Keyless RSS warnings + per-storm .tcw and .kmz. Public US Navy site; poll RSS | US Government work · yes | GEV | documented |
| [NASA GIBS imagery tiles (WMTS)](https://www.earthdata.nasa.gov/eosdis/science-system-description/eosdis-components/gibs) | none | Keyless WMTS tiles and Worldview snapshots (MODIS, VIIRS, IMERG, ...). No key; cache tiles; follow GIBS best practices (no bulk crawling) | NASA public domain · yes | GEV | **verified live** |
| [Element 84 Earth Search STAC (AWS Open Data, Sentinel-2)](https://earth-search.aws.element84.com/v1) | none | Keyless STAC search and COG assets for Sentinel-2 L2A. No key; use bbox/date filters; cache presigned URLs | Copernicus Sentinel data, free with attribution · yes (attribution) | GEV | **verified live** |
| [Copernicus Data Space Ecosystem (Sentinel Hub, openEO, S3, STAC)](https://dataspace.copernicus.eu/) | free account | Free account with monthly quotas for Sentinel Hub, openEO, S3/OData/STAC. Monthly quotas per account (requests, processing units, transfer); see Quotas page | Copernicus Sentinel data; free with attribution · yes (attribution) | GEV | documented |
| [ECMWF Open Data (IFS forecasts)](https://www.ecmwf.int/en/forecasts/datasets/open-data) | none | Keyless GRIB2/NetCDF from data.ecmwf.int and cloud mirrors. No key; byte-range GRIB reads recommended | CC BY 4.0 + ECMWF Terms of Use · yes (attribution) | GEV | documented |
| [NOAA GFS on AWS Open Data / NOMADS](https://registry.opendata.aws/noaa-gfs-bdp-pds/) | none | Keyless GRIB2 (S3 byte-range or NOMADS). No key; use byte-range reads and cache | NOAA public domain · yes | GEV | documented |
| [NOAA nowCOAST observations WMS (radar, satellite, lightning)](https://nowcoast.noaa.gov/) | none | Keyless WMS/WMTS: MRMS radar, GOES satellite clouds, lightning density. No key; refresh layer metadata per TTL and cache exact-time images | NOAA public domain (some products derived from licensed data; see product notes) · yes | GEV | **verified live** |
| [NASA ISSLive telemetry (Lightstreamer public stream)](https://isslive.com/) | none | Keyless public ISS telemetry via Lightstreamer (adapter set ISSLIVE). Public; keep one connection; not an official operations feed | NASA public data; no terms published for the feed · yes | GEV | documented |
### Weather & hazards (4)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [Open-Meteo Weather + Air Quality API](https://open-meteo.com/en/docs) | none | Keyless forecasts, historical weather, air quality (CAMS), marine, flood APIs. Free non-commercial: <10,000 calls/day, <5,000/hour, <600/minute | CC BY 4.0 data licence; free tier non-commercial only (commercial subscription for commercial use) · non-commercial only | GEV | **verified live** |
| [US National Weather Service API (api.weather.gov)](https://www.weather.gov/documentation/services-web-api) | none | Keyless JSON/GeoJSON: alerts, forecasts, observations, radar stations. User-Agent with contact required; be polite; no bulk scraping | US Government public domain · yes | ARGOS ATLAS (warnings), GEV | **verified live** |
| [GDACS disaster alerts API (UN OCHA / EC JRC)](https://www.gdacs.org/) | none | Keyless JSON feeds (earthquakes, floods, cyclones, droughts, wildfires). No key; cache; global multi-hazard alerts | GDACS / EU JRC data, attribution required · yes (attribution) | OSIRIS | **verified live** |
| [WHO Disease Outbreak News API / web](https://www.who.int/emergencies/disease-outbreak-news) | none | Keyless JSON endpoint (OData-style) and web archive. No key; be polite | WHO content terms (attribution; verify reuse conditions) · review terms | ARGOS | **verified live** |
### Aviation (ADS-B) (6)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [OpenSky Network REST API](https://openskynetwork.github.io/opensky-api/rest.html) | free account | Free account; OAuth2 client credentials (since Mar 2025); anonymous state access still works reduced. Anonymous: latest states only, 10 s resolution; authenticated: states up to 1 h back, 5 s resolution; credit-metered (area/query dependent) | Non-commercial research/education data licence; commercial use requires OpenSky data licence · non-commercial only | GEV, OSIRIS | **verified live** |
| [adsb.lol Open Data API](https://www.adsb.lol/docs/open-data/api) | none | Keyless REST/JSON; optional free API key raises limits. Keyless: 500 requests/day/IP; free key raises; feeder key raises further; daily archive free | ODbL 1.0 · yes (share-alike) | GEV | **verified live** |
| [adsbdb aircraft / route enrichment API](https://www.adsbdb.com/) | none | Keyless aircraft metadata by ICAO hex and callsign route lookups. No published quota; GEV caps to ~4 in-flight requests and caches 24 h | No general licence; route data requires permission (D. Taylor / J. Mason); best-effort · review terms | GEV | documented |
| [FAA NAS Status API (airport/airspace status)](https://nasstatus.faa.gov/) | none | Keyless XML status feed (ground stops, delays, closures). No key; cache; US only | FAA / US Government public domain · yes | — | **verified live** |
| [OurAirports open data (airports, runways, navaids)](https://ourairports.com/data/) | none | Keyless CSV downloads (~48k airports, runways, navaids). No key; download static CSV and refresh periodically | Public domain · yes | ARGOS, GEV | **verified live** |
| [Planespotters.net photo API](https://www.planespotters.net/photo/api) | none | Keyless thumbnails by ICAO hex (hotlink). No published quota; attribute photographer and link to photo page | Photos remain photographer copyright; hotlinking terms with attribution · yes (attribution) | GEV | documented |
### Maritime (AIS) (7)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [AISStream.io WebSocket](https://aisstream.io/documentation) | token | Free WebSocket stream was free with API key; sign-ups are closed. Shutting down 31 Dec 2026 UTC; existing keys only | Free beta, no formal ToS; AIS public radio broadcast · review terms | GEV | documented |
| [AISHub community AIS exchange](https://www.aishub.net/api) | contributor feed | Free API key for stations that share their own AIS receiver data (quality thresholds apply). Combined-data API: one request per minute; membership requires station with >=10 vessels, >=90% uptime | AISHub Terms of Use · review terms | — | documented |
| [Fintraffic Digitraffic AIS (Finland)](https://www.digitraffic.fi/en/marine-traffic/) | none | Keyless AIS vessels/locations for Finnish waters. Requests must send Accept-Encoding: gzip; cache per docs; Digitraffic-User header | CC BY 4.0 · yes (attribution) | — | **verified live** |
| [NOAA MarineCadastre AIS (US waters)](https://marinecadastre.gov/ais/) | none | Free daily AIS CSV/GeoPackage bulk data for US waters. Static daily downloads; not a live API | US Government public domain · yes | — | documented |
| [EMODnet Human Activities (AIS-derived marine data)](https://emodnet.ec.europa.eu/en/human-activities) | none | Keyless WFS/OWS layers: vessel density, port calls, shipwrecks, offshore installations. WFS per layer; EU waters focus | CC BY 4.0 (per dataset) · yes (attribution) | God's Eye View (shipwrecks) | documented |
| [Global Fishing Watch API](https://globalfishingwatch.org/our-apis/) | token | Free API token for research / non-commercial use (application). Token-based quota; VMS/AIS vessel events and tracks | GFW terms (non-commercial research; attribution) · non-commercial only | — | documented |
| [NGA World Port Index (Pub 150)](https://msi.nga.mil/Publications/WPI) | none | Free public-domain port database (~3,000 ports). Download; no live API | US Government public domain · yes | ARGOS ATLAS (ports) | documented |
### Cameras & street-level (17)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [Transport for London JamCams API](https://api.tfl.gov.uk/) | free key | Free TfL API app_key (500 requests/min plan); JamCam list + images. 500 requests/min per plan; attribute TfL | TfL Open Data terms; attribution required · yes (attribution) | OSIRIS, GEV | **verified live** |
| [Caltrans CCTV (California DOT) JSON](https://cwwp2.dot.ca.gov/documentation/cctv/cctv.htm) | none | Keyless JSON camera inventory + still images (districts 1-12). No key; cache inventory; don't hammer images | Caltrans public data (Caltrans terms; attribute California DOT) · review terms | OSIRIS, GEV | **verified live** |
| [WSDOT Traveler Information API](https://www.wsdot.wa.gov/traffic/api/) | free key | Free Access Code by email request (camera + traffic data). Per docs; cache camera catalog; polite polling | WSDOT travel information disclaimer / terms · review terms | OSIRIS, GEV | documented |
| [TxDOT ITS camera snapshots](https://its.txdot.gov/its/District/DAL/cameras) | none | Public camera snapshot JSON/JPEG endpoints by district. Availability varies by district; cache; snapshots not video | TxDOT public feeds (district-specific terms) · review terms | OSIRIS, GEV | documented |
| [NYC DOT Traffic Management Center cameras](https://www.nyc.gov/html/dot/html/about/datafeeds.shtml) | data-sharing agreement | Camera catalog/endpoint needs no key, but NYC DOT requires a data-sharing agreement. Only load when operator holds an agreement (GEV gates it behind CCTV_NYC_ENABLED) | NYC DOT data-sharing agreement · licence required | God's Eye View (opt-in) | documented |
| [Hong Kong Transport Department CCTV (DATA.GOV.HK)](https://data.gov.hk/en/) | none | Open data: camera list + live images/snapshots. Per DATA.GOV.HK; cache | DATA.GOV.HK Terms of Use; attribution required · yes (attribution) | OSIRIS, GEV | documented |
| [Singapore LTA / data.gov.sg traffic images](https://data.gov.sg/) | none | Keyless JSON image list + JPEG snapshots. Per data.gov.sg API limits | Singapore Open Data Licence v1.0 (notice + link required) · yes (attribution) | GEV | documented |
| [Transport for NSW Live Traffic cameras](https://opendata.transport.nsw.gov.au/dataset/live-traffic-cameras) | none | Open data camera list + images. Per Transport NSW open data | CC BY 4.0 (attribution required) · yes (attribution) | GEV | documented |
| [DriveBC (British Columbia) cameras](https://www.drivebc.ca/) | none | Public camera list and images. Cache; per-site terms | Open Government Licence — British Columbia (attribution) · yes (attribution) | GEV | documented |
| [Ontario 511 cameras](https://511on.ca/) | free key | Free developer key for 511 Ontario open data. Per 511 ON API terms | Open Government Licence — Ontario · yes (attribution) | GEV | documented |
| [Fintraffic / Digitraffic weather camera images (Finland)](https://www.digitraffic.fi/en/road-traffic/#weathercameras) | none | Keyless JSON metadata + JPEG images. Gzip Accept-Encoding for API; Digitraffic-User header; cache images | CC BY 4.0 · yes (attribution) | GEV, OSIRIS (Finland) | documented |
| [Windy Webcams API](https://api.windy.com/webcams/pricing) | free key | Free API key: link/embed, image size limited, 15-minute URL validity, offset max 1,000. Free key limited to 1,000 webcams offset and link/embed use; paid plans for larger | Windy API terms (attribution) · review terms | — | documented |
| [YouTube Data API v3 (live webcams)](https://developers.google.com/youtube/v3/determine_quota_cost) | free key | Free API key; 10,000 units/day default quota. Quota units/day; live stream search costs extra; many official 24/7 webcams embeddable | YouTube API Services terms · review terms | — | documented |
| [Mapillary street-level imagery API](https://www.mapillary.com/developer) | free key | Free client token; vector tiles, coverage, images. Token quota per terms; cache; attribution | Imagery CC BY-SA 4.0; Mapillary API terms · yes (share-alike) | GEV | documented |
| [KartaView (OpenStreetCam) API](https://kartaview.org/) | none | Keyless public API for coverage tiles and photos. Be gentle; no bulk download | CC BY-SA 4.0 · yes (share-alike) | GEV | documented |
| [Panoramax federated street-level imagery API](https://panoramax.xyz/) | none | Keyless API: STAC search, coverage tiles, photos. Per instance; public API | Per photo (mostly CC BY-SA 4.0 / Licence Ouverte 2.0) · yes (share-alike) | GEV | documented |
| [Wikimedia Commons / Wikidata media APIs](https://commons.wikimedia.org/w/api.php) | none | Keyless MediaWiki APIs for photos and entity data. Use descriptive User-Agent; follow API etiquette; no bulk scraping | Each file's free licence (CC BY / CC BY-SA / CC0 / public domain); Wikidata CC0 · yes (attribution) | GEV | documented |
### Conflict & events (5)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [GDELT 2.0 (DOC API, Events, GKG)](https://api.gdeltproject.org/api/v2/doc/doc) | none | Keyless JSON/CSV/HTML; 65-language global news, 15-min updates. One request every 5 seconds (HTTP 429 when exceeded); Events/GKG raw files on data.gdeltproject.org | GDELT Terms: unrestricted academic/commercial/governmental use with citation and link · yes (attribution) | ARGOS, GEV | live (429 rate limit) |
| [UCDP Georeferenced Event Dataset (GED) API](https://ucdp.uu.se/apidocs/) | token | Free API access token; georeferenced conflict events (UCDP GED). Token header x-ucdp-access-token required; paged responses; API had a maintenance notice during checks | UCDP datasets (CC BY 4.0; attribution) — verify per dataset · yes (attribution) | ARGOS | documented |
| [ACLED conflict data (myACLED API)](https://acleddata.com/acled-api-documentation) | free account | Free myACLED account for non-commercial research/analysis; API access via account. Per myACLED access level; register with institutional email; API key replaced by myACLED login | ACLED EULA: non-commercial/research use; commercial entities and government agencies need a licence · non-commercial only | — | documented |
| [OCHA ReliefWeb API v2](https://apidoc.reliefweb.int/) | approved appname | Free API; requires an approved appname (request via API docs); v1 retired (410). Approved appname required (403 otherwise); rate limits by appname | ReliefWeb terms (humanitarian information; attribution) · review terms | — | live (needs auth/approval, 403) |
| [GeoConfirmed API (verified conflict events)](https://geoconfirmed.org/openapi/v1.json) | none | Keyless read API (OpenAPI 3.1) + KMZ/CSV exports; verified geolocated events, ORBATs, gear catalogue. No key; send descriptive User-Agent; respect Cache-Control; contact team for bulk pulls | Community data (attribution; check site terms) · review terms | ARGOS | **verified live** |
### Sanctions, entities & markets (13)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [US Treasury OFAC SDN List (CSV/XML)](https://sanctionslist.ofac.treas.gov/Home/SdnList) | none | Keyless official CSV/XML files (SDN, consolidated, alt names, addresses). Static downloads; refresh as OFAC publishes | US Government public domain · yes | ARGOS, OSIRIS | **verified live** |
| [UN Security Council Consolidated Sanctions List (XML)](https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list) | none | Keyless XML consolidated list. Static XML download | UN public list (free reuse with attribution) · yes (attribution) | — | **verified live** |
| [UK Sanctions List (OFSI / gov.uk)](https://www.gov.uk/government/publications/the-uk-sanctions-list) | none | Keyless CSV/HTML list published on gov.uk. Periodic publications (CSV, ODT, HTML) | Open Government Licence v3.0 (attribution) · yes (attribution) | — | **verified live** |
| [EU Consolidated Financial Sanctions List](https://www.sanctionsmap.eu/) | none | Official EU consolidated list (XML/CSV via FID portal). Dynamic download URLs/token; check EU sanctions map/FID pages | EU reuse policy (attribution) · yes (attribution) | ARGOS | documented |
| [Canada Consolidated Autonomous Sanctions List](https://www.international.gc.ca/world-monde/international_relations-relations_internationales/sanctions/consolidated-consolide.aspx?lang=eng) | none | Keyless consolidated list (web + downloadable formats). Periodic updates | Open Government Licence — Canada · yes (attribution) | ARGOS | **verified live** |
| [OpenSanctions (bulk data + API)](https://www.opensanctions.org/docs/) | free account | Bulk data free non-commercial (CC BY-NC 4.0, no key); free API keys for journalists/nonprofits/academics/public-interest; business email gets trial. API paid for commercial; bulk data can be self-hosted with yente | CC BY-NC 4.0 for free bulk; commercial licence required for for-profit use · non-commercial only | OSIRIS | documented |
| [GLEIF LEI API (Legal Entity Identifier)](https://www.gleif.org/en/lei-data/gleif-api) | none | Keyless REST API (LEI records, fuzzy matching, relationships). No key; public API with fair-use limits | GLEIF data CC0 1.0 · yes | — | **verified live** |
| [SEC EDGAR APIs (submissions, XBRL, full-text)](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | none | Keyless JSON (submissions, companyfacts, frames) + full-text search. Declare User-Agent; max ~10 requests/second; fair access | US Government public domain · yes | — | **verified live** |
| [UK Companies House API](https://developer.company-information.service.gov.uk/) | free key | Free API key (register an app); company profiles, filing history, officers, PSC. 600 requests per 5 minutes per key | Open Government Licence (attribution) · yes (attribution) | — | documented |
| [World Bank Open Data API](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392) | none | Keyless JSON/XML country indicators, metadata. No key; paginate; be polite | CC BY 4.0 · yes (attribution) | ARGOS | **verified live** |
| [Wikidata / Wikipedia APIs](https://www.wikidata.org/w/api.php) | none | Keyless SPARQL (query.wikidata.org) + MediaWiki APIs. Follow Wikidata query limits; descriptive User-Agent | Wikidata CC0; Wikipedia CC BY-SA · yes (attribution) | GEV | documented |
| [Alpha Vantage (stocks/FX)](https://www.alphavantage.co/documentation/) | free key | Free API key: 25 requests/day, 5/minute. 25 req/day, 5/min on free tier | Alpha Vantage terms (attribution; free non-commercial) · review terms | — | documented |
| [Finnhub stock/crypto API](https://finnhub.io/docs/api) | free key | Free API key: 60 API calls/minute (US stocks, quotes, news). 60 calls/minute on free plan; some endpoints premium | Finnhub terms · review terms | — | documented |
### Infrastructure (6)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [OpenStreetMap Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API) | none | Keyless queries for power plants, substations, data centres, airports, submarine cables, ALPR, etc.. Public instances rate-limited; follow OSM usage policy; cache; use mirrors | ODbL 1.0 (attribution + share-alike on derived DB) · yes (share-alike) | ARGOS, GEV | **verified live** |
| [OpenStreetMap Nominatim geocoder](https://nominatim.org/release-docs/latest/api/Overview/) | none | Keyless geocoding/search. Abs max 1 request/second; User-Agent required; no autocomplete/bulk | ODbL 1.0 · yes (share-alike) | GEV | **verified live** |
| [WRI Global Power Plant Database](https://datasets.wri.org/datasets/global-power-plant-database) | none | Free open dataset (download + data API on WRI Data Explorer). Static dataset; refresh with new releases | CC BY 4.0 · yes (attribution) | ARGOS | documented |
| [Global Energy Monitor (GEM) data downloads](https://globalenergymonitor.org/download-data) | none | Free open-access data: coal/gas/oil plants, mines, pipelines, renewables trackers. Static downloads; registration may be requested | CC BY 4.0 unless noted · yes (attribution) | — | documented |
| [Global Reservoir and Dam Database (GRanD) / SEDAC](https://sedac.ciesin.columbia.edu/data/set/grand-v1-dams-rev01) | none | Free download with Earthdata/SEDAC login. Static dataset (~7,300 dams); registration required | NASA SEDAC terms (free, attribution) · yes (attribution) | ARGOS ATLAS (dams) | documented |
| [TeleGeography Submarine Cable Map data](https://www.submarinecablemap.com/) | none | Free map viewer; data licensing required for bulk reuse. Commercial licence needed; GEV bundles under a CC BY-NC-SA carve-out (non-commercial) | CC BY-NC-SA 4.0 (per GEV) / commercial licence from TeleGeography · non-commercial only | GEV | documented |
### Transit, routing & radio (6)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [GBFS bike-share feeds](https://gbfs.org/) | none | Keyless JSON feeds (station status/information) from hundreds of operators. Per operator; cache; use discovery file | Per-feed (usually attribution-only / open data) · yes (attribution) | GEV | **verified live** |
| [Agency GTFS / GTFS-Realtime feeds](https://mobilitydatabase.org/) | none | Keyless GTFS static + GTFS-RT vehicle positions from many transit agencies (Transitland/Mobility Database catalog). Per-agency; keyless many, some need keys; licences vary (CC BY, OGL, ODbL, no licence) | Per-feed (check each) · review terms | GEV | documented |
| [OSRM demo routing server](https://project-osrm.org/docs/v5.24.0/api/) | none | Keyless driving/walking/cycling routes. Demo server fair use only; do not put in production | ODbL data; OSRM BSD · review terms | — | **verified live** |
| [Valhalla on FOSSGIS routing server](https://valhalla1.openstreetmap.de/) | none | Keyless route/trace/isochrone API (OSM). FOSSGIS usage policy; no heavy use; attribution | ODbL 1.0 data; Valhalla MIT · review terms | GEV | documented |
| [Photon geocoder (komoot)](https://photon.komoot.io/) | none | Keyless geocoding/search (OSM). Public instance fair use only; no bulk/heavy use | ODbL 1.0 data · review terms | GEV | **verified live** |
| [Radio Browser API](https://all.api.radio-browser.info/) | none | Keyless worldwide radio station directory (~69k stations). No key; use a mirror; be polite | Directory data PDDL 1.0; individual streams have broadcaster terms · yes (attribution) | GEV | **verified live** |
### Cyber / OSINT recon (17)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [NIST National Vulnerability Database API 2.0](https://nvd.nist.gov/developers/vulnerabilities) | none | Keyless JSON CVE/CPE feeds; free API key raises limits. 5 requests/30 s without key; 50 requests/30 s with free key | US Government public domain · yes | OSIRIS | **verified live** |
| [CISA Known Exploited Vulnerabilities catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | none | Keyless JSON catalog. Static/simple JSON; refresh daily | US Government public domain · yes | — | **verified live** |
| [FIRST EPSS API (Exploit Prediction Scoring System)](https://api.first.org/data/v1/epss) | none | Keyless JSON scores for CVEs. No key; public API with fair use | FIRST EPSS terms (free; attribution) · yes (attribution) | — | **verified live** |
| [Shodan InternetDB](https://internetdb.shodan.io/8.8.8.8) | none | Keyless host lookup: open ports, hostnames, tags, vulns. No API key; free; per-IP fair use | Shodan terms (free endpoint) · review terms | OSIRIS (keyless fallback) | **verified live** |
| [crt.sh Certificate Transparency search](https://crt.sh/) | none | Keyless JSON certificate/subdomain search. Free; frequent timeouts/rate limits; be gentle | CT log data (public) · yes | — | **verified live** |
| [RDAP (Registration Data Access Protocol) bootstrap](https://rdap.org/) | none | Keyless domain/IP/ASN registration lookups; structured JSON. Per-registry rate limits; use rdap.org bootstrap | Registry data (public records; ToS vary) · review terms | — | **verified live** |
| [RIPEstat Data API](https://stat.ripe.net/) | none | Keyless IP/ASN/BGP/prefix/country routing data. No key; fair use | RIPE NCC terms (attribution) · yes (attribution) | — | intermittent upstream 502 |
| [Cloudflare DNS-over-HTTPS (and Google DoH)](https://developers.cloudflare.com/1.1.1.1/encryption/dns-over-https/) | none | Keyless DNS resolution (JSON or wireformat). Requires Accept: application/dns-json for JSON; fair use | Public DNS resolver terms · review terms | — | **verified live** |
| [GitHub REST API](https://docs.github.com/en/rest) | none | Keyless 60 req/hour per IP; free token 5,000 req/hour. 60 req/hour unauthenticated; 5,000 req/hour authenticated | Public data; GitHub API terms · review terms | — | **verified live** |
| [AlienVault OTX (Open Threat Exchange) API](https://otx.alienvault.com/api) | free key | Free account + API key; pulses, indicators. Per OTX API fair use | OTX terms (free account) · review terms | — | documented |
| [urlscan.io API](https://urlscan.io/docs/api/) | free key | Free API key with limited daily scans/lookups. Free tier: limited searches/scans per day; non-commercial | urlscan.io terms · review terms | — | documented |
| [abuse.ch (URLhaus, MalwareBazaar, ThreatFox)](https://abuse.ch/) | free key | Free Auth-Key for API access to URLhaus/MalwareBazaar/ThreatFox. Per abuse.ch fair-use rules | abuse.ch terms (free; attribution) · review terms | — | documented |
| [AbuseIPDB API](https://www.abuseipdb.com/api.html) | free key | Free API key: 1,000 checks/day. 1,000 checks/day free; rate limits | AbuseIPDB terms · review terms | — | documented |
| [VirusTotal API v3](https://docs.virustotal.com/reference/overview) | free key | Free API key for non-commercial use. 500 requests/day, 4 requests/minute on free tier | VirusTotal terms (non-commercial free tier) · non-commercial only | — | documented |
| [Blockstream Esplora API (Bitcoin)](https://blockstream.info/) | none | Keyless Bitcoin address/tx/block lookups. Public instance fair use | Esplora/Blockstream terms · review terms | OSIRIS | documented |
| [Blockscout public Ethereum API](https://eth.blockscout.com/) | none | Keyless public Blockscout instance (ETH address/tx lookups). Fair use | Blockscout terms / instance terms · review terms | OSIRIS | documented |
| [Google libphonenumber (offline)](https://github.com/google/libphonenumber) | none | Offline library (no API); parse/validate phone numbers. Local compute | Apache 2.0 · yes | OSIRIS | documented |
### AI / LLM (4)

| Source | Auth | Free tier & limits | Licence / commercial | Used by | Status |
|---|---|---|---|---|---|
| [Google Gemini API (free tier)](https://ai.google.dev/gemini-api/docs/rate-limits) | free key | Free API key with per-model free-tier rate limits. RPM/RPD/TPM limits vary by model and change; see current rate-limit docs | Gemini API terms · review terms | OSIRIS (optional OI provider), God's Eye View (optional) | documented |
| [Groq API (free tier)](https://console.groq.com/docs/rate-limits) | free key | Free API key with rate-limited open-model inference. Free plan per-model requests/minute/day and tokens/day; see console | Groq terms · review terms | OSIRIS (optional OI provider) | documented |
| [OpenRouter free models (`:free`)](https://openrouter.ai/docs/api-reference/limits) | free key | Free API key; models suffixed ':free' at zero cost. Free-model rate limits change (roughly 20 req/min and a daily cap; higher with account credit) | OpenRouter terms + model licences · review terms | OSIRIS (optional OI provider) | documented |
| [Ollama / llama.cpp / whisper.cpp (local)](https://ollama.com/) | none | Local open-weight models; no API key; no per-call cost. Your hardware; offline capable | Ollama MIT; model licences vary; whisper.cpp MIT · yes | God's Eye View (optional local) | documented |

## Probe results

Keyless endpoints tested: **47** · returned HTTP 200: **44** · checked at `2026-12-19T10:33:58Z`.

Not-200 responses and interpretation:

| Source | Probe result | Interpretation |
|---|---|---|
| `gdelt` | HTTP 429 (11907 ms) | Live; enforces its documented limit of one request per 5 s (429). |
| `reliefweb-v2` | HTTP 403 (511 ms) | Requires an approved appname (403); v1 endpoints are retired (410). |
| `ripestat` | HTTP 502 (20854 ms) | Transient upstream 502; returned 200 in the first run (~10 s). Retry with back-off. |

- Authenticated-only endpoints were not probed with credentials (Space-Track, N2YO, NASA FIRMS, AISStream, OpenSky OAuth, TfL app_key, WSDOT, UCDP, ACLED, OpenSanctions API, Companies House, OTX, URLScan, abuse.ch, VirusTotal, NVD-key, AI providers). Their docs are cited in the catalog.
- `OpenSky` anonymous probe **did** return 200 with live state vectors (limited resolution); authenticated OAuth2 access is needed for higher limits and history.

Endpoints that returned 200: `celestrak-gp`, `wheretheiss`, `tle-api`, `launch-library-2`, `nasa-eonet`, `noaa-swpc`, `usgs-earthquakes`, `noaa-nhc`, `nasa-gibs`, `element84-earth-search`, `noaa-nowcoast`, `open-meteo`, `nws-api`, `gdacs`, `who-don`, `opensky`, `adsb-lol`, `faa-nas-status`, `ourairports`, `digitraffic-ais`, `tfl-jamcams`, `caltrans-cctv`, `geoconfirmed`, `ofac-sdn`, `un-sanctions`, `uk-sanctions-list`, `canada-sanctions`, `gleif-lei`, `sec-edgar`, `world-bank`, `osm-overpass`, `osm-nominatim`, `gbfs`, `osrm-demo`, `photon`, `radio-browser`, `nvd`, `cisa-kev`, `first-epss`, `shodan-internetdb`, `crt-sh`, `rdap`, `cloudflare-doh`, `github-api`.

## Not free / no public API (gaps)

| Layer | Gap | Detail |
|---|---|---|
| Maritime (AIS) | Global real-time AIS | AISStream closes 31 Dec 2026 and is closed to new keys; AISHub requires feeding your own receiver; MarineCadastre is US bulk; Digitraffic is Finland only. Global live AIS needs a commercial licence or your own receiver network. |
| Cameras & street-level | One API for 200k+ public cameras | ARGOS/GEV/OSIRIS aggregate official agency portals one by one (TfL, Caltrans, WSDOT, TxDOT, NYC DOT, HK, Singapore, NSW, Canada, Nordic...). No central free API; some agencies require data-sharing agreements or restrict use (NYC DOT, Houston TranStar, FL511 personal-use only). |
| Aviation (ADS-B) | Premium flight data / global historical | OpenSky is free for non-commercial use only (commercial licence needed); airplanes.live and FlightAware AeroAPI are paid; Flightradar24 has no public API. adsb.lol (ODbL) is the best keyless commercial-friendly live option. |
| Conflict & events | Liveuamap conflict items / analyst feeds | Liveuamap API is paid (GEV treats it as a paid add-on). ACLED is non-commercial/commercial licence. UCDP needs a token and has historical data, not live updates. |
| Sanctions, entities & markets | Forbes billionaire/wealth data and company connections | No official free API for Forbes lists; ARGOS likely combines public web data with licensed sources. OpenSanctions bulk is CC BY-NC; commercial use needs a licence. |
| Imagery | High-resolution / SAR / on-demand satellite imagery | Sentinel-2/Landsat, NASA GIBS and Earth Search are free but coarse/frequent-delay; commercial high-res/SAR (Maxar, Planet, ICEYE) is paid. |
| Infrastructure | Data centres, nuclear facilities, submarine cables | No comprehensive free API. OSM/Overpass covers some; TeleGeography cables are non-commercial (GEV carve-out); IAEA PRIS is web-only; data-centre inventories are private. |
| Cyber / OSINT | Breach/search APIs | HaveIBeenPwned API is paid; Shodan full API is a paid membership (InternetDB subset is free); VirusTotal free tier is non-commercial. |
| AI | Production-grade free LLM quota | Gemini/Groq/OpenRouter free tiers are rate-limited and terms-restricted; local Ollama/llama.cpp is the only unlimited free path. |

## What Apex ISR should wire next

Apex ISR v0.23.0 ships a bundled CelesTrak snapshot (16 objects), local SGP4/SDP4 propagation and pass prediction, Natural Earth coastlines/land. The Overview console plots live hazards, conflict zones and Cairo ADS-B aircraft as toggleable globe layers (per-layer counts/status, click-through inspector, command-palette search over loaded features) with theater presets, timeline playback (±15 min steps / Play / Now) and target UTC labels, a cursor lat/lon readout, a prioritized Live activity rail with category filters, a full-viewport globe focus mode, a keyboard shortcut sheet, a great-circle measure tool (distance in km/nm plus initial bearing), and a buyer-fit surface with ideal-customer profiles (triggers, evaluation checks, expansion playbook, exclusions), buyer-signal fit ranking, deterministic buyer evaluation briefs, a procurement and deployment checklist, a signal-tailored evaluation runbook, a signal-level evidence pack, trust and data-boundary facts, a buyer handoff draft, and contract-growth metrics including adoption milestones, distribution buckets, first-contract cohorts and new/parallel/re-engaged start composition and an additive start-growth bridge, and per-cohort adoption milestones and span-derived contract-start growth by month, quarter or year. The browser console makes no external requests; the four P0 live capabilities below are wired as server-side, on-demand endpoints with short in-process caches and explicit per-source status: `GET /v1/catalog/live` (CelesTrak GP groups + SATCAT, snapshot fallback per object), `GET /v1/live/aviation` (adsb.lol + OurAirports + FAA NAS), `GET /v1/live/events` (GeoConfirmed + GDELT, optional UCDP token) and `GET /v1/live/hazards` (USGS + NASA EONET + GDACS + NOAA NHC + WHO). The live catalog currently refreshes the 16 bundled snapshot objects from all seven GP groups; scaling screening/UI to every object in those groups (~1,300) remains open. Based on the remaining competitor gap and the licence/commercial notes above:

| Priority | Add | Why | Effort / risk |
|---|---|---|---|
| P0 | **Live CelesTrak GP refresh** (all groups + SATCAT) | Removes the stale snapshot; scales from 16 objects to ~1,300+ (GEV scale) and enables Starlink/classified groups | Low; keyless, cite CelesTrak |
| P0 | **adsb.lol** + **OurAirports** + **FAA NAS** | Adds the aviation layer every competitor has; ODbL keyless live flights; airport network | Low; ODbL share-alike on derived DB, attribution |
| P0 | **GeoConfirmed** + **GDELT** (+ UCDP token) | Verified conflict events + global news events, the core of ARGOS/GEV differentiation | Low/medium; keyless / token; show attribution and source confidence |
| P0 | **USGS + NASA EONET + GDACS + NOAA NHC + WHO DON** | Live hazards layer (quakes, storms, cyclones, outbreaks) with keyless JSON | Low; public domain / attribution |
| P1 | **NASA FIRMS** + **Open-Meteo** + **NWS** | Fires and weather/forecast layer; FIRMS needs a free MAP_KEY, Open-Meteo is non-commercial | Low; key + licence review before commercial use |
| P1 | **OSM Overpass (curated talks)** + **WRI GPPT** + **GEM** + **GRanD** | Infrastructure layer: power plants, substations, data centres, dams, cables | Medium; ODbL share-alike + Overpass rate limits |
| P1 | **OFAC / UN / UK / EU / Canada** official lists + **GLEIF / SEC / Companies House** | Sanctions & entity resolution layer; avoid OpenSanctions CC BY-NC unless licensed | Medium; parsers per list format, periodic refresh |
| P2 | **TfL JamCams / Caltrans / WSDOT / TxDOT** | Camera layer (London, California, Washington, Texas) | Medium; per-agency terms, images not redistributable in all cases |
| P2 | **NASA GIBS / Element 84 Earth Search / Copernicus CDSE** | Recent satellite imagery over events | Medium; attribution, CDSE monthly quotas |
| P2 | **GBFS / GTFS-RT / Valhalla / Radio Browser** | Mobility, routing, radio context | Low; many feeds are keyless |
| P3 | Global live AIS, high-res/SAR imagery, Forbes/wealth data, Liveuamap, OpenSky commercial | Paid or unavailable free; licence required | High cost / commercial negotiation |

## Method & caveats

- Compiled on **2026-12-19** from: the competitors' own source registers (ARGOS ATLAS "Sources and methodology" and FAQ; God's Eye View `DATA_SOURCES.md` and README; OSIRIS README and API docs), plus official provider docs/pricing pages for each provider listed.
- "Free" here means **no-cost access available at that date**, not necessarily free for commercial use. `Commercial` summarises the licence position from public docs; it is **not legal advice** — re-read each provider's terms before wiring into a product.
- Free tiers and rate limits change frequently (for example AISStream shuts down 31 Dec 2026; OpenSky moved to OAuth2; GitHub Models retired in 2026). The probe report is dated evidence, not a guarantee.
- Probes were keyless, GET/HEAD only, single requests, with a descriptive User-Agent and a 40 s timeout. No credentials were used or stored. Some providers require a key and were documented but not probed.
- Exhaustive long-tail registers live upstream: [GEV DATA_SOURCES.md](https://github.com/bilawalsidhu/gods-eye-view/blob/main/DATA_SOURCES.md) (every camera/transit/imagery feed and licence), [OSIRIS README](https://github.com/simplifaisoul/osiris), [ARGOS sources](https://argosatlas.com/en/fuentes-y-metodologia/), [ARGOS API? none public](https://argosatlas.com/).
