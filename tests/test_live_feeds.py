"""Tests for the optional live feeds (TDD-first; all upstream calls are faked)."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from apex_isr import live, service
from apex_isr.api import app
from fusion.sgp4 import TLEParser

CATALOG = service.get_catalog()
ISS = copy.deepcopy(next(obj for obj in CATALOG["objects"] if obj["id"] == "25544"))
HST = copy.deepcopy(next(obj for obj in CATALOG["objects"] if obj["id"] == "20580"))
SNAPSHOT = {key: value for key, value in CATALOG.items() if key != "objects"} | {"objects": [ISS, HST]}

GP_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP={group}&FORMAT=tle"
SATCAT_URL = "https://celestrak.org/satcat/records.php?GROUP={group}&FORMAT=json"


def fresh_tle(obj: dict[str, Any], epoch_day: str = "26353.50000000") -> tuple[str, str]:
    """Return the object's TLE with a modified epoch and a recomputed checksum."""
    line1 = obj["line1"]
    body = (line1[:18] + epoch_day + line1[32:68]).ljust(68)
    checksum = sum(int(ch) for ch in body if ch.isdigit()) + body.count("-")
    return body + str(checksum % 10), obj["line2"]


def tle_text(entries: list[tuple[str, str, str]]) -> str:
    return "".join(f"{name}\n{line1}\n{line2}\n" for name, line1, line2 in entries)


class FakeHTTP:
    """URL-prefix routable stand-in for ``live.http_get``."""

    def __init__(self, routes: dict[str, Any]):
        self.routes = routes
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, *, timeout: float = 15.0, max_bytes: int | None = None, headers: dict[str, str] | None = None) -> bytes:
        self.calls.append({"url": url, "timeout": timeout, "max_bytes": max_bytes, "headers": headers or {}})
        for prefix, value in self.routes.items():
            if url.startswith(prefix):
                if isinstance(value, Exception):
                    raise value
                if callable(value):
                    value = value(url)
                if isinstance(value, bytes):
                    return value
                if isinstance(value, str):
                    return value.encode("utf-8")
                return json.dumps(value).encode("utf-8")
        raise AssertionError(f"unexpected URL in test: {url}")


@pytest.fixture(autouse=True)
def _clear_live_cache() -> None:
    live.clear_cache()


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def install(monkeypatch: pytest.MonkeyPatch, routes: dict[str, Any]) -> FakeHTTP:
    fake = FakeHTTP(routes)
    monkeypatch.setattr(live, "http_get", fake)
    monkeypatch.delenv("UCDP_ACCESS_TOKEN", raising=False)
    return fake


# ── Fixtures (shaped like the real providers; verified 2026-12-19) ─────────

USGS_PAYLOAD = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "id": "us1",
            "properties": {
                "mag": 5.2,
                "place": "10 km S of Testville",
                "time": 1797675600000,
                "url": "https://earthquake.usgs.gov/earthquakes/eventpage/us1",
            },
            "geometry": {"type": "Point", "coordinates": [31.2, 30.0, 10.0]},
        },
        {
            "type": "Feature",
            "id": "us2",
            "properties": {
                "mag": 2.4,
                "place": "5 km N of Otherplace",
                "time": 1797670000000,
                "url": "https://earthquake.usgs.gov/earthquakes/eventpage/us2",
            },
            "geometry": {"type": "Point", "coordinates": [-120.1, 35.2, 5.0]},
        },
    ],
}

EONET_PAYLOAD = {
    "events": [
        {
            "id": "EONET_1",
            "title": "Test Fire",
            "link": "https://eonet.gsfc.nasa.gov/api/v3/events/EONET_1",
            "categories": [{"id": "wildfires", "title": "Wildfires"}],
            "geometry": [
                {"date": "2026-12-18T00:00:00Z", "type": "Point", "coordinates": [-93.9, 29.6]}
            ],
        }
    ]
}

GDACS_PAYLOAD = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [14.173, 47.239]},
            "properties": {
                "eventtype": "DR",
                "eventid": 1018332,
                "episodeid": 30,
                "eventname": "Europe-2026",
                "name": "Drought in Testland",
                "alertlevel": "Orange",
                "alertscore": 2.5,
                "fromdate": "2026-12-01T00:00:00",
                "todate": "2026-12-17T00:00:00",
                "datemodified": "2026-12-17T10:00:00",
                "url": {"report": "https://www.gdacs.org/report.aspx?eventid=1018332"},
            },
        }
    ],
}

NHC_PAYLOAD = {
    "activeStorms": [
        {
            "id": "al012026",
            "name": "Alpha",
            "classification": "HU",
            "intensity": "85",
            "pressure": "980",
            "latitude": "22.5",
            "longitude": "-78.3",
            "movementDir": "NW",
            "movementSpeed": "12",
        }
    ]
}

WHO_PAYLOAD = {
    "value": [
        {
            "Title": "Disease Outbreak News: Test fever – Testland",
            "PublicationDate": "2026-12-18T18:11:45Z",
            "UrlName": "2026-DON636",
            "Summary": "Summary text",
        },
        {
            "Title": "Older outbreak item",
            "PublicationDate": "2026-12-17T10:00:00Z",
            "UrlName": "2026-DON635",
        },
    ]
}

AIRPORTS_CSV = (
    '"id","ident","type","name","latitude_deg","longitude_deg","elevation_ft","continent","iso_country",'
    '"iso_region","municipality","scheduled_service","gps_code","iata_code","local_code","home_link","wikipedia_link","keywords"\n'
    '1,"HECA","large_airport","Cairo International Airport","30.1117","31.4139","382","AF","EG","EG-C","Cairo",'
    '"yes","HECA","CAI","","","",""\n'
    '2,"NEAR","small_airport","Near Field","30.2","31.3","100","AF","EG","EG-C","Giza","no","","","","","",""\n'
    '3,"FAR","large_airport","London Heathrow","51.4706","-0.4619","83","EU","GB","GB-ENG","London","yes","EGLL",'
    '"LHR","","","",""\n'
    '4,"CLOSED","closed","Old Field","30.05","31.25","50","AF","EG","EG-C","Cairo","no","","","","","",""\n'
)

FAA_XML = """<?xml version="1.0"?>
<AIRPORT_STATUS_INFORMATION>
  <Update_Time>Sat Dec 19 11:14:19 2026 GMT</Update_Time>
  <Delay_type><Name>Airspace Flow Programs</Name>
    <Airspace_Flow_List><Airspace_Flow>
      <CTL_Element>FCAMU1</CTL_Element><Reason>airport volume</Reason>
      <AFP_StartTime>1430</AFP_StartTime><AFP_EndTime>2259</AFP_EndTime>
      <FCA_StartDateTime>20261219100000</FCA_StartDateTime><FCA_EndDateTime>20261220070000</FCA_EndDateTime>
      <Avg>50 minutes</Avg>
      <Circle Radius="10"><Center Lat="21.0" Long="-86.8"/></Circle>
    </Airspace_Flow></Airspace_Flow_List>
  </Delay_type>
  <Delay_type><Name>Airport Closures</Name>
    <Airport_Closure_List>
      <Airport><ARPT>SNA</ARPT><Reason>!SNA 12/045 AP CLSD</Reason><Start>Dec 19 at 07:00 UTC.</Start><Reopen>Dec 19 at 14:15 UTC.</Reopen></Airport>
    </Airport_Closure_List>
  </Delay_type>
</AIRPORT_STATUS_INFORMATION>
"""

ADSB_PAYLOAD = {
    "ac": [
        {
            "hex": "4bb841",
            "type": "adsb_icao",
            "flight": "PGT3DR  ",
            "r": "TC-JPA",
            "t": "A320",
            "alt_baro": 35000,
            "gs": 440.5,
            "track": 90.2,
            "lat": 31.8,
            "lon": 30.7,
            "squawk": "1200",
            "emergency": "none",
            "category": "A3",
            "dbFlags": 1,
            "seen": 1.2,
        },
        {"hex": "bad", "flight": "", "lat": None, "lon": 31.0},
    ],
    "total": 2,
}

GC_CONFLICTS = [
    {
        "order": 1,
        "name": "Ukraine",
        "shortName": "Ukraine",
        "code": "UKR",
        "url": "ukraine",
        "startDate": "2013-01-01T00:00:00",
        "endDate": None,
        "latitude": 48.5,
        "longitude": 31.0,
        "hasFrontline": True,
    },
    {
        "order": 2,
        "name": "Sahel",
        "shortName": "Sahel",
        "code": "Sahel",
        "url": "sahel",
        "startDate": "2012-01-01T00:00:00",
        "endDate": None,
        "latitude": 15.0,
        "longitude": 0.0,
        "hasFrontline": False,
    },
]

GDELT_PAYLOAD = {
    "articles": [
        {
            "url": "https://news.example/story",
            "title": "Ceasefire talks resume",
            "seendate": "20261219T093000Z",
            "domain": "news.example",
            "language": "English",
            "sourcecountry": "United States",
        }
    ]
}

UCDP_PAYLOAD = {
    "TotalCount": 1,
    "Result": [
        {
            "id": 123,
            "date_start": "2026-12-18",
            "side_a": "Government",
            "side_b": "Rebels",
            "country": "Testland",
            "latitude": 10.5,
            "longitude": 20.5,
            "deaths_civilians": 3,
        }
    ],
}


# ── CelesTrak live catalog ──────────────────────────────────────────────────


class TestLiveCatalog:
    def _routes(self, fresh_iss: tuple[str, str]) -> dict[str, Any]:
        return {
            GP_URL.format(group="stations"): tle_text(
                [("ISS (ZARYA)", fresh_iss[0], fresh_iss[1]), ("CSS (TIANHE)", ISS["line1"], ISS["line2"])]
            ),
            GP_URL.format(group="science"): tle_text([("HST", HST["line1"], HST["line2"])]),
            GP_URL.format(group="weather"): "",
            GP_URL.format(group="gps-ops"): "",
            GP_URL.format(group="galileo"): "",
            GP_URL.format(group="tdrss"): "",
            GP_URL.format(group="geo"): "",
            SATCAT_URL.format(group="stations"): [
                {"NORAD_CAT_ID": 25544, "OWNER": "ISS", "OBJECT_TYPE": "PAY", "LAUNCH_DATE": "1998-11-20"}
            ],
            SATCAT_URL.format(group="science"): [
                {"NORAD_CAT_ID": 20580, "OWNER": "US", "OBJECT_TYPE": "PAY", "LAUNCH_DATE": "1990-04-24"}
            ],
            SATCAT_URL.format(group="weather"): [],
            SATCAT_URL.format(group="gps-ops"): [],
            SATCAT_URL.format(group="galileo"): [],
            SATCAT_URL.format(group="tdrss"): [],
            SATCAT_URL.format(group="geo"): [],
        }

    def test_live_catalog_replaces_tles_and_keeps_shape(self, monkeypatch):
        fresh_iss = fresh_tle(ISS)
        fake = install(monkeypatch, self._routes(fresh_iss))
        result = live.build_live_catalog(SNAPSHOT)

        assert result["live"] is True
        assert result["source"] == "CelesTrak GP (live)"
        assert result["fetched_utc"].endswith("Z")
        assert result["count"] == 2 == len(result["objects"])
        iss, hst = result["objects"]
        assert iss["id"] == "25544"
        assert iss["line1"] == fresh_iss[0] and iss["line1"] != ISS["line1"]
        assert iss["epoch_utc"].startswith("2026-12-19T12:00:00")
        assert iss["category"] == "crewed"  # snapshot metadata preserved
        assert iss["regime"] == "LEO"
        assert iss["period_minutes"] > 90
        assert iss["apogee_km"] and iss["perigee_km"]
        assert iss["owner"] == "ISS"  # SATCAT enrichment
        assert hst["line1"] == HST["line1"]  # fallback/same value from live science group
        assert result["epoch_end_utc"].endswith("Z")
        assert result["epoch_start_utc"] <= result["epoch_end_utc"]
        gp_calls = [call for call in fake.calls if "gp.php" in call["url"]]
        assert len(gp_calls) == len(live.LIVE_GROUPS)
        assert all("FORMAT=tle" in call["url"] for call in gp_calls)

    def test_group_and_satcat_failures_fall_back_and_report(self, monkeypatch):
        fresh_iss = fresh_tle(ISS)
        routes = self._routes(fresh_iss)
        routes[GP_URL.format(group="science")] = OSError("science group down")
        routes[GP_URL.format(group="weather")] = OSError("weather group down")
        routes[GP_URL.format(group="gps-ops")] = OSError("gps down")
        routes[GP_URL.format(group="galileo")] = OSError("galileo down")
        routes[GP_URL.format(group="tdrss")] = OSError("tdrss down")
        routes[GP_URL.format(group="geo")] = OSError("geo down")
        routes[SATCAT_URL.format(group="stations")] = OSError("satcat down")
        fake = install(monkeypatch, routes)
        result = live.build_live_catalog(SNAPSHOT)
        assert result["objects"][0]["line1"] == fresh_iss[0]
        hst = result["objects"][1]
        assert hst["line1"] == HST["line1"]  # snapshot fallback
        assert "20580" in result["fallback_ids"]
        assert any("science group down" in item["error"] for item in result["sources"] if not item["ok"])
        assert any(call["url"].startswith("https://celestrak.org/satcat") for call in fake.calls)

    def test_all_group_failures_raise_live_feed_error(self, monkeypatch):
        routes = {GP_URL.format(group=group): OSError(f"{group} down") for group in live.LIVE_GROUPS}
        install(monkeypatch, routes)
        with pytest.raises(live.LiveFeedError):
            live.build_live_catalog(SNAPSHOT)

    def test_malformed_tle_entries_are_skipped(self, monkeypatch):
        routes = self._routes(fresh_tle(ISS))
        routes[GP_URL.format(group="weather")] = "NOT A TLE\nAT ALL\n"
        install(monkeypatch, routes)
        result = live.build_live_catalog(SNAPSHOT)
        assert result["count"] == 2

    def test_catalog_is_cached_between_calls(self, monkeypatch):
        fake = install(monkeypatch, self._routes(fresh_tle(ISS)))
        first = live.build_live_catalog(SNAPSHOT)
        count = len(fake.calls)
        second = live.build_live_catalog(SNAPSHOT)
        assert second is first
        assert len(fake.calls) == count
        live.clear_cache()

    def test_group_whitelist_rejects_unknown_group(self):
        with pytest.raises(ValueError):
            live.fetch_celestrak_group("not-a-real-group")

    def test_fetch_celestrak_group_parses_three_line_tles(self, monkeypatch):
        fresh = fresh_tle(ISS)
        install(monkeypatch, {GP_URL.format(group="stations"): tle_text([("ISS (ZARYA)", fresh[0], fresh[1])])})
        entries = live.fetch_celestrak_group("stations")
        assert entries == [
            {"id": "25544", "name": "ISS (ZARYA)", "line1": fresh[0], "line2": fresh[1], "group": "stations"}
        ]
        assert TLEParser.parse(entries[0]["line1"], entries[0]["line2"]).satellite_number == 25544


# ── Aviation: adsb.lol + OurAirports + FAA NAS ──────────────────────────────


def aviation_routes() -> dict[str, Any]:
    return {
        "https://api.adsb.lol/v2/point/": ADSB_PAYLOAD,
        "https://davidmegginson.github.io/ourairports-data/airports.csv": AIRPORTS_CSV,
        "https://nasstatus.faa.gov/api/airport-status-information": FAA_XML,
    }


class TestAviationFeed:
    def test_aviation_normalizes_aircraft_airports_and_faa(self, monkeypatch):
        fake = install(monkeypatch, aviation_routes())
        result = live.get_aviation(30.0444, 31.2357, 250.0)
        assert result["center"] == {"latitude_deg": 30.0444, "longitude_deg": 31.2357}
        assert result["radius_nm"] == 250.0
        assert len(result["aircraft"]) == 1
        ac = result["aircraft"][0]
        assert ac["hex"] == "4bb841"
        assert ac["callsign"] == "PGT3DR"
        assert ac["type"] == "A320"
        assert ac["altitude_ft"] == 35000
        assert ac["military"] is True
        assert ac["emergency"] is None
        assert ac["latitude"] == 31.8
        idents = [airport["ident"] for airport in result["airports"]]
        assert "HECA" in idents and "NEAR" in idents
        assert "FAR" not in idents and "CLOSED" not in idents
        assert result["airports"][0]["distance_km"] <= result["airports"][-1]["distance_km"]
        assert result["fa_nas"]["updated_utc"].startswith("Sat Dec 19")
        subjects = {adv["subject"] for adv in result["fa_nas"]["advisories"]}
        assert {"FCAMU1", "SNA"} <= subjects
        assert any(adv["category"] == "Airport Closures" for adv in result["fa_nas"]["advisories"])
        all_ok = all(item["ok"] for item in result["sources"])
        assert all_ok and {item["id"] for item in result["sources"]} == {"adsb.lol", "OurAirports", "FAA NAS"}
        adsb_call = next(call for call in fake.calls if call["url"].startswith("https://api.adsb.lol"))
        assert "30.0444" in adsb_call["url"] and "/250" in adsb_call["url"]

    def test_aviation_partial_failure_returns_remaining_sources(self, monkeypatch):
        routes = aviation_routes()
        routes["https://api.adsb.lol/v2/point/"] = OSError("adsb down")
        install(monkeypatch, routes)
        result = live.get_aviation(30.0444, 31.2357, 250.0)
        assert result["aircraft"] == []
        adsb_source = next(item for item in result["sources"] if item["id"] == "adsb.lol")
        assert adsb_source["ok"] is False and "adsb down" in adsb_source["error"]
        assert result["airports"]

    def test_aviation_all_sources_failed_raises(self, monkeypatch):
        routes = {
            "https://api.adsb.lol/v2/point/": OSError("a"),
            "https://davidmegginson.github.io/ourairports-data/airports.csv": OSError("b"),
            "https://nasstatus.faa.gov/api/airport-status-information": OSError("c"),
        }
        install(monkeypatch, routes)
        with pytest.raises(live.LiveFeedError):
            live.get_aviation(30.0444, 31.2357, 250.0)

    def test_aviation_validates_arguments(self):
        with pytest.raises(ValueError):
            live.get_aviation(91.0, 0.0, 250.0)
        with pytest.raises(ValueError):
            live.get_aviation(0.0, 181.0, 250.0)
        with pytest.raises(ValueError):
            live.get_aviation(0.0, 0.0, 0.0)
        with pytest.raises(ValueError):
            live.get_aviation(0.0, 0.0, 251.0)

    def test_airports_cache_avoids_repeated_csv_download(self, monkeypatch):
        fake = install(monkeypatch, aviation_routes())
        live.get_aviation(30.0444, 31.2357, 250.0)
        live.clear_cache()
        airports_calls = [call for call in fake.calls if "airports.csv" in call["url"]]
        assert len(airports_calls) == 1


# ── Hazards: USGS + EONET + GDACS + NHC + WHO ───────────────────────────────


def hazard_routes() -> dict[str, Any]:
    return {
        "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson": USGS_PAYLOAD,
        "https://eonet.gsfc.nasa.gov/api/v3/events": EONET_PAYLOAD,
        "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH": GDACS_PAYLOAD,
        "https://www.nhc.noaa.gov/CurrentStorms.json": NHC_PAYLOAD,
        "https://www.who.int/api/news/diseaseoutbreaknews": WHO_PAYLOAD,
    }


class TestHazardsFeed:
    def test_hazards_combines_all_sources(self, monkeypatch):
        install(monkeypatch, hazard_routes())
        result = live.get_hazards(limit=25)
        assert result["fetched_utc"].endswith("Z")
        assert len(result["earthquakes"]) == 2
        quake = result["earthquakes"][0]
        assert quake["source"] == "USGS" and quake["kind"] == "earthquake"
        assert quake["latitude"] == 30.0 and quake["longitude"] == 31.2
        assert "5.2" in quake["title"]
        assert result["natural_events"][0]["title"] == "Test Fire"
        assert result["natural_events"][0]["kind"] == "wildfires"
        assert result["disasters"][0]["kind"] == "drought"
        assert result["disasters"][0]["severity"] == "Orange"
        assert result["tropical_cyclones"][0]["title"].startswith("Alpha")
        assert result["outbreaks"][0]["url"].endswith("/2026-DON636")
        assert result["outbreaks"][0]["title"].startswith("Disease Outbreak News")
        assert {item["id"] for item in result["sources"]} == {"USGS", "NASA EONET", "GDACS", "NOAA NHC", "WHO"}
        assert all(item["ok"] for item in result["sources"])

    def test_hazards_limits_results_and_handles_who_failure(self, monkeypatch):
        routes = hazard_routes()
        routes["https://www.who.int/api/news/diseaseoutbreaknews"] = OSError("who down")
        install(monkeypatch, routes)
        result = live.get_hazards(limit=1)
        assert len(result["earthquakes"]) == 1
        who = next(item for item in result["sources"] if item["id"] == "WHO")
        assert who["ok"] is False and "who down" in who["error"]
        assert result["outbreaks"] == []

    def test_hazards_all_sources_failed_raises(self, monkeypatch):
        install(monkeypatch, {prefix: OSError("down") for prefix in hazard_routes()})
        with pytest.raises(live.LiveFeedError):
            live.get_hazards()

    def test_hazards_validates_limit(self):
        with pytest.raises(ValueError):
            live.get_hazards(limit=0)
        with pytest.raises(ValueError):
            live.get_hazards(limit=101)

    def test_nhc_handles_empty_storm_list(self):
        entry = live.normalize_nhc({"activeStorms": []})
        assert entry == []


# ── Events: GeoConfirmed + GDELT (+ optional UCDP) ──────────────────────────


def event_routes() -> dict[str, Any]:
    return {
        "https://geoconfirmed.org/api/Conflict": GC_CONFLICTS,
        "https://api.gdeltproject.org/api/v2/doc/doc": GDELT_PAYLOAD,
        "https://ucdpapi.pcr.uu.se/api/gedevents/": UCDP_PAYLOAD,
    }


class TestEventsFeed:
    def test_events_combines_geoconfirmed_and_gdelt(self, monkeypatch):
        install(monkeypatch, event_routes())
        result = live.get_events(limit=10)
        assert result["fetched_utc"].endswith("Z")
        assert len(result["conflicts"]) == 2
        first = result["conflicts"][0]
        assert first["short_name"] == "Ukraine" and first["has_frontline"] is True
        assert first["latitude"] == 48.5
        assert result["news"][0]["title"] == "Ceasefire talks resume"
        assert result["news"][0]["time_utc"] == "2026-12-19T09:30:00Z"
        assert result["news"][0]["domain"] == "news.example"
        ucdp = next(item for item in result["sources"] if item["id"] == "UCDP")
        assert ucdp["skipped"] is True
        assert result["ucdp_events"] == []

    def test_events_gdelt_failure_is_reported_but_conflicts_survive(self, monkeypatch):
        routes = event_routes()
        routes["https://api.gdeltproject.org/api/v2/doc/doc"] = OSError("gdelt down")
        install(monkeypatch, routes)
        result = live.get_events(limit=10)
        assert len(result["conflicts"]) == 2
        assert result["news"] == []
        gdelt = next(item for item in result["sources"] if item["id"] == "GDELT")
        assert gdelt["ok"] is False and "gdelt down" in gdelt["error"]

    def test_events_uses_ucdp_when_token_present(self, monkeypatch):
        install(monkeypatch, event_routes())
        monkeypatch.setenv("UCDP_ACCESS_TOKEN", "test-token")
        result = live.get_events(limit=10)
        assert len(result["ucdp_events"]) == 1
        event = result["ucdp_events"][0]
        assert event["source"] == "UCDP"
        assert "Government" in event["title"] and "Rebels" in event["title"]
        assert event["latitude"] == 10.5
        ucdp = next(item for item in result["sources"] if item["id"] == "UCDP")
        assert ucdp["ok"] is True and ucdp.get("skipped") is not True
        fake = live.http_get
        call = next(call for call in fake.calls if "ucdpapi" in call["url"])
        assert call["headers"].get("x-ucdp-access-token") == "test-token"

    def test_events_all_sources_failed_raises(self, monkeypatch):
        routes = {
            "https://geoconfirmed.org/api/Conflict": OSError("gc down"),
            "https://api.gdeltproject.org/api/v2/doc/doc": OSError("gd down"),
        }
        install(monkeypatch, routes)
        with pytest.raises(live.LiveFeedError):
            live.get_events()

    def test_events_validates_limit(self):
        with pytest.raises(ValueError):
            live.get_events(limit=0)
        with pytest.raises(ValueError):
            live.get_events(limit=51)


# ── Service + API surface ───────────────────────────────────────────────────


class TestLiveApi:
    def test_api_live_catalog(self, client, monkeypatch):
        fresh = fresh_tle(ISS)
        install(monkeypatch, TestLiveCatalog()._routes(fresh))
        response = client.get("/v1/catalog/live")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["live"] is True and body["objects"][0]["line1"] == fresh[0]
        assert body["source"] == "CelesTrak GP (live)"

    def test_api_live_catalog_upstream_failure_is_502(self, client, monkeypatch):
        install(monkeypatch, {GP_URL.format(group=group): OSError("down") for group in live.LIVE_GROUPS})
        response = client.get("/v1/catalog/live")
        assert response.status_code == 502
        assert "CelesTrak" in response.json()["detail"]

    def test_api_live_hazards(self, client, monkeypatch):
        install(monkeypatch, hazard_routes())
        response = client.get("/v1/live/hazards")
        assert response.status_code == 200, response.text
        assert len(response.json()["earthquakes"]) == 2

    def test_api_live_hazards_upstream_failure_is_502(self, client, monkeypatch):
        install(monkeypatch, {prefix: OSError("down") for prefix in hazard_routes()})
        response = client.get("/v1/live/hazards")
        assert response.status_code == 502

    def test_api_live_events(self, client, monkeypatch):
        install(monkeypatch, event_routes())
        response = client.get("/v1/live/events")
        assert response.status_code == 200, response.text
        assert len(response.json()["conflicts"]) == 2

    def test_api_live_events_upstream_failure_is_502(self, client, monkeypatch):
        install(
            monkeypatch,
            {
                "https://geoconfirmed.org/api/Conflict": OSError("gc down"),
                "https://api.gdeltproject.org/api/v2/doc/doc": OSError("gd down"),
            },
        )
        response = client.get("/v1/live/events")
        assert response.status_code == 502

    def test_api_live_aviation(self, client, monkeypatch):
        install(monkeypatch, aviation_routes())
        response = client.get("/v1/live/aviation?lat=30.0444&lon=31.2357&radius_nm=250")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["aircraft"][0]["callsign"] == "PGT3DR"
        assert body["airports"]

    @pytest.mark.parametrize(
        "query",
        ["lat=91", "lat=-91", "lon=181", "lon=-181", "radius_nm=0", "radius_nm=251", "radius_nm=-5"],
    )
    def test_api_live_aviation_rejects_invalid_query(self, client, query):
        response = client.get(f"/v1/live/aviation?{query}")
        assert response.status_code == 422, (query, response.text)

    def test_api_live_aviation_all_sources_down_is_502(self, client, monkeypatch):
        install(
            monkeypatch,
            {
                "https://api.adsb.lol/v2/point/": OSError("a"),
                "https://davidmegginson.github.io/ourairports-data/airports.csv": OSError("b"),
                "https://nasstatus.faa.gov/api/airport-status-information": OSError("c"),
            },
        )
        response = client.get("/v1/live/aviation")
        assert response.status_code == 502

    def test_info_lists_live_modules_and_capabilities(self):
        info = service.get_info()
        assert set(info["modules"]["live"]) == {"catalog", "aviation", "events", "hazards"}
        assert any("live" in item.lower() for item in info["capabilities"])

    def test_service_wrappers_validate_and_delegate(self, client, monkeypatch):
        with pytest.raises(ValueError):
            service.live_aviation(95.0, 0.0, 100.0)
        with pytest.raises(ValueError):
            service.live_hazards(200)
        install(monkeypatch, aviation_routes())
        result = service.live_aviation(30.0444, 31.2357, 250.0)
        assert result["aircraft"][0]["hex"] == "4bb841"

    def test_console_exposes_live_view_and_refresh_control(self, client):
        page = client.get("/").text
        assert 'id="view-live"' in page
        assert 'data-view="live"' in page
        assert 'id="live-refresh"' in page
        assert 'id="catalog-refresh"' in page
        assert "loadLiveFeeds" in page or "loadLiveFeeds" in (client.get("/assets/app.js").text)
