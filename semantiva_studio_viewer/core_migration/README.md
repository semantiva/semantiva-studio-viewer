# semantiva_studio_viewer.core_migration

This package is a **staging area for logic that is intended to be migrated into
Semantiva Core** in a future release.

The goals of this package are:

1. **Isolate core-worthy functionality** from the rest of `semantiva-studio-viewer` so
   that it does not depend on viewer-specific concerns (FastAPI, HTML templates,
   CLI argument parsing, etc.).
2. **Provide a clean migration path** into the main `semantiva` repository by keeping
   public APIs small, well-documented, and tested.
3. **Make responsibilities obvious**: anything that lives in this package should be a
   good candidate to move into `semantiva` itself without pulling in viewer-only
   dependencies.

> **Important:** This package is not a public API for end users. It is an internal
> refactoring tool. Breaking changes are allowed while we iterate.

## Design principles

- **No web or CLI dependencies**
  - Modules under `core_migration` must not import `fastapi`, `uvicorn`, or the
    viewer's CLI (`semantiva_studio_viewer.cli`).
  - They should only depend on:
    - Semantiva Core libraries (`semantiva.inspection`, `semantiva.trace.*`, etc.),
    - The Python standard library,
    - Lightweight typing / dataclass utilities.

- **Pure data/logic, no HTML/JS/CSS**
  - This package should not know anything about HTML templates, React components,
    or static assets. It should return JSON-serializable Python objects that
    describe pipeline inspection, trace summaries, and run-space metadata.

- **Explicit, documented contracts**
  - Each function or class should have a docstring that explains:
    - Inputs (types and expected invariants),
    - Outputs (shape of returned data),
    - Error handling strategy.
  - These contracts are what we will eventually lift into Semantiva Core.

- **Minimal surface area**
  - Prefer a few well-designed entrypoints over many ad-hoc helpers.
  - Avoid leaking implementation details of the viewer or of Semantiva's
    internal types.

## Planned module layout

The initial target layout (subject to iteration) is:

- `core_migration/inspection_adapter.py`
  - Functions to build inspection and identity payloads in a core-friendly way:
    - `build_pipeline_view(config: list[dict]) -> dict`
      - **Composition only** over Semantiva's official inspection contracts:
        `build_pipeline_inspection`, `validate_pipeline`, `json_report`, and
        `build_inspection_payload`.
      - Returns a single JSON-serializable structure that contains:
        - the **inspection payload** from `build_inspection_payload` (identity,
          canonical spec, required context keys) **unchanged**, and
        - an additional key (e.g. `"json_report"`) that contains the
          `json_report(inspection)` output as-is.
      - Must not rename, flatten, or otherwise redefine the structure of
        `identity` or `pipeline_spec_canonical`; those are owned by Semantiva
        Core.
    - Optional helpers for parameter provenance / context contracts if they
      provide reusable value beyond the viewer.

- `core_migration/trace_adapter.py`
  - Functions to load and query trace data based on `TraceAggregator`:
    - `load_trace_aggregator(path: str) -> TraceAggregator`
      - Ownership of IO and JSON/JSONL parsing lives here (until the logic is
        migrated into Semantiva Core).
      - Acts as the **canonical SER/Trace Stream loader for
        semantiva-studio-viewer**; behavior should be minimal, explicit, and
        suitable for copy/paste into Semantiva Core later.
      - Supported formats are:
        - line-delimited JSONL records, and
        - a JSON array of records (primarily for tests / legacy exports).
        Additional heuristics (e.g. nested `{"records": [...]}`) should not be
        added here unless they are also expected in core.
    - `build_run_index(agg: TraceAggregator) -> RunIndex`
      - Lightweight data structure exposing `list_runs()`, `get_run_meta()`,
        `get_run_summary()`, and per-node event iteration.
    - All node/run metadata should be provided as JSON-serializable dicts
      without any viewer-specific decisions (no HTML, no formatting strings).

- `core_migration/runspace_adapter.py`
  - Functions that expose run-space launches and attempts on top of
    `TraceAggregator` + raw SER records (if needed):
    - `discover_runspace_launches(trace_path: str, agg: TraceAggregator) -> RunSpaceIndex`
      - Encapsulates the logic that currently lives in
        `trace_index_with_runspace.TraceIndexWithRunSpace`.
    - Provides pure-Python structures describing launches, attempts,
      run indices, and planner metadata.
  - Clearly separates **aggregator-derived fields** (e.g. `spec_id`,
    identities, completeness) from **SER-derived decorations** (e.g.
    `run_space_index`, `combine_mode`, planner metadata) so semantics are
    not duplicated outside `TraceAggregator`.

## Current adapters

These adapters are now available and designed to migrate into Semantiva Core
with minimal changes:

- `build_pipeline_view(config)` – composition over Semantiva's inspection APIs
  (`build_pipeline_inspection`, `validate_pipeline`, `json_report`, and
  `build_inspection_payload`). Identity and `pipeline_spec_canonical` are passed
  through unchanged.
- `load_trace_aggregator(path)` – canonical SER loader for JSONL and JSON array
  traces; stores lightweight event buffers alongside the returned
  `TraceAggregator`.
- `build_run_index(agg)` – wraps `TraceAggregator` with JSON-serializable
  metadata helpers for runs, summaries, and node events.
- `build_runspace_index(trace_path, agg)` – centralizes run-space launch
  discovery and metadata extraction, keeping aggregator-derived fields separate
  from SER-derived decorations.
  - `RunSpaceIndex.launch_details(launch_id, attempt)` returns the legacy
    launch-detail payload used by the viewer's HTTP API, including
    `spec_id`, `combine_mode`, `planned_run_count`, `max_runs_limit`,
    `inputs_id`, `fingerprints`, and `planner_meta`.

Over time, we will:

1. **Move logic from `pipeline.py`, `core_trace_index.py`, and
   `trace_index_with_runspace.py` into these modules**, keeping FastAPI and CLI
   wrappers in their existing files.
2. **Stabilize the adapter APIs** (e.g., `build_pipeline_view`, `RunIndex`,
   `RunSpaceIndex`) and then migrate them into the `semantiva` repository.
3. Replace imports in the viewer so that it uses these adapters exclusively,
   making the eventual migration a matter of copying the package and
   updating import paths.

## Migration checklist

When moving code into or out of this package, check the following:

- [ ] No imports from `fastapi`, `uvicorn`, or `semantiva_studio_viewer.web_gui`.
- [ ] No direct dependency on the CLI module (`semantiva_studio_viewer.cli`).
- [ ] Public functions have clear docstrings and type hints.
- [ ] Return values are JSON-serializable (or easily encodable by
      `fastapi.encoders.jsonable_encoder`).
- [ ] New functionality has at least minimal tests under `tests/` that depend
      on these adapters rather than on HTTP endpoints.

Once a module in `core_migration` has matured and is used from multiple places,
we can propose moving it into Semantiva Core with minimal changes.