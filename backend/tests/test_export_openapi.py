"""scripts/export_openapi.py: the API's schema for the frontend's generated types (Task 10)."""

import json
import subprocess
import sys
from pathlib import Path


def test_export_writes_the_api_schema(tmp_path: Path):
    out = tmp_path / "openapi.json"
    subprocess.run(
        [sys.executable, "scripts/export_openapi.py", str(out)],
        check=True,
        cwd=Path(__file__).parents[1],
        timeout=120,
    )
    schema = json.loads(out.read_text(encoding="utf-8"))
    assert "/api/map" in schema["paths"]
    assert {"MapOut", "MapSongs", "SongOut", "RecommendationsOut"} <= set(
        schema["components"]["schemas"]
    )
    assert "map" in schema["components"]["schemas"]["SongOut"]["properties"]
