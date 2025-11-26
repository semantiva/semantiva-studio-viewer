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

from typing import Any, Dict, List

import semantiva.inspection as inspection_module
from semantiva.inspection import (
    build_pipeline_inspection,
    json_report,
    validate_pipeline,
)

build_inspection_payload = getattr(
    inspection_module, "build_inspection_payload", inspection_module.build
)


def build_pipeline_view(config: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build the viewer's pipeline view as a thin wrapper over Semantiva inspection APIs.

    This function must not rename or restructure ``identity`` or
    ``pipeline_spec_canonical``; those are owned by Semantiva Core.
    """
    inspection = build_pipeline_inspection(config)
    try:
        validate_pipeline(inspection)
    except Exception:
        # Validation errors are recorded in the inspection payload; surface them without
        # failing the adapter so the viewer can render diagnostics.
        pass
    payload = build_inspection_payload(config, inspection=inspection)
    jr = json_report(inspection)
    return {
        **payload,
        "json_report": jr,
    }
