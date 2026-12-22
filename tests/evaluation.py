"""Explicit opt-in to 40 live workflows. Reuse the real test DB and Uvicorn lifecycle."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from data.audit import SHA256
from evals.capture import capture
from evals.metrics import publish


async def test_live_sample(catalog, app, http, engine, clock):
    name = os.environ["GENIE_RUN_LABEL"]
    target = Path("evals/results") / name
    settings = app.state.settings
    config = settings.model_dump(
        include={
            "genie_provider",
            "genie_model",
            "genie_timeout",
            "genie_tool_limit",
            "delivery_fee_paise",
            "travel_kmh",
        }
    )
    assert settings.genie_provider == "ollama", "Use local Ollama for the supplied private sample"
    runs = []
    report = {
        "archive_sha256": SHA256,
        "started": datetime.now(UTC).isoformat(),
        "clock": clock().isoformat(),
        "config": config,
        "cases": runs,
    }
    with target.with_suffix(".json").open("x", encoding="utf8") as out:
        for case in catalog["intents"]:
            result = await capture(case, http, engine)
            runs.append(result)
            print(
                case["id"],
                result.get("error", ""),
                [(t["kind"], t["code"], t["choices"], t["total"]) for t in result["turns"]],
                result["latency_ms"],
                flush=True,
            )
            out.seek(0)
            json.dump(report, out, ensure_ascii=False, indent=2)
            out.truncate()
            out.flush()
    assert len(runs) == 40
    rows = publish(target, report, catalog)
    assert not [r["id"] for r in rows if r["status"] == "fail"], (
        "See the per-case failures in the CSV"
    )
