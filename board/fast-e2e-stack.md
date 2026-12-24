# Fast isolated E2E stack

Doc-impact: `docs/testing.md`

## Measured baseline (CI release run 49751340319 + local `playwright-report/`)

- CI `Playwright E2E (isolated stack)` (`release.yml`): **4m05s** (`08:15:06 -> 08:19:11`).
- Playwright execution itself (26 tests across 4 workers): **~12–15s** wall time (`tournament.spec.ts` 7.5s, `leagues.spec.ts` 1.5s, `users.spec.ts` 24 tests at 0.85–2.3s each).
- Over 90% of E2E wall time is Docker build and boot overhead:
  - `backend/Dockerfile` compiles the Rust PyO3 extension with `[profile.release]` (`opt-level = "z"`, `lto = true`, `codegen-units = 1`) and installs rustup + maturin cold in CI.
  - `frontend/Dockerfile.test` compiles Rust WASM with `[profile.release]` full LTO (`wasm-pack build --no-opt --target web --release --features wasm`), installs `wasm-pack`, `apt-get` deps, `npm ci`, and Playwright Chromium, then runs `sleep 5` + cold Vite warm-up over 6 routes.
  - `.github/workflows/release.yml` runs `docker compose ... up --build` with no BuildKit/GHA layer cache.
  - `frontend/tests/e2e/users.spec.ts` calls `page.goto('/login')` → `loginAsOrganizer(page)` (waits for public sync, writes tokens, clears IndexedDB cursor) → `page.goto('/users')` → `waitForUsers(page)` in ~15 tests, paying two navigations and two full syncs per test.

## Plan

1. **Fast non-LTO Cargo profile for test Docker images (`engine/Cargo.toml`, `backend/Dockerfile`, `frontend/Dockerfile.test`)**:
   - Define a dedicated Cargo profile (e.g., `[profile.release-fast]` inheriting `release` with `lto = false`, `codegen-units = 16`, `opt-level = 1` or `2`) and use it for the test Docker builds (`maturin build --profile ...` / `wasm-pack build --profile ...`), while keeping `[profile.release]` untouched for `release-artifacts.yml` production wheels and PWA builds. Note `backend/Dockerfile` is dev/test-only (`docs/dev.md` — production ships wheels + systemd).
2. **Docker BuildKit + GHA layer caching (`backend/Dockerfile`, `frontend/Dockerfile.test`, `docker-compose.yml`, `.github/workflows/release.yml`)**:
   - Add BuildKit cache mounts (`--mount=type=cache`) for Cargo registry/target, `uv`, `npm`, and Playwright caches, and wire `docker/setup-buildx-action` + `type=gha` caching (or `docker compose build` with GHA cache) in `release.yml`.
   - Replace the blind `sleep 5` in `frontend/Dockerfile.test` with an active readiness wait on Vite.
3. **Single-navigation auth in `frontend/tests/e2e/users.spec.ts`**:
   - Switch repetitive authenticated user/community/sanction tests from `loginAsOrganizer` (two navigations + cursor clear) to `setupAuthBeforeNavigation`, and replace fixed `waitForTimeout(200/300)` calls where condition-based `expect(...)` waits apply.
   - **Coverage constraint**: keep at least one E2E test explicitly exercising the post-navigation `loginAsOrganizer` path (clearing `last_sync_timestamp` and forcing a full-level resync after public sync), as documented in `docs/testing.md`.

## Constraints

- Keep E2E 100% isolated (`archon-vibe-e2e` compose project, tmpfs `db-test`, never touching dev `postgres_data`).
- Everything in Playwright continues going through the real UI (no direct API shortcuts).
- Do not change production release artifact optimization (`release-artifacts.yml` keeps `[profile.release]` with LTO).
- Update `docs/testing.md` to match any changes to test build profiles or E2E auth-helper usage.
