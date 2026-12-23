# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

`crewai-custom-tools` is a **Universal Monolith** Python package (Python ≥3.12) that centralizes **119 Pydantic-validated tools** for CrewAI multi-agent systems — ported from three source repos (`finwiz`, `osint_tools`, `epic_news`) — into a single, zero-config installable library. Tools cover six domains: Web Search/Scraping, Finance/Markets, OSINT recon, Report/PDF compilation, Enterprise integrations, and Files. Every tool returns a uniform `ToolResult` JSON envelope, and all tools are exposed over MCP via a FastMCP stdio server (full parity, auto-registered).

## Commands

This project uses **`uv`** for dependency management. There is no Makefile or task runner.

```bash
uv pip install --system -e ".[dev]"   # Install package + dev deps (what CI runs)
uv sync                                # Sync from uv.lock into .venv

uv run pytest -q                       # Run the full suite locally
uv run pytest tests/test_osint_tools.py               # Single file
uv run pytest tests/test_osint_tools.py::test_github_search_success   # Single test
# Bare `python` is NOT on PATH locally — use `uv run` (or .venv/bin/python).
# CI can use `python -m pytest -v` because it installs with `uv pip install --system`.

uv run --extra mcp crewai-custom-tools-mcp   # Launch the FastMCP stdio server
mkdocs build --strict                  # Build docs site into site/ (also mkdocs serve)
                                       # CI uses --strict: a file under docs/ that is missing
                                       # from the mkdocs.yml nav fails the build.
python scripts/generate_sbom.py        # Regenerate sbom.json
uv run python scripts/extract_changelog.py vX.Y.Z   # Corps de la release d'un tag (--titre pour le titre)
```

CI (`.github/workflows/ci.yml`) runs `python -m pytest -v` on every push/PR to `main` **and on every `v*` tag push** — the tag trigger exists so a tagged commit is actually verified; `release.yml` publishes in parallel and does not wait for it. The matrix is Python **3.12 and 3.13**, matching `requires-python = ">=3.12"` — 3.11 is **not** supported; adding it to the matrix fails at install with `does not satisfy Python>=3.12`. `fail-fast: false` on the matrix, so one version's failure doesn't cancel the others and mask which one actually broke. Docs deploy to GitHub Pages on push to `main`.

Ruff runs in CI as its own `lint` job (`ruff check src tests scripts`, must be clean) and ships in `[dev]`, so `uv run ruff check src tests scripts` locally uses the same version. Ruff is **configured**, not left on defaults: `select = [E, W, I, UP, B, C4, SIM, RUF]` and `line-length = 120` (measured on `src tests scripts`: p99 = 99 chars, 7 lines over 120, but 1279 over ruff's default 88). `RUF001`/`RUF002`/`RUF003` are disabled — this is a French-language project and the typographic apostrophe is deliberate. `models/__init__.py` and `models/reports/__init__.py` ignore `F403` (pure re-export aggregators); `gramps_generated.py` ignores `E501` (generated file, ADR-0004); `__all__` ignores `RUF022` (grouped by category on purpose). The sibling `genecrew` repo now carries **the same config** (same `select`, same `line-length`, same `RUF001-003` ignores), so a green `ruff check` means the same thing on both sides — that was not true before 2026-07-22, when genecrew ran on ruff's four-rule default.

## Architecture

### Universal Monolith packaging (ADR-0002)
All runtime dependencies live in the single `dependencies` block of `pyproject.toml` — there are **no optional extras** for features. Two extras exist besides `[dev]` (ADR-0006): `[crewai]` and `[mcp]` (MCP server only). Never import `crewai` in a tool: take `BaseTool` from `core/base_tool.py`. Any of the 119 tools must import and run out of the box with zero `ModuleNotFoundError`. When adding a dependency, prefer pure-Python libraries and avoid C-compiled ones (e.g. no `ta-lib`/`quantlib`) so installs work in minimal Docker containers. Implement quantitative calculations with pandas/numpy fallbacks rather than C extensions.

### Tool anatomy (the pattern every tool follows)
Each tool is a `core.base_tool.BaseTool` subclass (CrewAI's class when installed) paired with a Pydantic `BaseModel` input schema:
- Class attrs: `name`, `description`, `args_schema` (points to the input model).
- Logic lives in `_run(self, ...)` and **always returns the `ToolResult` envelope as a JSON string** via `ok(data)` / `err("msg")` from `core/results.py` — shape `{"success", "data", "error"}`. Never raise to the agent; a failure is `err(...)` (or is caught by `@api_tool`). This uniform contract is what lets a caller tell a real failure from an empty-but-successful result. An empty-but-valid result (no news, no matches) is `ok(...)` with empty data, **not** `err`.
- Cross-cutting infrastructure:
  - `core/results.py` — the `ToolResult` envelope + `ok()`/`err()` helpers (import these in every tool).
  - `@api_tool(provider=..., endpoint=..., timeout=...)` (`core/decorators.py`) — wraps `_run` with a `ThreadPoolExecutor` timeout (prevents hung agent loops), one HTTP-429 retry, and converts any exception into an `err(...)` envelope. Tools must still set their own per-request `requests` timeout.
  - `core/cli_runner.py` — hardened no-shell subprocess runner (target validation, PATH check, timeout, output cap) behind the CLI OSINT tools (`SherlockTool`, `MaigretTool`, `TheHarvesterTool`, `NetReconTool`); they return `err("<binary> not installed")` when the binary is absent.
  - `config/cache.py` — SHA-256-keyed memory+disk cache (`@cache_api_call` / `get_cache_manager`), currently used by the Yahoo Finance tools.
- Study `tools/finance/market_data.py` and `tools/web/perplexity.py` as reference implementations before writing a new tool.

### Directory layout (`src/crewai_custom_tools/`)
- `tools/{web,finance,osint}/` — the tool implementations, grouped by domain.
- `tools/genealogy/` — the Gramps/genealogy domain, consumed by the sibling `genecrew` project: `gramps/` (httpx+JWT client, read tools + write tools `GrampsUpdateNameTool`/`GrampsUpdateGenderTool`), `models/` (generated from the Gramps OpenAPI + hand-written `domain.py`, incl. the `Proposition` model and `EventFact`, which carries `place`/`place_name` populated from the Gramps API's `profile` with no extra request), `analysis/` (pure consistency rules R1–R10 + D1–D3, a duplicate finder, and gender inference `gender.py` — no I/O, imported by module path), `standardize/` (name casing), `geo/` (country-routed geocoding resolvers — `france.py`, `france_ex_communes.py`, `suisse.py`, `allemagne.py`, `usa.py`, and the `nominatim.py` worldwide fallback; routed by `registry.py`), `referentiel/` (administrative subdivisions from Wikidata, selected by **ISO 3166-2 code** and never by `P31` class — the `provincia` class misses Naples and Milan, which are *metropolitan cities*; level comes from the `P131` chain, never from the code's shape; ADR 0016 in genecrew), `pistes/` (one pure function per archive source, translating an API result into a `Piste` — **no network I/O**, collection stays in the calling tools: `matchid.py`, `wikidata.py`, `dhs.py` — Wikidata projected via property `P902` — and `gallica.py`, shipped and tested but **deliberately not exported to `genecrew`**: Gallica's SRU API returns collection-level records, not article-level hits with a page number, so a usable `Piste` needs the two-step `services/ContentSearch` API instead — future sub-project). The prénom→sexe reference table (INSEE+OFS, ~85 500 names) ships in `data/prenoms_sexe.csv`, regenerated by `scripts/build_prenoms_sexe.py` (which auto-downloads its sources). Only `BaseTool` subclasses go in `__all__`; the pure functions do not.
- `enterprise/` — Todoist, Airtable, AccuWeather, RAG tools (same BaseTool pattern).
- `reporting/` — Jinja2 HTML renderers + WeasyPrint PDF compiler.
- `models/` — Pydantic input/output schemas, kept separate from tool logic.
- `core/decorators.py`, `config/cache.py` — the resiliency + caching infrastructure.
- `core/results.py`, `core/decorators.py`, `core/cli_runner.py`, `config/cache.py` — the envelope + resiliency + subprocess + caching infrastructure.
- `mcp_server.py` — FastMCP wrapper that **auto-registers every exported tool** from `__all__`, deriving each MCP tool's params from the tool's `args_schema`.

### Gramps data notes (for genealogy tools)
- Fetch people efficiently: `GET /api/people/?profile=all&extend=event_ref_list` returns human strings + citation counts (`profile`) AND raw dates (`extended.events`) in one call per page.
- Dates: compare via the integer `sortval` (Julian day; `0` = unknown/unsortable). Undated events come back as `dateval=[0,0,0,False]`, `year=0`, `sortval=0` (not empty). Text-only dates have `modifier==6`; `quality` valid 0–2, `modifier` valid 0–6. Gender int: `0=F, 1=M, 2=U`.
- Write policy: casing = *form* → direct write OK, guarded by a case-only invariant (`is_case_only_change`, which refuses any non-casing change incl. whitespace). A *fact* needs a source → proposal — **except gender**, written at high confidence by `GrampsUpdateGenderTool` (ADR 0009, in the genecrew repo). Writes are gated by the per-call `dry_run` param OR the global `GENECREW_DRY_RUN` env switch (the env can only *force* simulation).

### Two-surface exposure
Every tool is reachable two ways:
1. **Library**: export it from `src/crewai_custom_tools/__init__.py` (`__all__`) so users do `from crewai_custom_tools import XyzTool`. **This is the only registration step.**
2. **MCP**: `mcp_server.py` auto-registers everything in `__all__`, so a new library export appears in MCP automatically (no per-tool wrapper). The `[project.scripts]` entrypoint `crewai-custom-tools-mcp = "crewai_custom_tools.mcp_server:run"` launches it.

Forgetting the export is silent: the tool is absent from *both* surfaces, and nothing fails — 15 tools drifted this way between 0.13.0 and 0.17.0, because `genecrew` imports genealogy tools by full module path and never noticed. `tests/test_export_surface.py` now enforces it: every defined `BaseTool` subclass must be in `__all__`, and `register_all()` must skip nothing.

### Hybrid authentication (ADR-0005)
OSINT/scraper tools default to **keyless/free fallbacks** and auto-upgrade to the official paid API when the relevant env var is set (e.g. `EpieosEmailLookupTool`, `OpenCorporatesSearchTool`, `UnifiedScraperTool` escalating BeautifulSoup → ScrapeNinja → Firecrawl). Tools must degrade gracefully when a key is absent — return a keyless result or a structured error, never crash. See the API key table in `README.md` for which keys are STRICTLY REQUIRED vs OPTIONAL (fallback).

### Report templates
HTML templates live **inside the package** at `reporting/templates/` and are resolved via `Path(__file__).parent / "templates"` (`default_template_dir()` in `html_generator.py`), so they ship in the wheel and work on a plain `pip install`. Reporting tools share `build_environment()`; untrusted section content is escaped (`_sections_to_html`) — do not reintroduce `| safe` on agent-supplied content.

## Testing conventions
- **789 tests, 100% offline/mocked** — the whole suite runs in seconds with no network. Use `pytest-mock`'s `mocker`: `mocker.patch("requests.get", ...)` for HTTP and `mocker.patch.dict(os.environ, {...})` for keys. Assert on the envelope (`json.loads(result)["success"]`), not on prose strings.
- New tools require a mocked success-path test and an error/no-key-path test (asserting `success is False`), plus the export in `__all__`.
- There is no `conftest.py` — fixtures come from `pytest-mock`. Test files live under `tests/` per domain (e.g. `test_finance_tools.py`, `test_search_providers.py`).

## Documentation & decisions
- Architectural decisions are recorded as ADRs in `docs/adr/` — read the relevant ADR before changing packaging, MCP, auth, or deployment behavior, and add a new ADR for significant decisions.
- Design specs and plans live under `docs/superpowers/`; the SDD progress ledger is in `.superpowers/sdd/`.
- Bump `__version__` in `src/crewai_custom_tools/__init__.py` **and** `version` in `pyproject.toml` together — `tests/test_scaffold.py` compares the two sources, so they cannot drift silently (they did, 0.12.0→0.16.0, when the test still asserted a hardcoded literal).
- Releasing: bump both versions → CHANGELOG entry, **with a descriptor in the heading** (`## [0.28.0] - 2026-07-22 — Fusion des lieux`) → `git tag -a vX.Y.Z` → `git push origin main --follow-tags`. `--follow-tags` pushes the branch **and** the annotated tags it reaches; a bare `git push --tags` pushes the tag alone, and the workflow would then publish a release for a commit that sits on no branch. `.github/workflows/release.yml` publishes the GitHub Release on tag push, title and body extracted from that CHANGELOG section by `scripts/extract_changelog.py`. On the nominal path, don't run `gh release create` by hand — it collides with the workflow. Thirteen tags never got a release while this step was manual, which is why `v0.24.0` sat as "Latest" while the code said 0.27.0.
- When a release run fails — missing or empty CHANGELOG section, tag/version mismatch, release already exists — fix `CHANGELOG.md` on `main`, then re-trigger with `git tag -f -a vX.Y.Z -m "vX.Y.Z" <commit> && git push --force origin vX.Y.Z` (`-m` matters: `git tag -a -f` without it opens an editor, which stalls a copy-pasted recovery). If the tag is already right and only the publication failed, `gh release create` by hand **is** the correct recovery; the prohibition above covers the nominal path only.
