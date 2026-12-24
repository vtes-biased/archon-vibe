# Fast local and CI test loop

Doc-impact: `docs/testing.md`, `docs/dev.md`

## Measured baseline (warm local macOS + CI run 49751317457)

- `mise run test` (serial): **~135s**
  - `cd engine && cargo test`: **20.3s** local (36s CI)
    - 235 non-seating tests: **3.8s**
    - 11 seating SA tests (`seating::tests` + `test_start_round_computed_seating_is_deterministic`): **20.2s wall / 74.7s CPU** running 80k×5 = 400k annealing iterations in debug mode (`opt-level = 0`)
  - `lint-check`: **~10–12s** (`ruff` 0.06s; `cargo fmt` + `cargo clippy` 5.3s; 11 gates 2.8s raw Python + ~2–3s of 11 separate `uv run` spawns; slowest gates are `check_event_run_coverage.py` 1.26s and `check_model_drift.py` 1.06s)
  - `test-backend`: **~88–95s** (CI pytest step 44s)
    - `pytest backend/tests/` (374 tests): **74.8s** at 25% CPU
      - **35.6s** across 9 `populated_db` setups (400 sequential autocommit `save_user` inserts = 400 WAL fsyncs per test; 5 tests in `test_users.py` only need 0–2 users, including two 401 auth-required tests spending 5.21s and 4.36s!)
      - **~25–30s** across ~177 DB tests running `test_db`: every test creates a fresh `AsyncConnectionPool(min_size=2)`, applies all 413 lines of `backend/src/schema.sql`, runs 3 `DELETE`s before + 3 after, and closes the pool
      - Remaining ~10s: `test_twda_submit.py` (17 tests × 12 individual `save_user` calls), `test_archon_import.py::test_override_sheet_imports_table_as_judge_overridden` (3.11s openpyxl on `thearchon1.5l.xlsx`), `test_stream_cursorless.py` (1.04s), `test_announcements.py` (0.62s)
    - `scripts/check_index_drift.py`: **6.7s** (2× `CREATE DATABASE` + 3× `schema.sql` with `synchronous_commit=on`)
    - Unconditional `uv run maturin develop` + `docker compose up/stop db`: ~5–9s
  - `frontend npm run check`: **~15–18s** (`tsc` + `svelte-check` = **13s**, plus unconditional `paraglide-js compile` rewriting 4,013 files)

## Plan

1. **Backend Postgres harness (`backend/tests/conftest.py`, `backend/tests/test_users.py`, `scripts/check_index_drift.py`, `pyproject.toml`)**:
   - Session-scoped asyncio event loop (`asyncio_default_fixture_loop_scope = "session"` in `pyproject.toml`, also clearing the `pytest-asyncio` deprecation warning).
   - Session-scoped DB pool + one-time `schema.sql` init per session (init once, close at session end).
   - Between tests: fast single-statement wipe across all test tables (improves isolation over the current `type = 'user'`-only wipe; audit tests that expect pre-existing rows or test-specific cleanup).
   - `ALTER DATABASE <test_db> SET synchronous_commit = off` on the test DB only (never touching the dev `archon` DB), and `SET synchronous_commit = off` on the two ephemeral databases in `scripts/check_index_drift.py`.
   - Batch-insert `populated_db` inside a single transaction (or bulk insert), and replace `populated_db` with explicit minimal users in the 5 `test_users.py` tests that do not need 400 users (`test_create_user`, `test_update_user`, `test_role_change_resyncs_only_for_access_roles`, `test_create_user_requires_auth`, `test_update_user_requires_auth`).
   - If still above the ≤25s target, add `pytest-xdist` (`-n auto`) with per-worker databases (`archon_test_gw0..N`) cleaned up or reused cleanly.
2. **Rust test profile (`engine/Cargo.toml`)**:
   - Set `[profile.test] opt-level = 2` (retains `debug-assertions = true`, `overflow-checks = true`, and debuginfo; cuts `cargo test` from 20.3s → ~1–1.5s locally and 36s → ~2s in CI).
3. **Orchestration and wrappers (`mise.toml`, `mise-tasks/test-backend`, `frontend/package.json`)**:
   - Parallelize independent legs of `mise run test` (overlap `frontend check` with `engine + lint + backend`; keep `cargo`/`maturin` serialized on `engine/target`, and ensure `model-drift` runs after the PyO3 module is fresh).
   - Run the 11 lint gates in parallel or via one Python driver instead of 11 sequential `uv run` spawns (drops `gates` from ~5s → ~1.3s).
   - Skip `maturin develop` in `mise-tasks/test-backend` when `engine/src`, `engine/Cargo.toml`, and `engine/Cargo.lock` are older than the installed extension in `.venv`.
   - Skip `paraglide-js compile` in `frontend/package.json` `codegen` when `messages/*.json` and `project.inlang/` are older than `src/lib/paraglide/runtime.js`.

## Constraints

- Zero mocks added — keep real Postgres, real Rust engine, real routes.
- Never disable `synchronous_commit` on the dev `archon` DB.
- Keep `mise run test-backend -k <filter>` argument forwarding and fresh-worktree instructions working.
- Update `docs/testing.md` (fixture lifecycle, cleanup guarantees, `synchronous_commit=off`, `xdist` if used) and `docs/dev.md` (`mise run test` parallelism and fresh-skip behavior).
