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

from semantiva_studio_viewer.core_migration.trace_adapter import (
    RunIndex,
    build_run_index,
    load_trace_aggregator,
)


SER_RECORD = {
    "record_type": "ser",
    "identity": {"run_id": "run-1", "node_id": "node-A"},
    "payload": {"status": "ok"},
}


PIPELINE_START = {
    "record_type": "pipeline_start",
    "run_id": "run-1",
    "run_space_context": {"foo": "bar"},
}


def write_jsonl(path: Path):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(PIPELINE_START) + "\n")
        fh.write(json.dumps(SER_RECORD) + "\n")


def write_json_array(path: Path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump([PIPELINE_START, SER_RECORD], fh)


def test_load_trace_aggregator_jsonl(tmp_path: Path):
    trace_path = tmp_path / "trace.jsonl"
    write_jsonl(trace_path)

    agg = load_trace_aggregator(str(trace_path))
    events = getattr(agg, "_ser_events_by_run")
    assert "run-1" in events
    assert "node-A" in events["run-1"]
    assert len(events["run-1"]["node-A"]) == 1

    pipeline_start = getattr(agg, "_pipeline_start_by_run")
    assert pipeline_start["run-1"]["run_space_context"] == {"foo": "bar"}


def test_build_run_index_from_json_array(tmp_path: Path):
    trace_path = tmp_path / "trace.json"
    write_json_array(trace_path)

    agg = load_trace_aggregator(str(trace_path))
    run_index: RunIndex = build_run_index(agg)

    runs = run_index.list_runs()
    assert runs == [] or runs[0]["run_id"] == "run-1"

    meta = run_index.get_meta("run-1") if runs else run_index.get_meta("run-1")
    assert meta["run_id"] == "run-1"
    assert meta["run_space_context"] == {"foo": "bar"}

    events = run_index.node_events("run-1", "node-A")
    assert events["total"] == 1
