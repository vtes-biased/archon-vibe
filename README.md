# Archon

[![CI](https://github.com/vtes-biased/archon-vibe/actions/workflows/ci.yml/badge.svg)](https://github.com/vtes-biased/archon-vibe/actions/workflows/ci.yml)
![Rust](https://img.shields.io/badge/Rust-2021-CE412B?logo=rust&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.14+-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Svelte](https://img.shields.io/badge/Svelte-5-FF3E00?logo=svelte&logoColor=white)

Web application for managing the VEKN community and tournaments.

**What's new**: [CHANGELOG.md](CHANGELOG.md)

## About

**VEKN** (Vampire: Elder Kindred Network) is the international players association for **V:TES** (Vampire: The Eternal Struggle), a multiplayer collectible card game set in the World of Darkness. 

Archon provides tournament organization, player management, and community administration tools for the global V:TES community.

**Game Rules**: https://www.vekn.net/rulebook  
**Tournament Rules**: https://www.vekn.net/tournament-rules

## Features

### Member Management
- Unique numeric VEKN ID for each member
- Sponsorship system (new members sponsored by Princes, NCs, or ICs)
- Privacy controls (member names/ratings visible only to VEKN members)
- Personal data management with role-based permissions

### Organizational Hierarchy
- **Inner Circle (IC)**: Permanent administrators with full system access
- **National Coordinators (NC)**: Appointed by ICs, manage country-level operations
- **Princes**: Appointed by ICs or NCs, organize tournaments and leagues
- **Rulemongers**: Rules experts appointed by ICs
- **Judges & Sheriffs**: Synced from the VTES Exams judge directory
- **Playtest Coordinators (PTC)**: Appointed by ICs, manage card playtesting and NDAs
- **Playtesters (PT)**: Designated by PTCs or ICs (requires signed NDA)
- **Ethics Committee**: Handle player conduct issues, appointed by ICs
- **Developers (DEV)**: Appointed by ICs, manage third-party OAuth clients

### Tournament Management
- Tournament creation by Princes, NCs, or ICs
- Collaborative organization with any VEKN member
- Player registration, waitlists, and QR check-in
- Preliminary rounds (tables of 4-5 players) and finals table (top 5 players)
- Player drop/rejoin between rounds, seating overrides, shared round timer, raffles, and promo reporting
- Scoring: Game Wins (GW), Victory Points (VP), Tournament Points (TP), and VEKN ratings
- Leagues, decklist collection & TWDA auto-PR, community directory, and a read-only `/v1` Public API

### Sanctions System

**In-Tournament** (issued by tournament organizers, Ethics Committee, or ICs):
- **Caution**: Informative only, tournament-local
- **Warning**: Visible across tournaments for 18 months
- **Standings Adjustment**: −1 VP penalty, visible across tournaments for 18 months
- **Disqualification**: Excludes from tournament, visible for 18 months

**Out-of-Tournament** (issued by Ethics Committee or ICs):
- **Probation**: Up to 18 months
- **Suspension**: Up to 18 months, or permanent when issued with no end date

## Technical Architecture

### Offline-First PWA
Archon is designed to work seamlessly online or offline, crucial for tournament venues with poor connectivity.

### Stack
- **Frontend**: Svelte + TypeScript + Vite + Tailwind CSS
- **Backend**: Litestar + Python + PostgreSQL
- **Shared Core**: Rust (compiled to WASM for frontend, PyO3 for backend)
- **Offline Storage**: IndexedDB
- **Real-time Sync**: Server-Sent Events (SSE)

### Data Model
- All objects stored as JSONB in PostgreSQL
- UUID v7 identifiers (time-ordered)
- Event-driven architecture with business logic in Rust
- Offline mode with primary device ownership (tournament locked to one device)

See the [docs](docs/index.md) for the full technical and product reference —
[architecture](docs/architecture.md), [sync](docs/sync.md),
[tournaments](docs/tournaments.md), [public API](docs/public-api.md), and the
[VEKN domain](docs/domain/tournament-rules.md) the app implements.

## Development

### Prerequisites

Install [mise](https://mise.jdx.dev) and a container runtime ([Docker Desktop](https://www.docker.com/) or [OrbStack](https://orbstack.dev/)) for the dev database and isolated E2E tests. mise installs every other tool the repo's `mise.toml` names: Rust, Node, uv, wasm-pack and Python.

### Setup

```bash
git clone https://github.com/vtes-biased/archon-vibe.git
cd archon-vibe
mise install

# Install all dependencies and build the engine
mise run update
```

### Running

```bash
# Start everything (database + backend + frontend)
mise run dev

# Stop all services
mise run dev-stop
```

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:8000
- **Database**: Docker on port 5433

### Useful Commands

```bash
mise tasks            # List all commands
mise run test         # Run all checks and tests (engine + lint-check + backend + frontend)
mise run lint         # Lint and auto-fix
mise run dev-api      # Start the read-only Public API on :8001
mise run dev-reset    # Reset dev database
```

### Deployment

In dev, only the **database** runs in Docker (`localhost:5433`); the backend and frontend run natively (`mise run dev`). Real deployment is wheels + systemd: beta and production with pyinfra under `deploy/` — there is no Docker production path. The compose backend image self-builds the engine (`backend/Dockerfile` runs `maturin build --profile release-fast`); the `test` profile services back `mise run test-e2e`.

| Service | Host port | |
|---|---|---|
| backend | 8000 | Litestar (`DATABASE_URL` → `db:5432`) |
| db | 5433 → 5432 | PostgreSQL 17, volume `postgres_data` |

This compose file is **not** production-hardened (default DB password, single-container dev/test setup). If a container port (8000/5433) is already in use, change the mapping in `docker-compose.yml`.

## Configuration

Copy `.env.example` to `.env` and configure as needed. **Local dev works without a `.env` file** — all variables have sensible defaults. Production requires explicit configuration.

### Core

| Variable | Default (dev) | Description |
|----------|---------------|-------------|
| `DATABASE_URL` | `postgresql://archon:archon_dev_password@localhost:5433/archon` | PostgreSQL connection string |
| `JWT_PRIVATE_KEY` | derived dev key | Ed25519 signing seed, the app's alone. **Outside development**, generate with `mise run jwt-keys` |
| `JWT_PUBLIC_KEYS` | derived dev key | Space-separated public keys every verifier holds, the public API included |
| `ENVIRONMENT` | `development` | Set to `production` in prod (enforces JWT validation) |
| `FRONTEND_URL` | `http://localhost:5173` | Public frontend origin. Used for OAuth redirects, calendar links, error pages |
| `API_BASE_URL` | `http://localhost:8000` | Public backend URL. Used when the backend generates client-facing URLs (e.g. calendar feed links). In prod behind nginx, typically same as `FRONTEND_URL` if same domain |
| `VITE_API_URL` | `http://localhost:8000` | Backend URL for frontend API calls (build-time). In prod behind nginx reverse proxy, can be empty string `""` (browser uses current origin) |
| `SNAPSHOT_DIR` | `/tmp/archon_snapshots` | Directory for gzip-compressed sync snapshots. **In production** use a persistent path (e.g. `/var/lib/archon/snapshots`) — `/tmp` is cleared on reboot |

> **Note:** `API_BASE_URL` is the backend's view of its own public address (for generating URLs in responses). `VITE_API_URL` is the frontend's view of where to reach the backend (baked at build time).

### Authentication — WebAuthn (Passkeys)

| Variable | Default | Description |
|----------|---------|-------------|
| `WEBAUTHN_RP_ID` | `localhost` | Your domain (e.g. `archon.example.com`). Must match exactly |
| `WEBAUTHN_RP_NAME` | `Archon` | Display name in passkey prompts |
| `WEBAUTHN_ORIGIN` | `http://localhost:5173` | Origin for passkey validation. Must be exact protocol+domain the browser sees. In practice, same value as `FRONTEND_URL` |

### Authentication — Discord OAuth

| Variable | Default | Description |
|----------|---------|-------------|
| `DISCORD_CLIENTID` | _(empty)_ | From [Discord Developer Portal](https://discord.com/developers/applications) → your app |
| `DISCORD_SECRET` | _(empty)_ | From Discord Developer Portal → your app → OAuth2 |
| `DISCORD_REDIRECT_URI` | `http://localhost:8000/auth/discord/callback` | Callback URL. Must match what's registered in Discord Developer Portal. Pattern: `{your-backend-url}/auth/discord/callback` |
| `DISCORD_BOT_TOKEN` | _(empty)_ | Bot token from the same Discord app, for Linked Roles metadata registration |

Setup: Create an app at [Discord Developer Portal](https://discord.com/developers/applications), add the redirect URI under OAuth2 → Redirects.

### Authentication — GitHub OAuth (Profile Linking)

| Variable | Default | Description |
|----------|---------|-------------|
| `GITHUB_OAUTH_CLIENT_ID` | _(empty)_ | GitHub OAuth App client ID (for linking a GitHub account on member profiles) |
| `GITHUB_OAUTH_SECRET` | _(empty)_ | GitHub OAuth App client secret |
| `GITHUB_OAUTH_REDIRECT_URI` | `http://localhost:8000/auth/github/callback` | Callback URL registered in the GitHub OAuth App |

### Authentication — Email (Magic Links)

| Variable | Default | Description |
|----------|---------|-------------|
| `MAIL_SERVER` | `localhost` | SMTP host |
| `MAIL_PORT` | `587` | SMTP port |
| `MAIL_USERNAME` | _(empty)_ | SMTP auth username |
| `MAIL_PASSWORD` | _(empty)_ | SMTP auth password |
| `MAIL_FROM` | `noreply@archon.local` | Sender address |
| `MAIL_USE_TLS` | `true` | Enable TLS for SMTP |

### External Syncs & Background Jobs

| Variable | Default | Description |
|----------|---------|-------------|
| `JUDGE_SYNC_ENABLED` | `false` | Enable daily VTES Exams judge directory sync |
| `LINK_CHECKS_ENABLED` | `true` | Enable scheduled reachability checks on community links |

### Web Push & In-App Feedback

| Variable | Default | Description |
|----------|---------|-------------|
| `VAPID_PRIVATE_KEY` | _(empty)_ | VAPID private key (generate with `mise run vapid-keys`; leave blank to disable Web Push) |
| `VAPID_PUBLIC_KEY` | _(empty)_ | VAPID public key served at runtime via `/api/push/vapid-key` |
| `VAPID_SUBJECT` | _(empty)_ | Contact `mailto:` URI for Web Push |
| `FEEDBACK_GITHUB_CLIENT_ID` | _(empty)_ | Dedicated GitHub App client ID for in-app feedback issues |
| `FEEDBACK_GITHUB_PRIVATE_KEY` | _(empty)_ | PEM key (file path or inline contents) |
| `FEEDBACK_GITHUB_INSTALLATION_ID` | _(empty)_ | Installation ID on `vtes-biased/archon-vibe` |

### TWDA Auto-PR (Tournament Winning Deck Archive)

When a sanctioned tournament finishes and the winner's decklist is available, Archon can automatically open a Pull Request on the [GiottoVerducci/TWD](https://github.com/GiottoVerducci/TWD) repository.

Official app: [vekn-archon](https://github.com/organizations/vtes-biased/settings/apps/vekn-archon)

GitHub App permissions are repository-wide, so the archive is never asked for write access. One App is installed twice: on a fork you own, which holds the branch and the deck commit, and on the archive, which grants only the right to open the Pull Request.

| Variable | Default | Description |
|----------|---------|-------------|
| `TWDA_GITHUB_CLIENT_ID` | _(empty)_ | GitHub App client ID |
| `TWDA_GITHUB_PRIVATE_KEY` | _(empty)_ | PEM key: file path or inline contents |
| `TWDA_GITHUB_INSTALLATION_ID` | _(empty)_ | Installation ID on the TWD repo |
| `TWDA_GITHUB_FORK_INSTALLATION_ID` | _(empty)_ | Installation ID on your fork of TWD |
| `TWDA_GITHUB_FORK_OWNER` | _(empty)_ | Account owning the fork, e.g. `vtes-biased` |

To set up your own GitHub App for TWDA:

1. **Register a GitHub App** at https://github.com/settings/apps/new
   - **Name**: e.g. "Archon TWDA Bot"
   - **Homepage URL**: your Archon instance URL
   - **Permissions** (Repository): Contents **Read & Write**, Pull requests **Read & Write**. Contents is declared for the fork's sake; the archive's installation need only approve Pull requests, and each token request narrows to the one permission that installation is used for.
   - No webhook needed (uncheck "Active" under Webhook)
   - **Where can this app be installed?**: "Any account", so the archive owner can install it

2. **Generate a private key** on the App settings page. Download the `.pem` file.

3. **Fork** `GiottoVerducci/TWD` under your own account and leave it **public** — the archive's token cannot read a private head. Nothing needs to be pushed to it; the auto-PR creates every branch it uses.

4. **Install the App twice**, noting each **Installation ID** from the URL after installation (`https://github.com/settings/installations/{INSTALLATION_ID}`): on your fork with Contents, and on `GiottoVerducci/TWD` (ask the repo owner) with Pull requests only — the archive never needs to approve write access.

When all five variables are set, Archon will create a branch `archon/{event_code}` on the fork and open a PR with the winner's deck in TWDA format. If the decklist is updated later, the PR is automatically updated. If the variables are not set, this feature is silently skipped.

## License

MIT

## Contributing

This is an Open-Source software, contributions are welcome.

## Contact

For VEKN inquiries, visit [vekn.net](https://www.vekn.net/)

