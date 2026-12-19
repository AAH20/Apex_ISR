"""Tests for ``scripts/deploy_render.py`` — Render deployment helper."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from apex_isr import __version__

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "deploy_render.py"


def _load():
    spec = importlib.util.spec_from_file_location("deploy_render", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def dr():
    return _load()


class TestLoadApiKey:
    def test_from_env(self, dr, monkeypatch):
        monkeypatch.setenv("RENDER_API_KEY", "rnd_from_env")
        assert dr.load_api_key(key_file=Path("/nonexistent/key")) == "rnd_from_env"

    def test_from_file(self, dr, tmp_path, monkeypatch):
        monkeypatch.delenv("RENDER_API_KEY", raising=False)
        key = tmp_path / "api_key"
        key.write_text("rnd_from_file\n", encoding="utf-8")
        assert dr.load_api_key(key_file=key) == "rnd_from_file"

    def test_missing_raises(self, dr, tmp_path, monkeypatch):
        monkeypatch.delenv("RENDER_API_KEY", raising=False)
        with pytest.raises(dr.DeployError):
            dr.load_api_key(key_file=tmp_path / "absent")


class TestPayload:
    def test_create_payload(self, dr):
        payload = dr.build_create_payload(
            name="apex-isr", owner_id="tea-owner", image_path="ghcr.io/aah20/apex-isr:0.3.0"
        )
        assert payload["type"] == "web_service"
        assert payload["name"] == "apex-isr"
        assert payload["ownerId"] == "tea-owner"
        assert payload["image"] == {"ownerId": "tea-owner", "imagePath": "ghcr.io/aah20/apex-isr:0.3.0"}
        assert payload["serviceDetails"] == {
            "env": "image",
            "region": "frankfurt",
            "plan": "free",
            "healthCheckPath": "/health",
        }

    def test_create_payload_custom_region(self, dr):
        payload = dr.build_create_payload(name="x", owner_id="tea-1", image_path="img", region="oregon")
        assert payload["serviceDetails"]["region"] == "oregon"


class TestSelectOwner:
    def test_single(self, dr):
        owners = [{"owner": {"id": "tea-1", "name": "Personal"}, "cursor": "c1"}]
        assert dr.select_owner(owners) == "tea-1"

    def test_requested_wins(self, dr):
        owners = [{"owner": {"id": "tea-1"}}, {"owner": {"id": "tea-2"}}]
        assert dr.select_owner(owners, requested="tea-2") == "tea-2"

    def test_multiple_requires_requested(self, dr):
        owners = [{"owner": {"id": "tea-1", "name": "A"}}, {"owner": {"id": "tea-2", "name": "B"}}]
        with pytest.raises(dr.DeployError):
            dr.select_owner(owners)

    def test_empty_raises(self, dr):
        with pytest.raises(dr.DeployError):
            dr.select_owner([])


class TestFindService:
    def test_finds_wrapped_item(self, dr):
        services = [{"service": {"id": "srv-1", "name": "other"}}, {"service": {"id": "srv-2", "name": "apex-isr"}}]
        found = dr.find_service(services, "apex-isr")
        assert found is not None and found["id"] == "srv-2"

    def test_finds_bare_item(self, dr):
        found = dr.find_service([{"id": "srv-9", "name": "apex-isr"}], "apex-isr")
        assert found is not None and found["id"] == "srv-9"

    def test_none_when_absent(self, dr):
        assert dr.find_service([{"service": {"id": "srv-1", "name": "x"}}], "apex-isr") is None


class TestHealth:
    def test_ok(self, dr):
        assert dr.health_is_ok(200, '{"status": "ok"}') is True

    def test_wrong_status(self, dr):
        assert dr.health_is_ok(503, '{"status": "ok"}') is False

    def test_bad_json(self, dr):
        assert dr.health_is_ok(200, "not json") is False

    def test_describe_service(self, dr):
        info = dr.describe_service(
            {
                "id": "srv-1",
                "name": "apex-isr",
                "imagePath": "ghcr.io/aah20/apex-isr:0.3.0",
                "dashboardUrl": "https://dashboard.render.com/web/srv-1",
                "serviceDetails": {"url": "https://apex-isr.onrender.com", "plan": "free"},
            }
        )
        assert info["url"] == "https://apex-isr.onrender.com"
        assert info["image"] == "ghcr.io/aah20/apex-isr:0.3.0"
        assert info["dashboard_url"] == "https://dashboard.render.com/web/srv-1"


class TestDryRun:
    def test_dry_run_prints_plan_without_secret(self, dr):
        env = dict(os.environ, RENDER_API_KEY="rnd_super_secret_value")
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--dry-run", "--owner-id", "tea-test"],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert "rnd_super_secret_value" not in proc.stdout
        assert "rnd_super_secret_value" not in proc.stderr
        doc = json.loads(proc.stdout)
        expected_image = dr.default_image()
        assert doc["dry_run"] is True
        assert doc["image"] == expected_image
        assert expected_image == f"ghcr.io/aah20/apex-isr:{__version__}"
        assert doc["requests"][0]["method"] == "GET"
        create = next(r for r in doc["requests"] if r["method"] == "POST")
        assert create["body"]["image"]["imagePath"] == expected_image
        assert create["body"]["serviceDetails"]["plan"] == "free"
        assert create["body"]["serviceDetails"]["healthCheckPath"] == "/health"

    def test_dry_run_without_key_or_owner_still_works(self):
        env = {k: v for k, v in os.environ.items() if k != "RENDER_API_KEY"}
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--dry-run"],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        doc = json.loads(proc.stdout)
        assert doc["dry_run"] is True
