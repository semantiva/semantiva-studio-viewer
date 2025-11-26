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

from pathlib import Path

from semantiva_studio_viewer.pipeline import export_pipeline


SAMPLE_PIPELINE = Path(__file__).with_name("pipeline_export_real.yaml")


def test_export_pipeline_smoke(tmp_path: Path):
    assert SAMPLE_PIPELINE.exists()
    output_path = tmp_path / "exported_pipeline.html"

    export_pipeline(str(SAMPLE_PIPELINE), str(output_path), trace_jsonl=None)

    assert output_path.exists()
    content = output_path.read_text(encoding="utf-8")
    assert "<html" in content.lower()
    # Ensure pipeline data with real component names is embedded
    assert "FloatValueDataSource" in content
    assert "FloatTxtFileSaver" in content
