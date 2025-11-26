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
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from semantiva.trace.aggregation import RunAggregate, TraceAggregator

_MAX_EVENTS_PER_NODE = 500


def _expected_positional_maps(
    spec: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, str], Dict[str, Dict[str, int]], Dict[str, Dict[str, Any]]]:
    idx_to_uuid: Dict[str, str] = {}
    uuid_to_idx: Dict[str, Dict[str, int]] = {}
    canonical_nodes: Dict[str, Dict[str, Any]] = {}
    if not spec:
        return idx_to_uuid, uuid_to_idx, canonical_nodes
    nodes = spec.get("nodes") or []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        uuid = n.get("node_uuid")
        di = n.get("declaration_index")
        dsub = n.get("declaration_subindex", 0)
        if uuid is None or di is None:
            continue
        key = f"{int(di)}:{int(dsub)}"
        idx_to_uuid[key] = uuid
        uuid_to_idx[uuid] = {
            "declaration_index": int(di),
            "declaration_subindex": int(dsub),
        }
        canonical_nodes[key] = {
            "node_uuid": uuid,
            "declaration_index": int(di),
            "declaration_subindex": int(dsub),
        }
    return idx_to_uuid, uuid_to_idx, canonical_nodes


def _ingest_and_buffer(
    agg: TraceAggregator,
    rec: Dict[str, Any],
    *,
    events_by_run: Dict[str, Dict[str, List[Dict[str, Any]]]],
    pipeline_start_by_run: Dict[str, Dict[str, Any]],
) -> None:
    if rec.get("record_type") == "ser":
        ident = rec.get("identity") or {}
        rid = ident.get("run_id") or "unknown"
        nid = ident.get("node_id")
        if not nid:
            return
        if "run_id" not in ident:
            ident["run_id"] = rid
            rec["identity"] = ident
        agg.ingest(rec)
        buf = events_by_run.setdefault(rid, {}).setdefault(nid, [])
        buf.append(rec)
        if len(buf) > _MAX_EVENTS_PER_NODE:
            del buf[0 : len(buf) - _MAX_EVENTS_PER_NODE]
    else:
        agg.ingest(rec)
        if rec.get("record_type") == "pipeline_start":
            rid = rec.get("run_id")
            if rid:
                pipeline_start_by_run[rid] = rec


def load_trace_aggregator(path: str) -> TraceAggregator:
    """Load a SER trace file into a TraceAggregator (JSONL or JSON array).

    This function is the canonical SER loader for semantiva-studio-viewer.
    """
    agg = TraceAggregator()
    events_by_run: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    pipeline_start_by_run: Dict[str, Dict[str, Any]] = {}

    with open(path, "r", encoding="utf-8") as fh:
        first_chunk = fh.read(1)
        fh.seek(0)
        if first_chunk == "[":
            try:
                data = json.load(fh)
            except Exception:
                data = []
            if isinstance(data, list):
                for rec in data:
                    if isinstance(rec, dict):
                        _ingest_and_buffer(
                            agg,
                            rec,
                            events_by_run=events_by_run,
                            pipeline_start_by_run=pipeline_start_by_run,
                        )
        else:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(rec, dict):
                    _ingest_and_buffer(
                        agg,
                        rec,
                        events_by_run=events_by_run,
                        pipeline_start_by_run=pipeline_start_by_run,
                    )

    setattr(agg, "_ser_events_by_run", events_by_run)
    setattr(agg, "_pipeline_start_by_run", pipeline_start_by_run)
    return agg


@dataclass
class RunIndex:
    """Lightweight index over runs and node events backed by TraceAggregator."""

    agg: TraceAggregator
    events_by_run: Dict[str, Dict[str, List[Dict[str, Any]]]] = field(
        default_factory=dict
    )
    pipeline_start_by_run: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def _get_run_id(self, run_id: Optional[str]) -> str:
        if not any(True for _ in self.agg.iter_runs()):
            raise KeyError("No runs available")
        if run_id is None:
            runs = self.list_runs()
            return runs[0]["run_id"] if runs else next(iter(self.events_by_run))
        return run_id

    def _get_run(self, run_id: Optional[str]) -> RunAggregate:
        rid = self._get_run_id(run_id)
        run = self.agg.get_run(rid)
        if not run:
            raise KeyError(f"Run not found: {rid}")
        return run

    def list_runs(self) -> List[Dict[str, Any]]:
        out = []
        for run in self.agg.iter_runs():
            out.append(
                {
                    "run_id": run.run_id,
                    "pipeline_id": run.pipeline_id,
                    "started_at": run.start_timestamp,
                    "ended_at": run.end_timestamp,
                    "total_events": sum(
                        (na.counts or {}).get("total_records", 0)
                        for na in run.nodes.values()
                    ),
                }
            )
        out.sort(key=lambda r: ((r["started_at"] or ""), r["run_id"]))
        return out

    def get_meta(self, run_id: Optional[str]) -> Dict[str, Any]:
        run = self._get_run(run_id)
        idx_to_uuid, uuid_to_idx, canonical_nodes = _expected_positional_maps(
            run.pipeline_spec_canonical
        )
        meta = run.meta or {}
        semantic_id = meta.get("semantic_id")
        config_id = meta.get("config_id") or meta.get("pipeline_config_id")
        node_semantic_ids = meta.get("node_semantic_ids", {})
        pipeline_start = self.pipeline_start_by_run.get(run.run_id, {})
        run_space_context = pipeline_start.get("run_space_context", {})
        return {
            "run_id": run.run_id,
            "pipeline_id": run.pipeline_id,
            "semantic_id": semantic_id,
            "config_id": config_id,
            "node_semantic_ids": node_semantic_ids,
            "started_at": run.start_timestamp,
            "ended_at": run.end_timestamp,
            "run_space_context": run_space_context,
            "node_mappings": {
                "index_to_uuid": idx_to_uuid,
                "uuid_to_index": uuid_to_idx,
            },
            "canonical_nodes": list(canonical_nodes.values()),
        }

    def summary(self, run_id: Optional[str]) -> Dict[str, Any]:
        run = self._get_run(run_id)
        per_node = {}
        for nid, na in run.nodes.items():
            timing = na.timing or {}
            wall_ms = timing.get("wall_ms")
            if wall_ms is None:
                wall_ms = timing.get("duration_ms")
                if wall_ms is None and "duration" in timing:
                    try:
                        wall_ms = round(float(timing.get("duration", 0.0)) * 1000)
                    except Exception:
                        wall_ms = None
                if wall_ms is not None:
                    timing["wall_ms"] = wall_ms
            per_node[nid] = {
                "status": na.last_status or "unknown",
                "timing": timing,
                "error": na.last_error,
                "counts": na.counts,
            }
        return {"nodes": per_node}

    def node_events(
        self, run_id: Optional[str], node_uuid: str, offset: int = 0, limit: int = 100
    ) -> Dict[str, Any]:
        rid = self._get_run_id(run_id)
        events = self.events_by_run.get(rid, {}).get(node_uuid, [])
        total = len(events)
        start = min(max(offset, 0), total)
        end = min(start + max(min(limit, 1000), 1), total)
        return {
            "events": events[start:end],
            "total": total,
            "offset": start,
            "limit": end - start,
        }

    def fqn_to_node_uuid(self, run_id: Optional[str]) -> Dict[str, str]:
        run = self._get_run(run_id)
        if not run or not run.pipeline_spec_canonical:
            return {}
        nodes = run.pipeline_spec_canonical.get("nodes", [])
        mapping = {}
        for n in nodes:
            if not isinstance(n, dict):
                continue
            uuid = n.get("node_uuid")
            fqn = n.get("processor_ref")
            if uuid and fqn:
                mapping[fqn] = uuid
        return mapping

    def find_node_uuid_by_label(
        self, run_id: Optional[str], label: str
    ) -> Optional[str]:
        fqn_to_uuid = self.fqn_to_node_uuid(run_id)
        if label in fqn_to_uuid:
            return fqn_to_uuid[label]
        for fqn, uuid in fqn_to_uuid.items():
            parts = fqn.split(":")
            if len(parts) >= 2:
                component_name = parts[1]
                if component_name in label:
                    return uuid
            elif len(parts) == 1 and fqn in label:
                return uuid
        for fqn, uuid in fqn_to_uuid.items():
            if label in fqn:
                return uuid
        return None


def build_run_index(agg: TraceAggregator) -> RunIndex:
    events_by_run = getattr(agg, "_ser_events_by_run", {}) or {}
    pipeline_start_by_run = getattr(agg, "_pipeline_start_by_run", {}) or {}
    return RunIndex(
        agg=agg,
        events_by_run=events_by_run,
        pipeline_start_by_run=pipeline_start_by_run,
    )
