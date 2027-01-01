# XBPM

Build AI agents from blocks (role, model, skills, tools, knowledge, rules) and arrange them into processes
with humans in the loop.

**English** · [Polski](README.pl.md)

## License

- **Free** for noncommercial use (PolyForm Noncommercial 1.0.0): individuals, schools, universities,
  foundations and public administration.
- **Free** for a freelancer or a one-person company that uses XBPM only for itself.
- **EUR 120 net per year** for commercial use, with no limit on installations or users. A company may evaluate
  XBPM free of charge for 30 days.

Binding terms: [`LICENSE.md`](LICENSE.md) and the [Commercial License](docs/wydanie/LICENCJA-KOMERCYJNA.md)
(in Polish, which is the binding language). Rights owner: Calibrum Sp. z o.o. A portal for commercial licenses
is in preparation. The code is source-available. Third-party libraries: [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

## What it does

- Agents built from blocks: role, model, skills with tools (REST and SOAP services, MCP servers) and knowledge, memory.
- Processes on a canvas: agent tasks, approvals and forms for people, gateways, subprocesses, triggers.
- Custom objects with records, and pages with tables and charts.
- Chat with an agent that can build a solution for you on request.
- AI activity log, users and permissions, user interface in English and Polish.

## Requirements

- Nothing to install up front. If Node.js 20+ or Python 3.12+ is missing, the installer downloads portable
  versions into `runtime/` (no administrator rights, SHA-256 checksums verified). For development: Python 3.12+,
  Node.js 22, npm.
- Updating an installed XBPM downloads a newer portable Node.js into `runtime/` when the new version needs it.
  Node.js installed on the computer is left unchanged.
- [Claude CLI](https://docs.claude.com/en/docs/claude-code) (Claude Code) logged in to your own account
  (`claude auth status`), needed to run agents with the Claude CLI executor. It is not bundled with XBPM.
  Claude Code requires a paid Claude.ai plan, **Pro or higher**. You log in with your own subscription.
- [GitHub Copilot CLI](https://docs.github.com/en/copilot) is an alternative executor: agents can run on GitHub
  Copilot models, logged in with your GitHub account (Copilot subscription). It is not bundled with XBPM either.
  Set its path in Settings. An OpenAI-compatible API is the alternative (see below).

## Installation

**No technical knowledge needed:** download the file for your system from the
[latest release](https://github.com/XCalibrum/abpm/releases/latest) (`xbpm-win32-x64.zip`, `xbpm-linux-x64.zip`
or `xbpm-darwin-arm64.zip`), unzip it and run `install.cmd` (Windows), `install.command` (macOS) or `install.sh` (Linux).

On a server or a Windows, Linux or macOS computer, in the source directory:

| System | Command |
|--------|---------|
| Windows | `install.cmd` (or double-click) |
| Linux | `./install.sh` |
| macOS | `./install.sh` (or double-click `install.command`) |

The script checks for Node.js 20+ and Python 3.12+ (downloading anything missing into `runtime/`) and then opens
a wizard in the browser. "Quick installation" asks only for a password (the login is `admin`): XBPM runs on this computer, picks a free port
and puts a shortcut on the desktop. "Custom settings" is meant for administrators. On a server without a desktop
the wizard runs in the terminal. It sets the address and port, data directory, database (SQLite or PostgreSQL),
administrator password, the trigger bridge and autostart (Windows, systemd, launchd). Running it again updates
the installation and keeps your data.

```bash
XBPM_ADMIN_PASSWORD=... ./install.sh --yes --port 8100   # no questions, all options: --help
node installer/install.mjs --status                      # also --start, --stop, --restart, --uninstall
```

The configuration lives in `xbpm.env` and the log in `xbpm.log`, both in the data directory. After an update
from Settings, `--restart` is enough. Installing over HTTP is meant for an internal network. Outside it, put
a server with a certificate in front of XBPM and enter an `https://` address in the wizard.

OpenHands (the executor for models behind an OpenAI-compatible API, e.g. a local Ollama) is an option in the wizard
(`--openhands` in the terminal). It is downloaded from the internet into a separate environment,
`backend/.venv-openhands`. You can add it later by running the installer again. The offline package includes it
and always installs it.

### Offline servers and updates

Each GitHub release has two packages:

- `xbpm-<system>-<arch>.zip` (a few MB): regular installation, libraries downloaded from the internet, OpenHands
  on request. The download page links to this one.
- `xbpm-offline-<system>-<arch>.zip` (over 100 MB): for a server without internet access, **already includes
  OpenHands** and Python wheels. It needs the same Python version (major.minor) it was built with. Node.js and
  Python must be present on the server.

Both are built by `npm run pack:offline` on a computer with internet access, on the same system as the target
server. The output goes to `dist-offline/` (with and without the version number, SHA-256 checksum alongside).
On the server, unzip the package and run the installer.

```bash
node installer/install.mjs --update --from xbpm-offline-linux-x64.zip   # also an https URL, checksum from the .sha256 file next to it
```

An update stops the application, copies the code, `xbpm.env` and the SQLite database to
`<data directory>/backups/<date>`, replaces the code, installs the new version and runs migrations. If anything
fails, it restores the backup and starts the previous version. PostgreSQL databases must be backed up
separately (`pg_dump`).

## Development (without Docker)

```bash
npm run setup   # backend venv, dependencies, migrations
npm run dev     # API: http://localhost:8100, UI: http://localhost:5180
```

### Models behind an OpenAI-compatible API (Ollama, vLLM, OpenAI) via OpenHands

An agent with the "OpenAI-compatible API" executor runs through the [OpenHands SDK](https://docs.openhands.dev/sdk)
in a separate venv. The model server only provides the API address (Settings), and OpenHands performs the actions
(files, system commands, MCP). `npm run dev` works without this venv, and Settings then shows the install command.

```bash
cd backend
python -m venv .venv-openhands            # Python >= 3.12
.venv-openhands/Scripts/python -m pip install -r openhands_worker/requirements.txt   # Linux: .venv-openhands/bin/python
# worker tests
.venv-openhands/Scripts/python -m pip install -r openhands_worker/requirements-test.txt
.venv-openhands/Scripts/python -m pytest openhands_worker
```

## Docker (PostgreSQL)

```bash
cp .env.example .env    # set POSTGRES_PASSWORD
npm run docker:up       # UI: http://localhost:8180
```

An administrator can move a running installation to another database (SQLite or PostgreSQL) in Settings → System →
Application database. Details (in Polish): [`docs/BAZA-DANYCH.md`](docs/BAZA-DANYCH.md).

## Triggers from the internet

XBPM usually sits on an internal network. When webhooks come from a cloud service, you expose only
[`bridge/`](bridge/README.md) to the outside world: a small API that forwards calls to services marked as
"Available from outside".

## Contributing

```bash
npm test        # pytest + vitest
npm run lint    # ruff, mypy, eslint, tsc, headers and licenses
```

Guidelines: [`CONTRIBUTING.md`](CONTRIBUTING.md). Architecture: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
Report vulnerabilities privately: [`SECURITY.md`](SECURITY.md). Changes: [`CHANGELOG.md`](CHANGELOG.md).
