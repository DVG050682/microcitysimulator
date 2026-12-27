"""JSON save files for local MySimCity sessions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .core import City, Tile, TileKind


SAVE_VERSION = 1


def default_save_path() -> Path:
    """Return a per-user save location without writing outside it."""
    from os import environ

    base = Path(environ.get("LOCALAPPDATA", Path.home()))
    return base / "MySimCity" / "city.json"


def save_city(city: City, path: Path | None = None) -> Path:
    destination = path or default_save_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": SAVE_VERSION,
        "width": city.width,
        "height": city.height,
        "funds": city.funds,
        "month": city.month,
        "year": city.year,
        "tax_rate": city.tax_rate,
        "tiles": [
            [
                {"kind": tile.kind.value, "population": tile.population}
                for tile in row
            ]
            for row in city.tiles
        ],
    }
    destination.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return destination


def load_city(path: Path | None = None) -> City:
    source = path or default_save_path()
    payload: Any = json.loads(source.read_text(encoding="utf-8"))
    if payload.get("version") != SAVE_VERSION:
        raise ValueError("This save file version is not supported.")

    city = City(
        width=int(payload["width"]),
        height=int(payload["height"]),
        funds=int(payload["funds"]),
    )
    rows = payload["tiles"]
    if len(rows) != city.height or any(len(row) != city.width for row in rows):
        raise ValueError("The save file has an invalid map size.")

    city.tiles = [
        [
            Tile(
                kind=TileKind[item["kind"].upper()],
                population=max(0, int(item.get("population", 0))),
            )
            for item in row
        ]
        for row in rows
    ]
    city.month = min(12, max(1, int(payload.get("month", 1))))
    city.year = max(1900, int(payload.get("year", 1900)))
    city.tax_rate = min(20, max(0, int(payload.get("tax_rate", 7))))
    city._update_power()
    return city