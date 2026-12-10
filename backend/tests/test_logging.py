import json
import logging

from app.core.logging import JsonFormatter


def test_json_formatter_includes_event_level_and_extra_context():
    record = logging.makeLogRecord(
        {"name": "test", "levelname": "INFO", "msg": "track_ingested", "track_id": 42}
    )

    line = json.loads(JsonFormatter().format(record))

    assert line["event"] == "track_ingested"
    assert line["level"] == "INFO"
    assert line["track_id"] == 42
    assert "ts" in line
