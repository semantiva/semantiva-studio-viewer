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

from semantiva_studio_viewer.core_migration.runspace_adapter import (
    RunSpaceIndex,
    build_runspace_index,
)
from semantiva_studio_viewer.core_migration.trace_adapter import load_trace_aggregator


PIPELINE_START = {
    "record_type": "pipeline_start",
    "run_id": "run-1",
    "run_space_launch_id": "launch-123",
    "run_space_attempt": 1,
    "run_space_index": 0,
    "run_space_combine_mode": "grid",
    "run_space_max_runs_limit": 10,
}

RUN_SPACE_START = {
    "record_type": "run_space_start",
    "run_space_launch_id": "launch-123",
    "run_space_attempt": 1,
    "run_space_spec_id": "spec-xyz",
    "run_space_inputs_id": "inputs-abc",
    "run_space_planned_run_count": 5,
    "run_space_input_fingerprints": ["fp-1"],
    "summary": {"planner_meta": {"strategy": "demo"}},
}

SER_RECORD = {
    "record_type": "ser",
    "identity": {
        "run_id": "run-1",
        "node_id": "node-A",
        "run_space_launch_id": "launch-123",
        "run_space_attempt": 1,
    },
    "payload": {},
}


def _write_trace(path: Path) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for rec in (PIPELINE_START, RUN_SPACE_START, SER_RECORD):
            fh.write(json.dumps(rec) + "\n")


def test_launch_details_legacy_shape(tmp_path: Path):
    trace_path = tmp_path / "trace.jsonl"
    _write_trace(trace_path)

    agg = load_trace_aggregator(str(trace_path))
    index: RunSpaceIndex = build_runspace_index(str(trace_path), agg)

    details = index.launch_details("launch-123", 1)
    assert details is not None

    assert details["launch_id"] == "launch-123"
    assert int(details["attempt"]) == 1
    assert details["spec_id"] == "spec-xyz"
    assert details["combine_mode"] == "grid"
    assert details["total_runs"] == 1
    assert details["planned_run_count"] == 5
    assert details["max_runs_limit"] == 10
    assert details["inputs_id"] == "inputs-abc"
    assert details["fingerprints"] == ["fp-1"]
    assert details["planner_meta"] == {"strategy": "demo"}
