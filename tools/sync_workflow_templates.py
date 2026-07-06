#!/usr/bin/env python3
"""Upsert workflow templates from JSON files into canvas_template."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.db.services.canvas_service import CanvasTemplateService  # noqa: E402


def load_templates(path: Path) -> list[dict]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, list) else [loaded]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--path",
        default=str(REPO_ROOT / "agent" / "workflow_templates" / "workflow_component_templates.json"),
        help="Template JSON file path.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    path = Path(args.path)
    templates = load_templates(path)

    created = 0
    updated = 0
    for template in templates:
        try:
            CanvasTemplateService.save(**template)
            created += 1
        except Exception:
            CanvasTemplateService.update_by_id(template["id"], template)
            updated += 1

    print(f"synced templates={len(templates)} created={created} updated={updated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
