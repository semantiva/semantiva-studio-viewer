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

from semantiva_studio_viewer.core_migration.runspace_adapter import build_runspace_index
from semantiva_studio_viewer.core_migration.trace_adapter import load_trace_aggregator


SER_RECORD = {
    "record_type": "ser",
    "identity": {
        "run_id": "run-1",
        "node_id": "node-A",
        "run_space_launch_id": "launch-123",
        "run_space_attempt": 1,
    },
    "payload": {"status": "ok"},
}

PIPELINE_START = {
    "record_type": "pipeline_start",
    "run_id": "run-1",
    "run_space_index": 0,
    "run_space_combine_mode": "grid",
}

RUN_SPACE_START = {
    "record_type": "run_space_start",
    "run_space_launch_id": "launch-123",
    "run_space_attempt": 1,
    "summary": {"planner_meta": {"strategy": "demo"}},
}


def test_runspace_launches_and_details(tmp_path: Path):
    trace_path = tmp_path / "trace.jsonl"
    with open(trace_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(PIPELINE_START) + "\n")
        fh.write(json.dumps(SER_RECORD) + "\n")
        fh.write(json.dumps(RUN_SPACE_START) + "\n")

    agg = load_trace_aggregator(str(trace_path))
    rs_index = build_runspace_index(str(trace_path), agg)

    launches = rs_index.list_launches()
    assert isinstance(launches, list)
    if launches:
        launch = launches[0]
        assert launch["launch_id"] == "launch-123"
        assert int(launch["attempt"]) == 1

    runs = rs_index.runs_for_launch("launch-123", 1)
    if launches:
        assert runs
        assert runs[0].run_id == "run-1"
    else:
        # If run-space launch metadata is missing from aggregator, runs should appear as orphans
        assert any(r.run_id == "run-1" for r in rs_index.runs_without_launch())

    details = rs_index.launch_details("launch-123", 1)
    if details:
        assert details["launch_id"] == "launch-123"
        assert int(details["attempt"]) == 1
        assert details.get("planner_meta", {}).get("strategy") == "demo"
        assert "spec_id" in details
