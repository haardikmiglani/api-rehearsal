# API Rehearsal

Turn an OpenAPI spec, cURL example or API guide into a reviewable Python test kit that catches regressions even on HTTP 200.

[![CI](https://github.com/haardikmiglani/api-rehearsal/actions/workflows/check.yml/badge.svg)](https://github.com/haardikmiglani/api-rehearsal/actions/workflows/check.yml) [![Plugin 1.3.3](https://img.shields.io/badge/Plugin-1.3.3-315e9c)](plugins/api-rehearsal/plugin.json) [![MIT license](https://img.shields.io/badge/license-MIT-35705f)](LICENSE)

## Documentation & Quick Links

- [Quickstart Guide](docs/QUICKSTART.md)
- [API Rehearsal Guide](docs/GUIDE.md)
- [API Rehearsal for AI Coding Agents](AGENTS.md)
- [Changelog](CHANGELOG.md) · [Latest Releases](https://github.com/haardikmiglani/api-rehearsal/releases)
- [Live API Rehearsal Tool](https://www.haardik.in/tools/api-rehearsal)

## Run the offline inventory demo

Python 3.9+ is enough. The [downloadable kit](downloads/inventory-demo.zip) includes a loopback API, so you can try captures and assertions without accounts, packages or API keys.

```sh
git clone --depth 1 https://github.com/haardikmiglani/api-rehearsal.git
cd api-rehearsal
python3 -m zipfile -e downloads/inventory-demo.zip happy
python3 happy/run.py --check
```

The [plan](example.json) saves an item ID, checks its stock and expects a 404 for a missing item. All three should pass.

![The inventory demo passes, then the regression fixture reports both a type mismatch and a stock value mismatch](docs/regression.svg)

### Reproduce the failure

The [regression plan](examples/regression.json) expects a string and then a stock count of 13. The same local endpoint returns the number 12. The last command intentionally exits 1.

```sh
python3 scripts/build.py examples/regression.json drift.zip
python3 -m zipfile -e drift.zip drift
python3 drift/run.py --check
```

For a browser walkthrough, run `python3 happy/run.py` and select **Run flow**. Use the printed localhost address if your browser stays closed. Stop with Ctrl+C.

![The local inspector shows request and response side by side](docs/inspector.png)

## From a reviewed plan to CI

Build with `python3 scripts/build.py plan.json kit.zip`. The builder creates a new file and sends no requests. Inspect `scenarios.txt` before running a kit. Use one sandbox HTTPS origin, a relative `path` and an integer `status` per step.

| Field or option | Effect |
| --- | --- |
| `headers` | Declare `API_KEY` in `env` and use `"Authorization": "Bearer ${API_KEY}"`. Supply values in the environment or the extracted local `.env`. Environment wins. |
| `save` | `{"id":"items.0.id"}` makes `${id}` available to later steps. Missing captures skip dependent requests. |
| `equals` and `types` | Check dotted fields against literal JSON values or types such as `integer`, `array` or `null`. |
| `--check --json` | **Immediately executes the plan**, including writes. Prints a step summary without raw traces or timings. Exit 0 for success, 1 for a failure or skip, 2 for configuration errors. |
| `--timeout 5 --retries 1` | Set a per-socket timeout and one extra attempt for GET, HEAD or OPTIONS on network interruptions or unexpected 502/503/504. Defaults are 15 seconds and zero retries. |

No rollback is performed. Keep real credentials, local traces and populated `.env` files private. For development run `python3 -m unittest discover -s tests`. Rebuild downloads with `python3 scripts/package.py`.

## Connect your assistant

<details>
<summary><strong>Claude Code</strong> · Connect over MCP or install the local plugin</summary>

For hosted plan validation and kit generation, run these commands in your project terminal.

```sh
claude mcp add --transport http api-rehearsal https://mcp.haardik.in/api-reheasal
claude mcp get api-rehearsal
```

Check for **Connected**. To package kits locally instead, enter these commands inside Claude Code.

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

## Test your own API

Attach a redacted example and try this prompt.

> Use API Rehearsal to plan a successful lookup and a missing-record test. Show the requests and expected responses. Wait for my approval before building the kit.

Review the target and any writes. After approval, extract the kit, add sandbox credentials to the local `.env` file and run it as above.

**Privacy** · The hosted MCP processes your plan. Keep secrets out of chat and use placeholders. Running a kit can change real data.

[Support](https://www.haardik.in/tools/api-rehearsal/support) · [Privacy](https://www.haardik.in/tools/api-rehearsal/privacy) · [Terms](https://www.haardik.in/tools/api-rehearsal/terms) · [Claude plugin license](plugins/api-rehearsal/LICENSE)

## Website content source

The API Rehearsal page on [haardik.in](https://www.haardik.in/tools/api-rehearsal) reads its setup steps and FAQs from [`site/tool-page.json`](site/tool-page.json). The site refreshes that public file every five minutes, so edit it in this repository to update those sections.

## Related Tools

- [Skill Auditor Linter](https://github.com/haardikmiglani/skill-auditor-linter) checks SKILL.md files before installation.
- [Role-Based Agent Skills](https://github.com/haardikmiglani/role-based-agent-skills) includes an [API migration review](https://github.com/haardikmiglani/role-based-agent-skills/blob/main/skills/api-contract-migration-guard/SKILL.md).
- [API Rehearsal MCP setup](https://github.com/haardikmiglani/api-rehearsal#connect-your-assistant) explains how to validate plans and connect an assistant to the hosted endpoint.
