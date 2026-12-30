# devport

One stable port per dev server — for you and your AI coding agents.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
![Platforms](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

```console
$ devport run shop/web -- pnpm dev
devport: reserved 'shop/web' -> 4200
devport: shop/web -> http://localhost:4200 (PORT=4200)
  VITE v6.0.0  ready in 412 ms
  ➜  Local:   http://localhost:4200/

$ devport run shop/api -- pnpm dev
devport: reserved 'shop/api' -> 8200
devport: shop/api -> http://localhost:8200 (PORT=8200)
INFO:     Uvicorn running on http://127.0.0.1:8200
```

## Why

Dev servers pick "whatever port is free right now". When two projects collide, the framework quietly moves to the next port (`5173` → `5174` → `5175`), the URL changes, and nobody remembers which port belongs to which app. Worse, when an AI agent is the one starting servers, it often "fixes" the mismatch by editing config, CORS lists and docs — so the wrong port gets committed and pushed.

`devport` removes the decision. A server is identified by a **name**, not a number. The name is assigned a port **once** and keeps it across restarts. `devport run` exports that port and refuses to start if something else is on it, so a conflict is a clear error instead of a silent drift.

## Features

- **Stable name → port binding**, persisted in a single SQLite file (`~/.devport/registry.db`)
- **`devport run <name> -- <command>`** picks the port once, exports `PORT`, `DEVPORT_NAME` and `DEVPORT_URL`, then `exec`s your command
- **Never silently reallocates**: if the port is already running (same server) or taken by another process, the command fails with the owner's PID and directory
- **Live status, not stale PIDs**: `devport list` asks `lsof` what is actually listening — `LIVE`, `DEAD` or `CONFLICT` — and shows stray listeners inside the port pools
- **Concurrency-safe**: allocation happens in a SQLite transaction, so parallel agents or terminals can't be handed the same port
- **Worktree-friendly**: use `web/feature-123` as the name to run a branch next to its checkout
- **Adopt existing servers** that were started before `devport` existed
- **Zero dependencies**: one Python file using only the standard library, no daemon, no proxy, no config

## Install

Requires **Python 3.9+** and **`lsof`** (preinstalled on macOS; `apt install lsof` / `dnf install lsof` on Linux). Supported on macOS and Linux.

```bash
git clone https://github.com/UitsHabib/devport.git
cd devport
./install.sh
```

Or without cloning:

```bash
curl -fsSL https://raw.githubusercontent.com/UitsHabib/devport/main/install.sh | bash
```

Both install `devport` into `~/.local/bin` (override with `INSTALL_DIR=/some/path`). Make sure that directory is on your `PATH`.

## Quick start

Start each dev server through `devport`:

```bash
cd ~/code/shop/web
devport run shop/web -- pnpm dev          # first run reserves 4200, every later run reuses it

cd ~/code/shop/api
devport run shop/api -- pnpm dev          # "dev" script reads $PORT (see snippet below)
```

No `dev` script? Wrap the command in a shell so `$PORT` expands after devport sets it:

```bash
devport run shop/api -- sh -c 'exec uvicorn app.main:app --reload --port "$PORT"'
```

Check what is running and open it:

```console
$ devport list
NAME      PORT  STATUS    DETAIL               DIR
shop/web  4200  LIVE      node pid 18240       ~/code/shop/web
shop/api  8200  DEAD                           ~/code/shop/api
docs      4201  CONFLICT  node pid 9182 in ~/code/other  ~/code/docs

$ devport open shop/web
http://localhost:4200
```

Already have servers running? Register them once:

```bash
devport adopt legacy-api 8001
```

## Commands

| Command | What it does |
| --- | --- |
| `devport run <name> [--pool web\|api] -- <command...>` | Reserve the name's port if new, export `PORT`/`DEVPORT_NAME`/`DEVPORT_URL`, then `exec` the command. Fails if the port is running or taken. |
| `devport reserve <name> [--pool web\|api] [--cwd DIR]` | Reserve a port without running anything. Prints the port. Idempotent. |
| `devport get <name> [--url]` | Print the name's port, or `http://localhost:<port>`. |
| `devport list [--json]` | Table of all registered names with live/dead/conflict status, plus unregistered listeners inside the pools. `--json` for scripts. |
| `devport open <name>` | Open `http://localhost:<port>` in the browser (warns if the server is not running). |
| `devport adopt <name> <port> [--cwd DIR] [--force]` | Register a server that is already listening. With `--force`, register an offline port too. |
| `devport release <name> [--force]` | Free a name so its port can be reused. Refuses while the server is running unless `--force`. |
| `devport --version`, `devport --help` | Version and usage. |

### `run` details

- Everything after `--` is the command; devport does not shell-interpret it. A single quoted string (`-- "pnpm dev"`) is split with shell rules.
- The command is started with `exec`, so it keeps the same PID: `Ctrl-C`, signals and the exit code go straight to your server.
- The command runs with the current directory as its working directory; `list` uses that directory plus the process PID to tell "this is my server" from "someone else took my port".
- New names get a pool from the command: Python/uvicorn/gunicorn/Flask/Django/etc. → `api`, everything else → `web`. Existing names always keep their pool. Override with `--pool`.

### `list` details

- `LIVE` — a listening process matches the registered PID or working directory.
- `DEAD` — nothing is listening on the port.
- `CONFLICT` — the port is listening, but by a process that is neither the recorded PID nor in the registered directory. `run` will refuse to start until that is resolved.
- **Unmanaged listeners** are listening ports inside the pools (`4200–4999`, `8200–8999`) that are not registered — for example a tool that picks its own ports. Allocation skips every live port, so they are never handed out.

## Make your app listen on `$PORT`

`devport run` only provides the `PORT`. Configure your framework to read it and to fail loudly when it is busy instead of shifting ports.

**Vite** (`vite.config.ts`):

```ts
import { defineConfig } from "vite";

export default defineConfig({
  server: {
    port: Number(process.env.PORT ?? 4200),
    strictPort: true,
  },
});
```

**Next.js** (`package.json`):

```json
{
  "scripts": {
    "dev": "next dev -p ${PORT:-4200}"
  }
}
```

**FastAPI / uvicorn** (`package.json`, or any script run by a shell):

```json
{
  "scripts": {
    "dev": "uvicorn app.main:app --reload --port ${PORT:-8200}"
  }
}
```

If one dev server calls another (API base URL, CORS origins), derive it from `PORT`/`DEVPORT_URL` rather than hardcoding a number. `strictPort: true` (Vite) is the safety net: an unexpected collision becomes an error instead of a silent move to `5174`.

## Pairing with AI coding agents

A tool only helps if the agent knows to use it. Add this to the `AGENTS.md` (or `CLAUDE.md`) at the root of your workspace:

```md
## Dev servers & ports (devport)

- Never pick, guess, increment or hardcode a port. Never edit code/config/env to work around a
  "port in use" error.
- Start a dev server with: `devport run <name> -- <command>` (e.g. `devport run shop/web -- pnpm dev`).
  It exports `PORT`, `DEVPORT_NAME` and `DEVPORT_URL`, and refuses to start on a busy port.
- Reuse the name already registered for a project (`devport list`). For a worktree or branch use
  `<repo>/<worktree>` as the name.
- Need the port before starting (flags, API base URLs): `devport reserve <name>`, then `devport get <name>`.
- If `devport run` says the port is already running or is in use by another process: STOP and report
  what it printed. Do not `release`, `adopt`, edit code, or pick a different port — ask the user.
- Do not run `devport release` on a name you did not reserve or own.
```

If your agent reads `CLAUDE.md`, a single line is enough:

```md
@AGENTS.md
```

The agent can now discover existing ports with `devport list`, get a deterministic answer with `devport get <name>`, and start servers without ever choosing a number itself. When a conflict does happen, the error already names the PID and directory holding the port, so the agent can report it instead of "fixing" it in code.

## Worktrees and monorepos

Use one name per runnable app:

```bash
devport run shop/web -- pnpm dev              # main checkout
devport run shop/web-fix-nav -- pnpm dev      # worktree for the fix-nav branch
```

Names are free-form strings (slashes, dashes and dots are fine). Treat the name as permanent: renaming is `devport release old` followed by `devport run new -- ...`.

## How it works

- **Registry** — `~/.devport/registry.db` (override with `DEVPORT_DB`). One table: `name` (primary key), `port` (unique), `pool`, `cwd`, `command`, `pid`, timestamps. Inspect it with `sqlite3 ~/.devport/registry.db 'select name, port from ports'` or delete it to start over.
- **Allocation** — inside `BEGIN IMMEDIATE`, devport collects every registered port plus every port `lsof` reports as listening, then takes the lowest free port in the pool. The transaction and unique constraints make concurrent allocations safe.
- **Stability** — ports are never freed automatically. Restarting a server, rebooting, or deleting the process does not change its port. Only `devport release` frees one.
- **Ownership** — a listener counts as the registered server when its PID matches the last `devport run` PID or its working directory matches the registered directory. Anything else on that port is a `CONFLICT`.
- **Pools** — `web`: 4200–4999, `api`: 8200–8999. They sit away from framework defaults (`3000`, `5173`, `8000`), so unmanaged servers rarely land inside them. Edit `POOLS` at the top of `devport` if you want different ranges.

## Design notes

- **Why not a notes file?** It goes stale silently, nothing checks that the port is real or still on it, and agents don't reliably read or update it.
- **Why not a deterministic port derived from the project name (hash)?** No hash avoids collisions in a fixed range, and two checkouts of the same repo (worktrees, branches) would land on the same port. A registry gives exact answers and makes conflicts impossible to allocate by construction.
- **Why not a local reverse proxy with `.localhost` names (like Portless)?** Named URLs are great for the browser, but the app still listens on a port, and the proxy adds certificates and another moving part. devport is zero infrastructure and fixes the part that actually breaks agent workflows: deciding and enforcing the port. The two can be combined.
- **Why SQLite?** It gives atomic, cross-process allocation with no server, in one inspectable file.

## Limitations

- macOS and Linux only; Windows is not supported.
- Requires `lsof` for live status.
- Your app must read `PORT` (see snippets above) for the number to take effect.
- Not a process manager: it starts commands in the foreground and does not supervise, restart or daemonize them. Use your shell, `tmux`, or a process manager for that.

## Development

The whole tool is the executable `devport` script. Tests are end-to-end and use a temporary registry, so they never touch your real one:

```bash
python3 -m unittest discover -s tests -v
```

```
devport             # the CLI (single file, standard library only)
install.sh          # installs to ~/.local/bin
tests/              # end-to-end CLI tests
LICENSE             # MIT
```

Pull requests and issues are welcome. Please keep the zero-dependency, single-file design.

## License

[MIT](LICENSE) © UitsHabib
