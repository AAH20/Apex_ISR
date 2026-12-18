"""Minimal MCP (Model Context Protocol) stdio server for Apex ISR.

Speaks JSON-RPC 2.0 over newline-delimited stdin/stdout and implements the
subset of MCP that agent hosts need: ``initialize``, ``tools/list``,
``tools/call`` and ``ping``. No third-party dependencies.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any

from . import __version__, service

PROTOCOL_VERSION = "2024-11-05"


def _tle_properties() -> dict[str, Any]:
    return {
        "line1": {"type": "string", "description": "TLE line 1 (69 chars, starts with '1 ')"},
        "line2": {"type": "string", "description": "TLE line 2 (69 chars, starts with '2 ')"},
    }


TOOLS: list[dict[str, Any]] = [
    {
        "name": "isr_parse_tle",
        "description": "Parse a two-line element set and return its orbital elements.",
        "inputSchema": {
            "type": "object",
            "properties": _tle_properties(),
            "required": ["line1", "line2"],
        },
    },
    {
        "name": "isr_propagate",
        "description": "Propagate a TLE with SGP4/SDP4 at the given times since epoch (minutes).",
        "inputSchema": {
            "type": "object",
            "properties": {
                **_tle_properties(),
                "tsince_minutes": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Times since epoch in minutes (default [0])",
                },
            },
            "required": ["line1", "line2"],
        },
    },
    {
        "name": "isr_conjunction",
        "description": (
            "Conjunction analysis for two ECI state vectors (position in metres, "
            "velocity in m/s): closest approach, collision probability and CDM."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "object1": {"type": "object", "description": "position, velocity, optional covariance/epoch/object_id"},
                "object2": {"type": "object", "description": "position, velocity, optional covariance/epoch/object_id"},
                "hard_body_radius": {"type": "number", "description": "Combined hard-body radius (m)"},
            },
            "required": ["object1", "object2"],
        },
    },
    {
        "name": "isr_screen_tles",
        "description": "Screen a TLE catalog pairwise for close approaches over a time window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tles": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": _tle_properties(),
                        "required": ["line1", "line2"],
                    },
                },
                "window_minutes": {"type": "number"},
                "step_minutes": {"type": "number"},
                "threshold_km": {"type": "number"},
                "hard_body_radius": {"type": "number"},
            },
            "required": ["tles"],
        },
    },
    {
        "name": "isr_assess_threat",
        "description": "Assess the threat level of a track and return an alert.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "track": {"type": "object", "description": "position, velocity, altitude, status, hits, history"},
                "context": {"type": "object", "description": "asset_position, asset_radius"},
            },
            "required": ["track"],
        },
    },
    {
        "name": "isr_resolve_entities",
        "description": "Resolve multi-INT observations into entities with confidence scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "observations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source": {"type": "string"},
                            "entity_type": {"type": "string"},
                            "name": {"type": "string"},
                            "aliases": {"type": "array", "items": {"type": "string"}},
                            "attributes": {"type": "object"},
                            "location": {"type": "array", "items": {"type": "number"}},
                            "reliability": {"type": "number"},
                        },
                        "required": ["source", "entity_type", "name"],
                    },
                }
            },
            "required": ["observations"],
        },
    },
    {
        "name": "isr_to_cot",
        "description": "Encode a track as a Cursor-on-Target (CoT) v2.0 XML event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "uid": {"type": "string", "description": "Unique event identifier"},
                "lat": {"type": "number", "description": "Latitude in degrees [-90, 90]"},
                "lon": {"type": "number", "description": "Longitude in degrees [-180, 180]"},
                "hae": {"type": "number", "description": "Height above ellipsoid (m)"},
                "cot_type": {"type": "string", "description": "CoT type code (default a-u-G)"},
                "time": {"type": "string", "description": "ISO-8601 event time"},
                "stale_seconds": {"type": "number", "description": "Seconds until stale (default 120)"},
                "callsign": {"type": "string"},
                "speed": {"type": "number"},
                "course": {"type": "number"},
                "remarks": {"type": "string"},
            },
            "required": ["uid", "lat", "lon"],
        },
    },
]


def _tool_parse_tle(args: dict[str, Any]) -> dict[str, Any]:
    return service.parse_tle(args["line1"], args["line2"])


def _tool_propagate(args: dict[str, Any]) -> dict[str, Any]:
    return service.propagate(args["line1"], args["line2"], args.get("tsince_minutes"))


def _tool_conjunction(args: dict[str, Any]) -> dict[str, Any]:
    return service.conjunction_from_states(
        args["object1"], args["object2"], args.get("hard_body_radius", 0.0)
    )


def _tool_screen_tles(args: dict[str, Any]) -> dict[str, Any]:
    return service.screen_tles(
        args["tles"],
        window_minutes=args.get("window_minutes", 1440.0),
        step_minutes=args.get("step_minutes", 10.0),
        threshold_km=args.get("threshold_km", 10.0),
        hard_body_radius=args.get("hard_body_radius", 0.0),
    )


def _tool_assess_threat(args: dict[str, Any]) -> dict[str, Any]:
    return service.assess_threat(args["track"], args.get("context"))


def _tool_resolve_entities(args: dict[str, Any]) -> dict[str, Any]:
    return service.resolve_entities(args["observations"])


def _tool_to_cot(args: dict[str, Any]) -> dict[str, Any]:
    return service.format_cot(
        args["uid"],
        args["lat"],
        args["lon"],
        args.get("hae", 0.0),
        cot_type=args.get("cot_type", "a-u-G"),
        time=args.get("time"),
        stale_seconds=args.get("stale_seconds", 120.0),
        callsign=args.get("callsign"),
        speed=args.get("speed"),
        course=args.get("course"),
        remarks=args.get("remarks"),
    )


TOOL_HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "isr_parse_tle": _tool_parse_tle,
    "isr_propagate": _tool_propagate,
    "isr_conjunction": _tool_conjunction,
    "isr_screen_tles": _tool_screen_tles,
    "isr_assess_threat": _tool_assess_threat,
    "isr_resolve_entities": _tool_resolve_entities,
    "isr_to_cot": _tool_to_cot,
}


def _ok(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _err(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def handle_request(message: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC request/notification. Returns None for notifications."""
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params") or {}

    if method == "initialize":
        version = params.get("protocolVersion")
        if not isinstance(version, str) or not version:
            version = PROTOCOL_VERSION
        return _ok(
            request_id,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "apex-isr", "version": __version__},
            },
        )

    if method in ("notifications/initialized", "initialized"):
        return None

    if method == "ping":
        return _ok(request_id, {})

    if method == "tools/list":
        return _ok(request_id, {"tools": TOOLS})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        handler = TOOL_HANDLERS.get(name or "")
        if handler is None:
            return _err(request_id, -32602, f"Unknown tool: {name!r}")
        if not isinstance(arguments, dict):
            return _err(request_id, -32602, "arguments must be an object")
        try:
            result = handler(arguments)
        except Exception as exc:  # noqa: BLE001 - report tool errors as isError content
            return _ok(
                request_id,
                {
                    "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                    "isError": True,
                },
            )
        return _ok(
            request_id,
            {
                "content": [
                    {"type": "text", "text": json.dumps(result, indent=2, default=str)}
                ],
                "isError": False,
            },
        )

    if method == "resources/list":
        return _ok(request_id, {"resources": []})

    if method == "prompts/list":
        return _ok(request_id, {"prompts": []})

    return _err(request_id, -32601, f"Method not found: {method!r}")


def _write(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def main() -> None:
    """Serve MCP over stdin/stdout until EOF."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            _write(_err(None, -32700, "Parse error"))
            continue
        if not isinstance(message, dict):
            _write(_err(None, -32600, "Invalid Request"))
            continue
        response = handle_request(message)
        if response is not None:
            _write(response)


if __name__ == "__main__":  # pragma: no cover
    main()
