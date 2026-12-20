"""Trust and data-boundary facts for buyer due diligence."""

from __future__ import annotations

from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import TRUST_FACTS, TRUST_FLOW, build_buyer_brief

client = TestClient(app)


class TestTrustRegistry:
    def test_registry_has_unique_facts_and_flow(self):
        assert len(TRUST_FACTS) == 9
        assert len(TRUST_FLOW) == 3
        assert len({fact.id for fact in TRUST_FACTS}) == 9
        assert len({step.id for step in TRUST_FLOW}) == 3
        for fact in TRUST_FACTS:
            assert fact.topic and fact.summary and fact.boundary
        for step in TRUST_FLOW:
            assert step.label and step.detail

    def test_registry_covers_security_and_procurement_topics(self):
        text = " ".join(
            f"{fact.topic} {fact.summary} {fact.boundary}" for fact in TRUST_FACTS
        )
        for needle in (
            "no CDN",
            "no database",
            "No authentication",
            "No API keys are bundled",
            "AGPL-3.0",
            "Unclassified",
            "not legal or compliance advice",
        ):
            assert needle.lower() in text.lower() or any(
                needle.lower() in fact.boundary.lower() for fact in TRUST_FACTS
            )

    def test_trust_flows_cover_browser_service_and_optional_sources(self):
        assert [step.id for step in TRUST_FLOW] == ["console", "api", "public-feeds"]
        assert "No database" in " ".join(fact.summary for fact in TRUST_FACTS) or any(
            "no database" in fact.summary.lower() for fact in TRUST_FACTS
        )


class TestTrustApi:
    def test_buyers_endpoint_returns_trust_facts_and_flow(self):
        response = client.get("/v1/buyers")
        assert response.status_code == 200
        trust = response.json()["trust"]
        assert len(trust["facts"]) == 9
        assert len(trust["flows"]) == 3
        assert trust["facts"][0]["topic"] == "Browser network boundary"
        assert trust["flows"][0]["id"] == "console"
        for fact in trust["facts"]:
            assert fact["id"] and fact["topic"] and fact["summary"] and fact["boundary"]


class TestTrustInBrief:
    def test_brief_includes_trust_section(self):
        brief = build_buyer_brief("ssa-cells", ["offline"], version="0.19.0")
        markdown = brief["markdown"]
        assert "## Trust and data boundaries" in markdown
        assert "### Authentication and tenancy" in markdown
        assert "### Licence obligations" in markdown
        assert "AGPL-3.0" in markdown
        assert "Boundary:" in markdown
        assert "Browser console" in markdown
