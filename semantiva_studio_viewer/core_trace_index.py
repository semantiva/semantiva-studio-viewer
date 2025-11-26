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

"""Core-backed trace index adapter for per-run visualization (no run-space)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, cast

from semantiva.trace.aggregation import TraceAggregator

from .core_migration.trace_adapter import (
    RunIndex,
    build_run_index,
    load_trace_aggregator,
)


@dataclass
class CoreTraceIndex:
    """Per-run viewer adapter backed by Semantiva Core TraceAggregator (no run-space)."""

    run_id: str
    _run_index: RunIndex
    canonical_nodes: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Backward compatibility: accept a TraceAggregator directly
        if isinstance(self._run_index, TraceAggregator):
            self._run_index = build_run_index(self._run_index)

    def get_meta(self) -> Dict[str, Any]:
        meta = self._run_index.get_meta(self.run_id)
        canonical_nodes_list = meta.pop("canonical_nodes", [])
        self.canonical_nodes = {}
        for n in canonical_nodes_list:
            if (
                isinstance(n, dict)
                and n.get("declaration_index") is not None
                and n.get("node_uuid") is not None
            ):
                decl_idx = cast(Any, n.get("declaration_index"))
                decl_subidx = cast(Any, n.get("declaration_subindex", 0))
                key = f"{int(decl_idx)}:{int(decl_subidx)}"
                self.canonical_nodes[key] = n
        return meta

    def summary(self) -> Dict[str, Any]:
        return self._run_index.summary(self.run_id)

    def node_events(
        self, node_uuid: str, offset: int = 0, limit: int = 100
    ) -> Dict[str, Any]:
        return self._run_index.node_events(self.run_id, node_uuid, offset, limit)

    @property
    def total_events(self) -> int:
        events = self._run_index.events_by_run.get(self.run_id, {})
        return sum(len(evts) for evts in events.values())

    @property
    def pipeline_id(self) -> Optional[str]:
        run = self._run_index.agg.get_run(self.run_id)
        return run.pipeline_id if run else None

    @property
    def fqn_to_node_uuid(self) -> Dict[str, str]:
        return self._run_index.fqn_to_node_uuid(self.run_id)

    def find_node_uuid_by_label(self, label: str) -> Optional[str]:
        return self._run_index.find_node_uuid_by_label(self.run_id, label)


class MultiTraceIndex:
    """Multi-run viewer facade; holds a single TraceAggregator and per-run adapters."""

    def __init__(self, run_index: RunIndex | TraceAggregator):
        if isinstance(run_index, TraceAggregator):
            run_index = build_run_index(run_index)
        self._run_index = run_index
        self.by_run: Dict[str, CoreTraceIndex] = {}
        self._hydrate_from_run_index()

    def _hydrate_from_run_index(self) -> None:
        for run_info in self._run_index.list_runs():
            run_id = run_info["run_id"]
            if run_id not in self.by_run:
                self.by_run[run_id] = CoreTraceIndex(run_id, self._run_index)
        # include any runs that only exist in buffered events
        for run_id in self._run_index.events_by_run.keys():
            if run_id not in self.by_run:
                self.by_run[run_id] = CoreTraceIndex(run_id, self._run_index)

    @classmethod
    def from_json_or_jsonl(cls, path: str) -> "MultiTraceIndex":
        agg = load_trace_aggregator(path)
        run_index = build_run_index(agg)
        return cls(run_index)

    def get(self, run_id: Optional[str]) -> CoreTraceIndex:
        if not self.by_run:
            raise KeyError("No runs available")
        if run_id is None:
            run_id = self.default_run_id()
        if run_id not in self.by_run:
            raise KeyError(f"Run not found: {run_id}")
        return self.by_run[run_id]

    def list_runs(self) -> List[Dict[str, Any]]:
        return self._run_index.list_runs()

    def default_run_id(self) -> Optional[str]:
        runs = self.list_runs()
        if runs:
            return runs[0]["run_id"]
        if self._run_index.events_by_run:
            return sorted(self._run_index.events_by_run.keys())[0]
        return None

    # --- Legacy API surface for compatibility with old tests ---
    def get_meta(self, run_id: Optional[str]) -> Dict[str, Any]:
        return self.get(run_id).get_meta()

    def summary(self, run_id: Optional[str]) -> Dict[str, Any]:
        return self.get(run_id).summary()

    def node_events(
        self, run_id: Optional[str], node_uuid: str, offset: int, limit: int
    ) -> Dict[str, Any]:
        return self.get(run_id).node_events(node_uuid, offset, limit)
