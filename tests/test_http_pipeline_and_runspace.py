# Copyright 2025 Semantiva authors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json
from pathlib import Path
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient
import yaml

from semantiva import load_pipeline_from_yaml
from semantiva_studio_viewer.pipeline import app
from semantiva_studio_viewer.core_trace_index import MultiTraceIndex
from semantiva_studio_viewer.core_migration.trace_adapter import (
    build_run_index,
    load_trace_aggregator,
)
from semantiva_studio_viewer.trace_index_with_runspace import TraceIndexWithRunSpace


@pytest.fixture(autouse=True)
def reset_app_state():
    # Ensure global FastAPI app state is clean between tests
    for attr in [
        "config",
        "config_filename",
        "raw_yaml",
        "trace_jsonl",
        "trace_index",
        "runspace_index",
        "trace_loaded",
    ]:
        if hasattr(app.state, attr):
            delattr(app.state, attr)
    yield
    for attr in [
        "config",
        "config_filename",
        "raw_yaml",
        "trace_jsonl",
        "trace_index",
        "runspace_index",
        "trace_loaded",
    ]:
        if hasattr(app.state, attr):
            delattr(app.state, attr)


def _write_simple_trace(path: Path) -> None:
    records: list[Dict[str, Any]] = [
        {
            "record_type": "pipeline_start",
            "run_id": "run-1",
            "run_space_launch_id": "launch-abc",
            "run_space_attempt": 1,
            "run_space_index": 0,
            "run_space_combine_mode": "grid",
            "run_space_max_runs_limit": 8,
        },
        {
            "record_type": "run_space_start",
            "run_space_launch_id": "launch-abc",
            "run_space_attempt": 1,
            "run_space_spec_id": "spec-1",
            "run_space_inputs_id": "inputs-1",
            "run_space_planned_run_count": 2,
            "run_space_input_fingerprints": ["fp-a"],
            "summary": {"planner_meta": {"planner": "demo"}},
        },
        {
            "record_type": "ser",
            "identity": {
                "run_id": "run-1",
                "node_id": "node-A",
                "run_space_launch_id": "launch-abc",
                "run_space_attempt": 1,
            },
            "payload": {"status": "ok"},
        },
    ]
    with open(path, "w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")


def test_api_pipeline_shape(tmp_path: Path):
    yaml_path = tmp_path / "pipeline.yaml"
    yaml_path.write_text(
        """
pipeline:
  nodes:
    - processor: semantiva.examples.Dummy
""",
        encoding="utf-8",
    )
    raw_yaml = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    config = load_pipeline_from_yaml(str(yaml_path))

    app.state.config = config
    app.state.config_filename = str(yaml_path)
    app.state.raw_yaml = raw_yaml

    client = TestClient(app)
    response = client.get("/api/pipeline")
    assert response.status_code == 200
    payload = response.json()

    serialized = json.dumps(payload)
    assert "run_id" not in serialized
    assert "pipeline_id" not in serialized
    assert "identity" in payload
    assert "pipeline_spec_canonical" in payload


def test_runspace_launch_details_http(tmp_path: Path):
    trace_path = tmp_path / "trace.jsonl"
    _write_simple_trace(trace_path)

    agg = load_trace_aggregator(str(trace_path))
    run_index = build_run_index(agg)
    trace_index = MultiTraceIndex(run_index)
    runspace_index = TraceIndexWithRunSpace(trace_index, str(trace_path))

    app.state.trace_index = trace_index
    app.state.runspace_index = runspace_index

    client = TestClient(app)

    launches, has_orphans = runspace_index.get_runspace_launches()
    assert not has_orphans
    assert launches
    launch_id, attempt, _, _ = launches[0]

    resp = client.get(
        "/api/runspace/launch_details",
        params={"launch_id": launch_id, "attempt": attempt},
    )
    assert resp.status_code == 200
    data = resp.json()

    for key in [
        "launch_id",
        "attempt",
        "spec_id",
        "combine_mode",
        "total_runs",
        "planned_run_count",
        "max_runs_limit",
        "inputs_id",
        "fingerprints",
        "planner_meta",
    ]:
        assert key in data

    assert data["launch_id"] == launch_id
    assert int(data["attempt"]) == attempt
    assert data["spec_id"] == "spec-1"
    assert data["combine_mode"] == "grid"
    assert data["total_runs"] == 1
    assert data["planned_run_count"] == 2
    assert data["max_runs_limit"] == 8
    assert data["inputs_id"] == "inputs-1"
    assert data["fingerprints"] == ["fp-a"]
    assert data["planner_meta"] == {"planner": "demo"}
