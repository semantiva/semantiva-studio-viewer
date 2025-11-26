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

import semantiva.inspection as inspection_module
from semantiva import load_pipeline_from_yaml
from semantiva.inspection import build_pipeline_inspection, json_report
from semantiva.registry import RegistryProfile, apply_profile

from semantiva_studio_viewer.core_migration.inspection_adapter import (
    build_pipeline_view,
)


def test_build_pipeline_view_preserves_inspection_payload(tmp_path: Path):
    apply_profile(RegistryProfile())
    config_path = Path(__file__).parent.parent / "pipeline_float_valid.yaml"
    config = load_pipeline_from_yaml(str(config_path))

    inspection = build_pipeline_inspection(config)
    build_payload = getattr(
        inspection_module, "build_inspection_payload", inspection_module.build
    )

    payload = build_payload(config, inspection=inspection)
    view = build_pipeline_view(config)

    assert view["identity"] == payload["identity"]
    assert view["pipeline_spec_canonical"] == payload["pipeline_spec_canonical"]
    assert view["required_context_keys"] == payload["required_context_keys"]
    assert view["json_report"] == json_report(inspection)

    serialized = json.dumps(view)
    assert "run_id" not in serialized
    assert "pipeline_id" not in serialized
