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

"""Run-space aware trace index adapter for viewer."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .core_migration.runspace_adapter import RunRecord, build_runspace_index
from .core_trace_index import MultiTraceIndex


class TraceIndexWithRunSpace:
    """Thin wrapper that delegates run-space discovery to core_migration adapter."""

    def __init__(
        self, base_index: MultiTraceIndex, trace_path: Optional[str] = None
    ) -> None:
        self._base = base_index
        agg = getattr(base_index, "_run_index", None)
        agg = agg.agg if agg else getattr(base_index, "_agg", None)
        if agg is None:
            raise ValueError("Unable to extract TraceAggregator from base_index")
        self._runspace_index = build_runspace_index(trace_path, agg)

    # ---- API consumed by runspace_api.py ----
    def get_runspace_launches(
        self,
    ) -> Tuple[List[Tuple[str, int, str, int]], bool]:
        launches = [
            (
                launch["launch_id"],
                int(launch["attempt"]),
                str(launch.get("mode")),
                int(launch.get("total", 0)),
            )
            for launch in self._runspace_index.list_launches()
        ]
        return launches, bool(self._runspace_index.runs_none)

    def get_runs_for_runspace(self, launch_id: str, attempt: int) -> List[RunRecord]:
        return self._runspace_index.runs_for_launch(launch_id, attempt)

    def get_runs_without_runspace(self) -> List[RunRecord]:
        return self._runspace_index.runs_without_launch()

    def get_all_runs(self) -> List[RunRecord]:
        runs: List[RunRecord] = []
        runs.extend(self.get_runs_without_runspace())
        for launch in self._runspace_index.list_launches():
            runs.extend(
                self.get_runs_for_runspace(launch["launch_id"], int(launch["attempt"]))
            )
        return sorted(runs, key=lambda r: r.position)

    def get_launch_details(
        self, launch_id: str, attempt: int
    ) -> Optional[Dict[str, Any]]:
        details = self._runspace_index.launch_details(launch_id, attempt)
        return details
