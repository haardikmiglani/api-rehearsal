# API Rehearsal

An API can break and still answer 200 OK. API Rehearsal turns your API docs into tests that notice.

Give your AI assistant an OpenAPI spec, a cURL example or an API guide. It writes a test plan for you to approve, then packs it into a small Python kit that you run yourself. The kit needs no packages, and it can check the values and types in a reply as well as the status code.

[![CI](https://github.com/haardikmiglani/api-rehearsal/actions/workflows/check.yml/badge.svg)](https://github.com/haardikmiglani/api-rehearsal/actions/workflows/check.yml) [![Release](https://img.shields.io/github/v/release/haardikmiglani/api-rehearsal?color=315e9c)](https://github.com/haardikmiglani/api-rehearsal/releases) [![MIT license](https://img.shields.io/badge/license-MIT-35705f)](LICENSE)

![The local inspector shows each request beside its response](docs/inspector.png)

## See it catch a bug

You need Python 3.9 or newer. This demo talks only to a small API on your own computer, so there is no account or API key.

```sh
git clone --depth 1 https://github.com/haardikmiglani/api-rehearsal.git
cd api-rehearsal
python3 -m zipfile -e downloads/inventory-demo.zip happy
python3 happy/run.py --check
```

All three checks pass. Now run a [plan](examples/regression.json) that expects the wrong stock value:

```sh
python3 scripts/build.py examples/regression.json drift.zip
python3 -m zipfile -e drift.zip drift
python3 drift/run.py --check
```

Every reply is still 200 OK, but the kit reports the wrong type and the wrong value, and exits with 1.

![The demo passes, then the second plan reports a type mismatch and a stock value mismatch](docs/regression.svg)

To click through the requests as in the first picture, run `python3 happy/run.py` and select **Run flow**. Press Ctrl+C to stop.

## Test your own API

[Connect your assistant](#connect-your-assistant), attach an example with the secrets removed, and send this:

> Use API Rehearsal to plan a successful lookup and a missing-record test. Show the requests and expected responses. Wait for my approval before building the kit.

1. **Review the plan.** Check the address and anything that creates, changes or deletes data.
2. **Extract the kit.** Read `scenarios.txt` and add sandbox credentials to `.env`.
3. **Run it.** Use `python3 run.py` for the browser view, or `python3 run.py --check` in a terminal or CI.

> [!WARNING]
> Building a kit sends nothing. Running one sends every request in the plan, including writes, and does not undo them. Use a sandbox, and never commit a filled-in `.env`.

## Connect your assistant

<details>
<summary><strong>Claude Code</strong> · Connect over MCP or install the local plugin</summary>

For hosted plan validation and kit generation, run these commands in your project terminal.

```sh
claude mcp add --transport http api-rehearsal https://mcp.haardik.in/api-reheasal
claude mcp get api-rehearsal
```

Copy the address exactly; it really is spelled `reheasal`. Check for **Connected**. To package kits locally instead, enter these commands inside Claude Code.

```text
/plugin marketplace add haardikmiglani/api-rehearsal
/plugin install api-rehearsal@haardik-tools
/reload-plugins
```

</details>

<details>
<summary><strong>Claude web or Desktop</strong> · Add a connector</summary>

1. Open **Settings → Connectors → Add custom connector**.
2. Name it **API Rehearsal** and enter `https://mcp.haardik.in/api-reheasal`.
3. Enable the connector in your conversation.

If you prefer the skill, [download the skill ZIP](https://raw.githubusercontent.com/haardikmiglani/api-rehearsal/main/downloads/api-rehearsal.zip) and upload it under **Customize → Skills**. Enable code execution to build kits.

</details>

<details>
<summary><strong>ChatGPT</strong> · Install the plugin</summary>

1. [Download the ChatGPT plugin](https://raw.githubusercontent.com/haardikmiglani/api-rehearsal/main/downloads/api-rehearsal-plugin.zip) and leave it zipped.
2. In ChatGPT on the web, open **Plugins → Add ZIP file** if available in your workspace.
3. Select the ZIP, review the permissions and start a new chat.

</details>

<details>
<summary><strong>Codex</strong> · Install the skill</summary>

Run once in a macOS or Linux terminal, then start a new Codex session.

```sh
mkdir -p ~/.agents/skills
git clone https://github.com/haardikmiglani/api-rehearsal.git ~/.agents/skills/api-rehearsal
```

</details>

## Write a plan by hand

A plan is a JSON file with one HTTPS address and a list of steps. Start from [`example.json`](example.json) and build it with `python3 scripts/build.py plan.json kit.zip`.

| In a step | What it does |
| --- | --- |
| `status` | The HTTP status you expect. |
| `equals` | Checks exact values, for example `{"stock": 12}`. |
| `types` | Checks types such as `integer`, `array` or `null`. |
| `save` | `{"id": "items.0.id"}` makes `${id}` available to later steps. If the value is missing or `null`, the steps that need it are skipped. |
| `headers` | List `API_KEY` under `env`, then use `"Authorization": "Bearer ${API_KEY}"`. The value comes from your environment or `.env`. |

| When you run it | What it does |
| --- | --- |
| `--check` | Sends every request once and prints the results. |
| `--check --json` | The same, as JSON for CI. It leaves out request and response contents. |
| `--timeout 5` | Changes the network timeout from the default 15 seconds. |
| `--retries 1` | Retries GET, HEAD and OPTIONS after a network failure or an unexpected 502, 503 or 504. Off by default. |

| Exit code | Meaning |
| --- | --- |
| 0 | Every check passed. |
| 1 | A check failed or was skipped. |
| 2 | The plan or settings need fixing. |

## Privacy

The hosted service checks your plan and builds the kit, so the plan passes through its server. It never calls your API. Use placeholders instead of real secrets in plans and chat. To keep everything on your computer, use the skill or `scripts/build.py`.

[Support](https://www.haardik.in/tools/api-rehearsal/support) · [Privacy](https://www.haardik.in/tools/api-rehearsal/privacy) · [Terms](https://www.haardik.in/tools/api-rehearsal/terms) · [Claude plugin license](plugins/api-rehearsal/LICENSE)

## Work on this project

Run `python3 -m unittest discover -s tests`, and rebuild the downloads with `python3 scripts/package.py`. The setup steps and FAQs on [haardik.in](https://www.haardik.in/tools/api-rehearsal) come from [`site/tool-page.json`](site/tool-page.json), so edit them there.

[Quickstart](docs/QUICKSTART.md) · [Guide](docs/GUIDE.md) · [Changelog](CHANGELOG.md) · [Notes for coding agents](AGENTS.md)

**Also by Haardik:** [Skill Auditor Linter](https://github.com/haardikmiglani/skill-auditor-linter) checks an agent skill before you install it. [Role-Based Agent Skills](https://github.com/haardikmiglani/role-based-agent-skills) is a library of 57 skills by job, including an [API migration review](https://github.com/haardikmiglani/role-based-agent-skills/blob/main/skills/api-contract-migration-guard/SKILL.md).
