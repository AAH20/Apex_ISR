"""Tests for the single-page console shipped in ``apex_isr/static``."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apex_isr import __version__, service
from apex_isr.api import app
from apex_isr.landing import render_index

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "apex_isr" / "static"
VIEW_IDS = ("overview", "catalog", "conjunctions", "passes", "threat", "entities", "cot", "api", "live", "buyers")


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


class TestRenderIndex:
    def test_version_injected(self):
        page = render_index(service.get_info())
        assert __version__ in page
        assert "__VERSION__" not in page

    def test_structure_and_assets(self):
        page = render_index(service.get_info())
        for marker in (
            '<link rel="stylesheet" href="/assets/styles.css">',
            '<script defer src="/assets/world.js"></script>',
            '<script type="module" src="/assets/app.js"></script>',
            '<canvas id="globe"',
            'id="palette"',
            'id="live-refresh"',
            'id="catalog-refresh"',
            'id="overlay-detail"',
            'id="globe-layers-status"',
            'id="layer-hazards"',
            'id="layer-conflicts"',
            'id="layer-aircraft"',
            'id="time-play"',
            'id="time-forward"',
            'data-theater="europe"',
            'id="live-activity-list"',
            'id="live-activity-summary"',
            'id="globe-coords"',
            'data-activity-filter="aircraft"',
            'id="globe-expand"',
            'id="globe-measure"',
            'id="globe-panel"',
            'id="measure-readout"',
            'id="shortcuts"',
            'id="shortcuts-open"',
            'id="icp-grid"',
            'id="growth-form"',
            'id="growth-median"',
            'id="growth-customer-rows"',
            'id="growth-rate-list"',
            'id="growth-period"',
            'id="growth-contract-list"',
            'id="growth-contract-sub"',
            'id="buyer-signals"',
            'id="fit-summary"',
            'id="fit-clear"',
            'id="fit-brief"',
            'id="buyer-procurement"',
            'id="procurement-list"',
            'id="procurement-count"',
            'id="runbook-steps"',
            'id="runbook-sub"',
            'id="runbook-note"',
            'id="evidence-list"',
            'id="evidence-sub"',
            'id="evidence-note"',
            'id="buyer-trust"',
            'id="trust-flow"',
            'id="trust-list"',
            'id="trust-sub"',
            'id="trust-note"',
            'id="buyer-contact-panel"',
            'id="buyer-contact"',
            'id="contact-copy-btn"',
            'id="contact-status"',
            'id="buyer-brief"',
            'id="buyer-brief-text"',
            'id="brief-copy"',
            'id="brief-download"',
            'id="growth-curve-list"',
            'id="growth-curve-sub"',
            'id="growth-dist-list"',
            'id="growth-dist-sub"',
            'id="growth-comp-rows"',
            'id="growth-comp-sub"',
            'id="growth-composition-empty"',
            'id="growth-bridge-list"',
            'id="growth-bridge-sub"',
            'id="growth-bridge-empty"',
            'id="growth-bridge-note"',
            'id="growth-cohort-rows"',
            'id="growth-cohort-sub"',
            'id="growth-cohorts-empty"',
            'id="growth-cohort-milestone-rows"',
            'id="growth-cohort-milestones-sub"',
            'id="growth-cohort-milestones-empty"',
            'class="skip-link"',
            "<main",
            "<nav",
            "<footer",
        ):
            assert marker in page

    def test_all_views_present(self):
        page = render_index(service.get_info())
        for view in VIEW_IDS:
            assert f'id="view-{view}"' in page
            assert f'data-view="{view}"' in page

    def test_escapes_version(self):
        page = render_index({"version": '<script>alert("x")</script>'})
        assert "<script>alert(" not in page
        assert "&lt;script&gt;" in page


class TestStaticAssets:
    @pytest.mark.parametrize(
        ("name", "needle"),
        [
            ("styles.css", "--motion-fast"),
            ("app.js", "createGlobe"),
            ("app.js", "loadLiveFeeds"),
            ("app.js", "loadGlobeLayer"),
            ("app.js", "selectOverlay"),
            ("app.js", "startTimeline"),
            ("app.js", "renderLiveActivity"),
            ("app.js", "activityFilter"),
            ("app.js", "openShortcuts"),
            ("app.js", "toggleGlobeExpanded"),
            ("app.js", "setMeasureMode"),
            ("app.js", "measureDistanceKm"),
            ("app.js", "updateTimeLabels"),
            ("app.js", "loadBuyers"),
            ("app.js", "runGrowthScenario"),
            ("app.js", "renderGrowthResult"),
            ("app.js", "renderContractGrowth"),
            ("app.js", "formatPeriodLabel"),
            ("app.js", "renderBuyerSignals"),
            ("app.js", "runBuyerMatch"),
            ("app.js", "applyBuyerMatch"),
            ("app.js", "renderParallelCurve"),
            ("app.js", "renderParallelDistribution"),
            ("app.js", "renderStartComposition"),
            ("app.js", "renderStartBridge"),
            ("app.js", "renderParallelCohorts"),
            ("app.js", "renderCohortMilestones"),
            ("app.js", "renderProcurement"),
            ("app.js", "openBuyerBrief"),
            ("app.js", "copyBuyerBrief"),
            ("app.js", "renderRunbook"),
            ("app.js", "loadRunbook"),
            ("app.js", "copyCommand"),
            ("app.js", "renderEvidence"),
            ("app.js", "renderTrust"),
            ("app.js", "loadEvidence"),
            ("app.js", "buildContactDraft"),
            ("app.js", "updateContactDraft"),
            ("app.js", "copyEvaluationSummary"),
            ("globe.js", "createGlobe"),
            ("globe.js", "setOverlays"),
            ("globe.js", "onOverlay"),
            ("globe.js", "focusRegion"),
            ("globe.js", "drawMeasure"),
            ("globe.js", "unproject"),
            ("styles.css", ".globe-live-bar"),
            ("styles.css", ".activity-item"),
            ("styles.css", ".shortcuts-row"),
            ("styles.css", ".globe-panel--expanded"),
            ("styles.css", ".measure-readout"),
            ("styles.css", ".icp-card"),
            ("styles.css", ".icp-list"),
            ("styles.css", ".icp-disqualifier"),
            ("styles.css", ".icp-more summary"),
            ("styles.css", ".signal-chip"),
            ("styles.css", ".icp-match-badge"),
            ("styles.css", ".icp-best-badge"),
            ("styles.css", ".icp-actions"),
            ("styles.css", ".procurement-panel"),
            ("styles.css", ".buyer-brief-body"),
            ("styles.css", ".runbook-step"),
            ("styles.css", ".runbook-command"),
            ("styles.css", ".runbook-scope"),
            ("styles.css", ".evidence-item"),
            ("styles.css", ".evidence-row"),
            ("styles.css", ".trust-node"),
            ("styles.css", ".trust-fact"),
            ("styles.css", ".trust-flow"),
            ("styles.css", ".contact-actions"),
            ("styles.css", ".curve-row"),
            ("styles.css", ".dist-row"),
            ("styles.css", ".dist-label"),
            ("styles.css", ".bridge-row"),
            ("styles.css", ".bridge-fill"),
            ("styles.css", ".milestone-cell"),
            ("styles.css", ".measure-card"),
            ("styles.css", ".growth-results"),
            ("world.js", "APEX_LAND"),
            ("catalog.json", "CelesTrak"),
        ],
    )
    def test_file_exists(self, name, needle):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert needle in text

    def test_no_external_urls_in_ui_sources(self):
        for name in ("index.html", "styles.css", "app.js", "globe.js"):
            text = (STATIC / name).read_text(encoding="utf-8")
            assert "http://" not in text, name
            assert "https://" not in text, name

    def test_reduced_motion_block_is_last(self):
        css = (STATIC / "styles.css").read_text(encoding="utf-8")
        marker = "@media (prefers-reduced-motion: reduce)"
        assert marker in css
        start = css.index(marker)
        depth = 0
        end = None
        for index in range(start, len(css)):
            if css[index] == "{":
                depth += 1
            elif css[index] == "}":
                depth -= 1
                if depth == 0:
                    end = index
                    break
        assert end is not None
        assert css[end + 1 :].strip() == ""
        tail = css[start:]
        assert "--motion-fast: 1ms" in tail
        assert "animation: none" in tail
        assert "transition: none" in tail

    def test_no_important_in_styles(self):
        css = (STATIC / "styles.css").read_text(encoding="utf-8")
        assert "!important" not in css

    def test_no_inline_style_attributes_in_index(self):
        page = (STATIC / "index.html").read_text(encoding="utf-8")
        assert "style=" not in page

    def test_element_ids_are_unique(self, client):
        page = client.get("/").text
        ids = re.findall(r'\bid="([^"]+)"', page)
        duplicates = sorted({item for item in ids if ids.count(item) > 1})
        assert duplicates == []

    def test_world_data_is_plain_numbers(self):
        world = (STATIC / "world.js").read_text(encoding="utf-8")
        body = world.split("=", 1)[1].strip().rstrip(";")
        assert body.startswith("[[")
        assert not re.search(r"[A-Za-z<>]", body.replace("e", ""))


class TestRootAndAssets:
    def test_root_serves_console(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert "Apex ISR" in response.text
        assert __version__ in response.text

    @pytest.mark.parametrize(
        ("path", "content_type"),
        [
            ("/assets/styles.css", "text/css"),
            ("/assets/app.js", "javascript"),
            ("/assets/globe.js", "javascript"),
            ("/assets/world.js", "javascript"),
            ("/assets/catalog.json", "json"),
        ],
    )
    def test_assets_served(self, client, path, content_type):
        response = client.get(path)
        assert response.status_code == 200
        assert content_type in response.headers["content-type"]

    def test_assets_unknown_returns_404(self, client):
        assert client.get("/assets/does-not-exist.js").status_code == 404