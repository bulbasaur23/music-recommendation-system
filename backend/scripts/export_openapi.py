"""Write the API's OpenAPI schema to a file (Task 10).

The frontend generates its TypeScript types from it (`npm run gen:api` in frontend/),
and CI regenerates them to check the committed types still match the API.
Builds the app without starting it: no database, model or network needed.

    uv run python scripts/export_openapi.py ../frontend/node_modules/.tmp/openapi.json
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run from anywhere

from app.main import create_app  # noqa: E402


def main(path: str) -> None:
    schema = create_app().openapi()
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: export_openapi.py OUTPUT.json")
    main(sys.argv[1])
