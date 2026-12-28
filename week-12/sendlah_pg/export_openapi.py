"""Write the API contract to week-12/openapi.json: python -m sendlah_pg.export_openapi"""

import json
from pathlib import Path

from sendlah_pg.app import app

OPENAPI_FILE = Path(__file__).resolve().parent.parent / "openapi.json"


def render() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    OPENAPI_FILE.write_text(render(), encoding="utf-8")
    print(f"wrote {OPENAPI_FILE}")
