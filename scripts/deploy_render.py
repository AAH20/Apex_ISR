"""Deploy Apex ISR to Render as a free web service running the published image.

The service pulls ``ghcr.io/aah20/apex-isr:<version>`` (public, multi-arch) and is
created with the Render API (``POST /v1/services``, ``type: web_service``,
``serviceDetails.env: image``, ``plan: free``). After creation (or reuse of an
existing service with the same name) the script waits for the service URL and then
for ``GET <url>/health`` to return ``{"status": "ok"}``.

Credentials are never taken from argv and never printed. The API key is read from
``RENDER_API_KEY`` or ``~/.config/render/api_key``::

    mkdir -p ~/.config/render && pbpaste > ~/.config/render/api_key && chmod 600 ~/.config/render/api_key

Usage::

    python scripts/deploy_render.py --dry-run --owner-id tea-...   # print the request plan
    python scripts/deploy_render.py                                # create + verify /health
    python scripts/deploy_render.py --timeout 900                  # longer cold start

If the API key can reach more than one workspace, pass ``--owner-id`` (the
``tea-...`` / ``usr-...`` id; the script prints visible workspaces on conflict).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
API_BASE = "https://api.render.com/v1"
IMAGE_REPO = "ghcr.io/aah20/apex-isr"
SERVICE_NAME = "apex-isr"
DEFAULT_REGION = "frankfurt"
DEFAULT_PLAN = "free"
DEFAULT_HEALTH_PATH = "/health"
DEFAULT_KEY_FILE = Path.home() / ".config" / "render" / "api_key"
DEFAULT_TIMEOUT = 600.0
POLL_INTERVAL = 5.0


class DeployError(RuntimeError):
    """A precondition or Render API failure."""


def default_image() -> str:
    """Return ``ghcr.io/aah20/apex-isr:<version>`` for the package version on disk."""
    init = ROOT / "src" / "apex_isr" / "__init__.py"
    match = re.search(r'__version__\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8"))
    return f"{IMAGE_REPO}:{match.group(1) if match else 'latest'}"


def load_api_key(env: dict[str, str] | None = None, key_file: Path | None = None) -> str:
    """Return the Render API key from the environment or the 0600 key file."""
    source = os.environ if env is None else env
    from_env = source.get("RENDER_API_KEY", "").strip()
    if from_env:
        return from_env
    path = DEFAULT_KEY_FILE if key_file is None else Path(key_file)
    if path.is_file():
        from_file = path.read_text(encoding="utf-8").strip()
        if from_file:
            return from_file
    raise DeployError(
        "Render API key not found. Set RENDER_API_KEY or write the key to "
        f"{DEFAULT_KEY_FILE} (chmod 600)."
    )


def api_request(
    method: str, path: str, token: str, payload: dict[str, Any] | None = None, timeout: float = 60.0
) -> Any:
    """Call the Render API and decode JSON. Raises DeployError on HTTP/network failure."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"{API_BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:600]
        raise DeployError(f"{method} {path} failed: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise DeployError(f"{method} {path} failed: {exc.reason}") from exc
    if not body.strip():
        return None
    try:
        return json.loads(body)
    except ValueError as exc:
        raise DeployError(f"{method} {path} returned non-JSON body: {body[:200]!r}") from exc


def build_create_payload(
    name: str,
    owner_id: str,
    image_path: str,
    region: str = DEFAULT_REGION,
    plan: str = DEFAULT_PLAN,
    health_check_path: str = DEFAULT_HEALTH_PATH,
) -> dict[str, Any]:
    """Return the ``POST /v1/services`` body for a free image-backed web service."""
    return {
        "type": "web_service",
        "name": name,
        "ownerId": owner_id,
        "image": {"ownerId": owner_id, "imagePath": image_path},
        "serviceDetails": {
            "env": "image",
            "region": region,
            "plan": plan,
            "healthCheckPath": health_check_path,
        },
    }


def select_owner(owner_items: list[dict[str, Any]], requested: str | None = None) -> str:
    """Pick the workspace id: explicit request, or the only visible workspace."""
    if requested:
        return requested
    owners = [item.get("owner", item) for item in owner_items]
    ids = [owner["id"] for owner in owners if isinstance(owner, dict) and owner.get("id")]
    if not ids:
        raise DeployError("No Render workspaces are visible to this API key.")
    if len(ids) > 1:
        names = ", ".join(f"{o.get('name', '?')}={o['id']}" for o in owners if isinstance(o, dict) and o.get("id"))
        raise DeployError(f"Multiple Render workspaces found ({names}); pass --owner-id.")
    return ids[0]


def find_service(items: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    """Find a service by name in a ``/v1/services`` list response (wrapped or bare items)."""
    for item in items:
        service = item.get("service", item)
        if isinstance(service, dict) and service.get("name") == name:
            return service
    return None


def describe_service(service: dict[str, Any]) -> dict[str, Any]:
    """Summarise a service object from the API."""
    details = service.get("serviceDetails") or {}
    return {
        "id": service.get("id"),
        "name": service.get("name"),
        "image": service.get("imagePath"),
        "url": details.get("url") or service.get("url"),
        "dashboard_url": service.get("dashboardUrl"),
        "plan": details.get("plan"),
        "suspended": service.get("suspended"),
    }


def health_is_ok(status: int, body: str) -> bool:
    """True when the health endpoint answered HTTP 200 with ``{"status": "ok"}``."""
    if status != 200:
        return False
    try:
        decoded = json.loads(body)
    except ValueError:
        return False
    return isinstance(decoded, dict) and decoded.get("status") == "ok"


def list_services(token: str, limit: int = 100, max_pages: int = 10) -> list[dict[str, Any]]:
    """List all services visible to the token (cursor pagination)."""
    items: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(max_pages):
        path = f"/services?limit={limit}"
        if cursor:
            path += f"&cursor={urllib.parse.quote(cursor, safe='')}"
        page = api_request("GET", path, token) or []
        if not isinstance(page, list):
            raise DeployError(f"Unexpected /services response: {str(page)[:200]}")
        items.extend(page)
        if len(page) < limit or not page:
            break
        last = page[-1]
        cursor = last.get("cursor") if isinstance(last, dict) else None
        if not cursor:
            break
    return items


def wait_for_service_url(token: str, service: dict[str, Any], timeout: float) -> dict[str, Any]:
    """Wait until the service has a public URL; returns the refreshed service summary."""
    summary = describe_service(service)
    if summary["url"]:
        return summary
    service_id = summary["id"]
    if not service_id:
        raise DeployError("Created service has no id in the API response.")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL)
        fresh = api_request("GET", f"/services/{service_id}", token) or {}
        summary = describe_service(fresh.get("service", fresh))
        if summary["url"]:
            return summary
    raise DeployError(f"Service {service_id} did not get a URL within {timeout:.0f}s")


def wait_for_health(health_url: str, timeout: float) -> dict[str, Any]:
    """Poll the health endpoint until it reports OK, or raise DeployError on timeout."""
    deadline = time.monotonic() + timeout
    attempt = 0
    last = "no response yet"
    while True:
        attempt += 1
        status = 0
        body = ""
        try:
            with urllib.request.urlopen(health_url, timeout=30) as response:
                status = response.status
                body = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            status = exc.code
            body = exc.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = str(getattr(exc, "reason", exc))
        if health_is_ok(status, body):
            return {"url": health_url, "status": status, "body": body, "attempts": attempt}
        if status:
            last = f"HTTP {status} {body[:200]}"
        print(f"[{attempt}] waiting for {health_url}: {last}", file=sys.stderr)
        if time.monotonic() >= deadline:
            raise DeployError(f"{health_url} not healthy after {timeout:.0f}s (last: {last})")
        time.sleep(POLL_INTERVAL)


def build_requests_plan(args: argparse.Namespace, payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The API calls the real run performs, for ``--dry-run`` output."""
    return [
        {"method": "GET", "url": f"{API_BASE}/owners"},
        {"method": "GET", "url": f"{API_BASE}/services"},
        {"method": "POST", "url": f"{API_BASE}/services", "body": payload},
        {"method": "GET", "url": f"<service url>{args.health_path}"},
    ]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deploy Apex ISR to Render (free image-backed web service).")
    parser.add_argument("--name", default=SERVICE_NAME, help=f"Render service name (default {SERVICE_NAME})")
    parser.add_argument("--image", default=default_image(), help="Container image (default: package version on GHCR)")
    parser.add_argument("--region", default=DEFAULT_REGION, help=f"Render region (default {DEFAULT_REGION})")
    parser.add_argument("--plan", default=DEFAULT_PLAN, help=f"Instance plan (default {DEFAULT_PLAN})")
    parser.add_argument("--health-path", default=DEFAULT_HEALTH_PATH, help="Health check path (default /health)")
    parser.add_argument("--owner-id", default=None, help="Render workspace id (required if the key sees several)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Seconds to wait for /health")
    parser.add_argument("--dry-run", action="store_true", help="Print the API plan and exit; no key needed")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.dry_run:
        payload = build_create_payload(
            name=args.name,
            owner_id=args.owner_id or "<owner-id>",
            image_path=args.image,
            region=args.region,
            plan=args.plan,
            health_check_path=args.health_path,
        )
        doc = {
            "dry_run": True,
            "service_name": args.name,
            "image": args.image,
            "requests": build_requests_plan(args, payload),
        }
        print(json.dumps(doc, indent=2, sort_keys=True))
        return 0

    try:
        token = load_api_key()
        owner_id = args.owner_id or select_owner(api_request("GET", "/owners", token) or [])
        existing = find_service(list_services(token), args.name)
        if existing is not None:
            action = "existing"
            service = existing
        else:
            created = api_request(
                "POST",
                "/services",
                token,
                payload=build_create_payload(
                    name=args.name,
                    owner_id=owner_id,
                    image_path=args.image,
                    region=args.region,
                    plan=args.plan,
                    health_check_path=args.health_path,
                ),
            )
            service = (created or {}).get("service", created or {})
            action = "created"
        summary = wait_for_service_url(token, service, timeout=min(args.timeout, 300.0))
        health_url = f"{summary['url'].rstrip('/')}{args.health_path}"
        health = wait_for_health(health_url, timeout=args.timeout)
        print(
            json.dumps(
                {
                    "action": action,
                    "service_id": summary["id"],
                    "service_url": summary["url"],
                    "dashboard_url": summary["dashboard_url"],
                    "image": summary["image"],
                    "plan": summary["plan"],
                    "health": health,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    except DeployError as exc:
        print(f"deploy_render: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
