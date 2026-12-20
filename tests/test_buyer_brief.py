"""Buyer evaluation brief and procurement checklist from the ICP registry."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import (
    ICPS,
    PROCUREMENT_CHECKS,
    build_buyer_brief,
    get_icp,
)

client = TestClient(app)


class TestProcurementChecks:
    def test_checks_cover_buyer_diligence_topics(self):
        assert [check.id for check in PROCUREMENT_CHECKS] == [
            "licence",
            "runtime",
            "deployment",
            "data",
            "interfaces",
            "outputs",
            "not-included",
        ]
        for check in PROCUREMENT_CHECKS:
            assert check.label.strip() and check.detail.strip()
        checks = {check.id: check for check in PROCUREMENT_CHECKS}
        assert "AGPL-3.0" in checks["licence"].detail
        assert "numpy" in checks["runtime"].detail and "sgp4" in checks["runtime"].detail
        excluded = checks["not-included"].detail.lower()
        assert "authentication" in excluded
        assert "multi-tenancy" in excluded
        assert "classified" in excluded


class TestBuyerBrief:
    def test_brief_uses_profile_registry_facts(self):
        profile = ICPS[0]
        brief = build_buyer_brief(profile.id, [], version="0.16.0")
        markdown = brief["markdown"]
        assert markdown.startswith(f"# Buyer evaluation brief — {profile.name}")
        assert "v0.16.0" in markdown
        for value in (
            profile.who,
            profile.job,
            profile.pain,
            profile.first_value,
            profile.entry,
            profile.disqualifier,
        ):
            assert value in markdown
        for item in profile.proof:
            assert item in markdown
        for item in profile.triggers:
            assert item in markdown
        for item in profile.evaluation:
            assert item in markdown
        for item in profile.expansion_playbook:
            assert item in markdown
        assert "Time to parallel contracts" in markdown
        assert "Growth rate" in markdown
        assert "none selected" in markdown
        assert brief["profile_id"] == profile.id
        assert brief["coverage"] is None
        assert brief["matched_signals"] == []
        for check in PROCUREMENT_CHECKS:
            assert check.detail in markdown

    def test_brief_marks_matched_signals_and_coverage(self):
        brief = build_buyer_brief(
            "ssa-cells", ["offline", "standards"], version="0.16.0"
        )
        assert brief["selected_signals"] == ["offline", "standards"]
        assert brief["matched_signals"] == ["offline", "standards"]
        assert brief["matched_count"] == 2
        assert brief["coverage"] == Decimal(1)
        markdown = brief["markdown"]
        assert "Offline or air-gapped analysis" in markdown
        assert "Standards-shaped output" in markdown
        assert "2 of 2 selected signals matched (100.0%)" in markdown

    def test_partial_match_reports_half_coverage(self):
        brief = build_buyer_brief(
            "research-labs", ["offline", "standards"], version="0.16.0"
        )
        assert brief["matched_signals"] == ["offline"]
        assert brief["matched_count"] == 1
        assert brief["coverage"] == Decimal("0.5")
        assert "1 of 2 selected signals matched (50.0%)" in brief["markdown"]

    def test_duplicate_signals_are_deduplicated(self):
        brief = build_buyer_brief(
            "ssa-cells", ["offline", "offline"], version="0.16.0"
        )
        assert brief["selected_signals"] == ["offline"]
        assert brief["matched_signals"] == ["offline"]
        assert brief["coverage"] == Decimal(1)

    def test_unknown_profile_or_signal_is_rejected(self):
        with pytest.raises(ValueError):
            build_buyer_brief("not-a-profile", [], version="0.16.0")
        with pytest.raises(ValueError):
            build_buyer_brief("ssa-cells", ["not-a-signal"], version="0.16.0")


class TestBuyerBriefApi:
    def test_buyers_exposes_procurement_checks(self):
        response = client.get("/v1/buyers")
        assert response.status_code == 200
        body = response.json()
        assert [item["id"] for item in body["procurement"]] == [
            check.id for check in PROCUREMENT_CHECKS
        ]

    def test_post_brief_returns_markdown_and_fit(self):
        response = client.post(
            "/v1/buyers/brief",
            json={"profile_id": "ssa-cells", "signals": ["offline"]},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["profile_id"] == "ssa-cells"
        profile = get_icp("ssa-cells")
        assert profile is not None
        assert body["profile_name"] == profile.name
        assert body["matched_signals"] == ["offline"]
        assert body["coverage"] == pytest.approx(1.0)
        assert body["title"].startswith("Buyer evaluation brief —")
        assert body["markdown"].startswith(f"# {body['title']}")

    def test_post_brief_rejects_unknown_profile(self):
        response = client.post(
            "/v1/buyers/brief", json={"profile_id": "not-a-profile", "signals": []}
        )
        assert response.status_code == 422

    def test_post_brief_rejects_unknown_signal(self):
        response = client.post(
            "/v1/buyers/brief",
            json={"profile_id": "ssa-cells", "signals": ["not-a-signal"]},
        )
        assert response.status_code == 422
