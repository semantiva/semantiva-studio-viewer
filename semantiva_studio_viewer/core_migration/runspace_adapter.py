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

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, cast

from semantiva.trace.aggregation import LaunchAggregate, TraceAggregator


@dataclass
class RunRecord:
    run_id: str
    run_space_launch_id: Optional[str]
    run_space_attempt: Optional[int]
    run_space_index: Optional[int]
    position: int
    started_at: Optional[str]
    finished_at: Optional[str]
    status: str


@dataclass
class RunSpaceIndex:
    agg: TraceAggregator
    trace_path: Optional[str] = None
    launches: Dict[Tuple[str, int], Dict[str, Any]] = field(default_factory=dict)
    runs_by_launch: Dict[Tuple[str, int], List[RunRecord]] = field(
        default_factory=lambda: defaultdict(list)
    )
    runs_none: List[RunRecord] = field(default_factory=list)
    run_space_metadata: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    pipeline_start_by_run: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    run_space_start_by_launch: Dict[Tuple[str, int], Dict[str, Any]] = field(
        default_factory=dict
    )
    launch_aggregates: Dict[Tuple[str, int], LaunchAggregate] = field(
        default_factory=dict
    )

    def _load_run_space_metadata(self) -> None:
        # Prefer pipeline_start metadata captured during ingestion (set by trace_adapter)
        self.pipeline_start_by_run = (
            getattr(self.agg, "_pipeline_start_by_run", {}) or {}
        )
        for run_id, rec in self.pipeline_start_by_run.items():
            if not isinstance(rec, dict):
                continue
            if "run_space_index" in rec:
                self.run_space_metadata[run_id] = {
                    "run_space_index": rec.get("run_space_index"),
                    "run_space_combine_mode": rec.get("run_space_combine_mode"),
                    "planner_meta": rec.get("planner_meta"),
                    "run_space_max_runs_limit": rec.get("run_space_max_runs_limit"),
                }

        if not self.trace_path:
            return

        try:
            records: List[Dict[str, Any]] = []
            if self.trace_path.endswith(".jsonl"):
                with open(self.trace_path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(rec, dict):
                            records.append(rec)
            else:
                with open(self.trace_path, "r", encoding="utf-8") as fh:
                    try:
                        maybe_list = json.load(fh)
                    except Exception:
                        maybe_list = []
                if isinstance(maybe_list, list):
                    for rec in maybe_list:
                        if isinstance(rec, dict):
                            records.append(rec)

            for rec in records:
                if rec.get("record_type") == "pipeline_start":
                    run_id = rec.get("run_id")
                    if not run_id:
                        continue
                    self.pipeline_start_by_run.setdefault(run_id, rec)
                    if "run_space_index" in rec:
                        self.run_space_metadata[run_id] = {
                            "run_space_index": rec.get("run_space_index"),
                            "run_space_combine_mode": rec.get("run_space_combine_mode"),
                            "planner_meta": rec.get("planner_meta"),
                            "run_space_max_runs_limit": rec.get(
                                "run_space_max_runs_limit"
                            ),
                        }
                if (
                    rec.get("record_type") == "run_space_start"
                    and rec.get("run_space_launch_id") is not None
                    and rec.get("run_space_attempt") is not None
                ):
                    launch_id = cast(str, rec.get("run_space_launch_id"))
                    attempt = cast(int, rec.get("run_space_attempt"))
                    key: Tuple[str, int] = (launch_id, attempt)
                    self.run_space_start_by_launch[key] = rec
        except Exception as e:
            print(f"Warning: Failed to load run-space metadata: {e}")

    def hydrate(self) -> None:
        self._load_run_space_metadata()
        for launch_agg in self.agg.iter_launches():
            key = (launch_agg.run_space_launch_id, launch_agg.run_space_attempt)
            self.launch_aggregates[key] = launch_agg
        position = 0
        for run_agg in self.agg.iter_runs():
            position += 1
            launch_id = getattr(run_agg, "run_space_launch_id", None)
            attempt = getattr(run_agg, "run_space_attempt", None)
            run_metadata = self.run_space_metadata.get(run_agg.run_id, {})
            index = run_metadata.get("run_space_index")
            combine_mode = run_metadata.get("run_space_combine_mode") or "?"
            status = "unknown"
            if run_agg.saw_end:
                status = "finished"
            elif run_agg.saw_start:
                status = "running"
            rr = RunRecord(
                run_id=run_agg.run_id,
                run_space_launch_id=launch_id,
                run_space_attempt=attempt,
                run_space_index=index,
                position=position,
                started_at=run_agg.start_timestamp,
                finished_at=run_agg.end_timestamp,
                status=status,
            )
            if rr.run_space_launch_id and rr.run_space_attempt is not None:
                key = (rr.run_space_launch_id, rr.run_space_attempt)
                self.runs_by_launch[key].append(rr)
                if key not in self.launches:
                    self.launches[key] = {"mode": combine_mode, "total": 0}
            else:
                self.runs_none.append(rr)
        for key in self.runs_by_launch:
            self.launches[key]["total"] = len(self.runs_by_launch[key])

    def list_launches(self) -> List[Dict[str, Any]]:
        result = []
        for (launch_id, attempt), info in self.launches.items():
            result.append(
                {
                    "launch_id": launch_id,
                    "attempt": attempt,
                    "mode": info.get("mode"),
                    "total": info.get("total", 0),
                }
            )
        return sorted(result, key=lambda r: (r["launch_id"], r["attempt"]))

    def runs_for_launch(self, launch_id: str, attempt: int) -> List[RunRecord]:
        key = (launch_id, attempt)
        runs = self.runs_by_launch.get(key, [])
        return sorted(runs, key=lambda r: r.position)

    def runs_without_launch(self) -> List[RunRecord]:
        return sorted(self.runs_none, key=lambda r: r.position)

    def launch_details(self, launch_id: str, attempt: int) -> Optional[Dict[str, Any]]:
        key = (launch_id, attempt)
        launch_agg = self.launch_aggregates.get(key) or self.agg.get_launch(
            launch_id, attempt
        )
        if not launch_agg:
            return None

        runs = self.runs_for_launch(launch_id, attempt)
        total_runs = len(runs)

        run_space_start = self.run_space_start_by_launch.get(key)
        combine_mode = None
        max_runs_limit = None
        planner_meta = None

        if run_space_start:
            combine_mode = run_space_start.get("run_space_combine_mode")
            max_runs_limit = run_space_start.get("run_space_max_runs_limit")
            summary = run_space_start.get("summary")
            if isinstance(summary, dict):
                planner_meta = summary.get("planner_meta")

        if combine_mode is None or max_runs_limit is None or planner_meta is None:
            for run in runs:
                run_meta = self.run_space_metadata.get(run.run_id, {})
                if combine_mode is None:
                    combine_mode = run_meta.get("run_space_combine_mode")
                if max_runs_limit is None:
                    max_runs_limit = run_meta.get("run_space_max_runs_limit")
                if planner_meta is None:
                    planner_meta = run_meta.get("planner_meta")
                if (
                    combine_mode is not None
                    and max_runs_limit is not None
                    and planner_meta is not None
                ):
                    break

        return {
            "launch_id": launch_id,
            "attempt": attempt,
            "spec_id": launch_agg.run_space_spec_id,
            "combine_mode": combine_mode,
            "total_runs": int(total_runs),
            "planned_run_count": launch_agg.planned_run_count,
            "max_runs_limit": max_runs_limit,
            "inputs_id": launch_agg.run_space_inputs_id,
            "fingerprints": launch_agg.input_fingerprints or [],
            "planner_meta": planner_meta,
        }

    def _get_launch_metadata_from_trace(
        self, launch_id: str, attempt: int
    ) -> Optional[Dict[str, Any]]:
        if not self.trace_path:
            return None
        try:
            if self.trace_path.endswith(".jsonl"):
                with open(self.trace_path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if (
                            rec.get("record_type") == "run_space_start"
                            and rec.get("run_space_launch_id") == launch_id
                            and rec.get("run_space_attempt") == attempt
                        ):
                            return rec
            else:
                with open(self.trace_path, "r", encoding="utf-8") as fh:
                    try:
                        arr = json.load(fh)
                    except Exception:
                        return None
                if isinstance(arr, list):
                    for rec in arr:
                        if not isinstance(rec, dict):
                            continue
                        if (
                            rec.get("record_type") == "run_space_start"
                            and rec.get("run_space_launch_id") == launch_id
                            and rec.get("run_space_attempt") == attempt
                        ):
                            return rec
        except Exception as e:
            print(f"Warning: Failed to load run-space start record: {e}")
        return None


def build_runspace_index(trace_path: str | None, agg: TraceAggregator) -> RunSpaceIndex:
    index = RunSpaceIndex(agg=agg, trace_path=trace_path)
    index.hydrate()
    return index
