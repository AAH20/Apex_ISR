"""Tests for the root landing console (``apex_isr.landing`` + ``GET /``)."""

from __future__ import annotations

import html

import pytest
from fastapi.testclient import TestClient

from apex_isr import __version__, service
from apex_isr.api import app
from apex_isr.landing import render_landing


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


class TestRenderLanding:
    def test_identity_version_and_license(self):
        page = render_landing(service.get_info())
        assert "Apex ISR" in page
        assert __version__ in page
        assert "AGPL-3.0" in page

    def test_links_to_docs_health_info(self):
        page = render_landing(service.get_info())
        for href in ('href="/docs"', 'href="/redoc"', 'href="/openapi.json"', 'href="/health"', 'href="/v1/info"'):
            assert href in page

    def test_renders_capabilities_and_not_implemented(self):
        info = service.get_info()
        page = render_landing(info)
        assert html.escape(info["capabilities"][0]) in page
        assert html.escape(info["not_implemented"][0]) in page

    def test_escapes_untrusted_text(self):
        page = render_landing(
            {
                "version": '0.0.1"><script>alert("pwn")</script>',
                "license": "<b>AGPL</b>",
                "capabilities": ["<script>alert('xss-cap')</script>"],
                "not_implemented": ["<i>none</i>"],
            }
        )
        assert "<script>alert(" not in page
        assert "&lt;script&gt;" in page
        assert "<b>AGPL</b>" not in page
        assert "<i>none</i>" not in page

    def test_console_controls_present(self):
        page = render_landing(service.get_info())
        for marker in (
            'id="propagate-form"',
            'id="cot-form"',
            'id="prop-line1"',
            'id="prop-line2"',
            'id="prop-minutes"',
            'id="prop-result"',
            'id="cot-uid"',
            'id="cot-result"',
        ):
            assert marker in page

    def test_prefills_iss_tle(self):
        page = render_landing(service.get_info())
        assert "1 25544U 98067A" in page
        assert "2 25544" in page

    def test_is_self_contained(self):
        page = render_landing(service.get_info())
        assert "http://" not in page
        assert "https://" not in page


class TestRootEndpoint:
    def test_root_serves_html_console(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        body = response.text
        assert "Apex ISR" in body
        assert __version__ in body
        assert "/docs" in body

    def test_root_is_not_json_404(self, client):
        response = client.get("/")
        assert response.status_code == 404 or response.status_code == 200
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
