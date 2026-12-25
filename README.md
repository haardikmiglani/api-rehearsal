<p align="center">
<a href="https://www.haardik.in/tools/api-rehearsal"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/hero-still.webp"><img src="docs/hero.webp" width="100%" alt="API Rehearsal: thirteen columns of light stand in a circle in a dark hall. The reply says 200 OK, but one column flickers red: 12 of 13 in stock."></picture></a>
</p>

# API Rehearsal: API contract testing from your docs

An API can break and still answer 200 OK. **API Rehearsal turns an OpenAPI spec, a cURL command or an API guide into tests that notice.** Your AI assistant writes the test plan, you approve it, and you get a small Python kit that checks status codes, values and types on your own computer or in CI.

**[Try it](https://www.haardik.in/tools/api-rehearsal)** · [Connect Claude, ChatGPT or Codex](#connect-claude-chatgpt-or-codex-to-your-api-tests) · [Quickstart](docs/QUICKSTART.md) · [Releases](https://github.com/haardikmiglani/api-rehearsal/releases)

[![CI](https://github.com/haardikmiglani/api-rehearsal/actions/workflows/check.yml/badge.svg)](https://github.com/haardikmiglani/api-rehearsal/actions/workflows/check.yml) [![Release](https://img.shields.io/github/v/release/haardikmiglani/api-rehearsal?color=1b2436&labelColor=05070d)](https://github.com/haardikmiglani/api-rehearsal/releases) [![Python 3.9 or newer](https://img.shields.io/badge/python-3.9%2B-1b2436?labelColor=05070d)](#see-it-catch-a-bug) [![MCP server](https://img.shields.io/badge/MCP-server-1b2436?labelColor=05070d)](#connect-claude-chatgpt-or-codex-to-your-api-tests) [![MIT license](https://img.shields.io/badge/license-MIT-1b2436?labelColor=05070d)](LICENSE)

<img src="docs/flow.webp" width="100%" alt="Three dark glass slabs. API docs become a test plan that you approve, then a Python kit that you run.">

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

Every reply is still 200 OK, but the kit sees the difference and exits with 1:

```text
Passed   List stock  HTTP 200
Failed   Check stock type  ValueError stock expected string, received number
Failed   Check stock value  ValueError stock expected 13, received 12
```

To click through the requests in a browser, run `python3 happy/run.py` and select **Run flow**. Press Ctrl+C to stop.

![The local inspector shows each request beside its response](docs/inspector.png)

## Test your own API

[Connect your assistant](#connect-claude-chatgpt-or-codex-to-your-api-tests), attach an example with the secrets removed, and send this:

> Use API Rehearsal to plan a successful lookup and a missing-record test. Show the requests and expected responses. Wait for my approval before building the kit.

1. **Review the plan.** Check the address and anything that creates, changes or deletes data.
2. **Extract the kit.** Read `scenarios.txt` and add sandbox credentials to `.env`.
3. **Run it.** Use `python3 run.py` for the browser view, or `python3 run.py --check` in a terminal or CI.

> [!WARNING]
> Building a kit sends nothing. Running one sends every request in the plan, including writes, and does not undo them. Use a sandbox, and never commit a filled-in `.env`.

### Or draft the plan without an assistant

Give it an OpenAPI file in JSON, or a text file of cURL commands. It runs offline and swaps any credentials it finds for placeholders.

```sh
python3 scripts/draft.py openapi.json plan.json --match /orders
python3 scripts/draft.py commands.txt plan.json
```

From OpenAPI you get the documented status and a type check for each required field. Requests that change data are left out unless you add `--writes`. A cURL command does not say what to expect, so set the real status yourself. Then build it with `python3 scripts/build.py plan.json kit.zip`.

## Connect Claude, ChatGPT or Codex to your API tests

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

## Write an API test plan by hand

A plan is a JSON file with one address and a list of steps. The address is HTTPS, or `http://localhost:3000` style for a server on your own computer. Start from [`example.json`](example.json) and build it with `python3 scripts/build.py plan.json kit.zip`.

| In a step | What it does |
| --- | --- |
| `status` | The HTTP status you expect. |
| `equals` | Checks exact values, for example `{"stock": 12}`. |
| `types` | Checks types such as `integer`, `array` or `null`. |
| `matches` | Checks text against a regular expression, for example `{"id": "ord_\\d+"}`. It has to fit the whole value. |
| `json` or `form` | The request body. Use `form` for OAuth token requests and other URL-encoded APIs. |
| `save` | `{"id": "items.0.id"}` makes `${id}` available to later steps. If the value is missing or `null`, the steps that need it are skipped. |
| `headers` | List `API_KEY` under `env`, then use `"Authorization": "Bearer ${API_KEY}"`. The value comes from your environment or `.env`. A token saved by an earlier step works too. |

| When you run it | What it does |
| --- | --- |
| `--check` | Sends every request once and prints the results. |
| `--check --json` | The same, as JSON for CI. It leaves out request and response contents. |
| `--check --junit report.xml` | Also writes a JUnit report, so your CI shows each step as a test. |
| `--timeout 5` | Changes the network timeout from the default 15 seconds. |
| `--retries 1` | Retries GET, HEAD and OPTIONS after a network failure or an unexpected 502, 503 or 504. Off by default. |

| Exit code | Meaning |
| --- | --- |
| 0 | Every check passed. |
| 1 | A check failed or was skipped. |
| 2 | The plan or settings need fixing. |

The hosted MCP server does not take `form`, `matches`, a localhost address or a saved token in `Authorization` yet. Build those plans with the skill or `scripts/build.py`.

## Questions

### Does it call my API?

Only the kit does, when you run it. Building a plan or a kit never contacts your API.

### Does the hosted MCP server see my data?

It sees the plan, because it checks the plan and builds the kit. Use placeholders instead of real secrets in plans and chat. To keep everything on your computer, use the skill or `scripts/build.py`.

### Do I need an OpenAPI spec?

No. A cURL command or a page of documentation is enough to start. If you have a spec in YAML, save it as JSON for `scripts/draft.py`.

### Can I run it in CI?

Yes. Run `python3 run.py --check` in the extracted kit. It needs Python and no packages, and any exit code other than 0 fails the job. Add `--junit report.xml` to see each step in your CI’s test report.

## Work on this project

Run `python3 -m unittest discover -s tests`, and rebuild the downloads with `python3 scripts/package.py`. The setup steps and FAQs on [haardik.in](https://www.haardik.in/tools/api-rehearsal) come from [`site/tool-page.json`](site/tool-page.json), so edit them there.

## More from this workshop

- **[Skill Auditor Linter](https://github.com/haardikmiglani/skill-auditor-linter)**: scan an AI agent skill before you install it.
- **[Role-Based Agent Skills](https://github.com/haardikmiglani/role-based-agent-skills)**: 57 agent skills by job, including an [API migration review](https://github.com/haardikmiglani/role-based-agent-skills/blob/main/skills/api-contract-migration-guard/SKILL.md).
- **[26 free developer tools](https://www.haardik.in/tools)**, including an [API client](https://www.haardik.in/tools/api-runner) and a [webhook signature debugger](https://www.haardik.in/tools/webhook-signature-debugger).

[Guide](docs/GUIDE.md) · [Changelog](CHANGELOG.md) · [Notes for coding agents](AGENTS.md) · [Support](https://www.haardik.in/tools/api-rehearsal/support) · [Privacy](https://www.haardik.in/tools/api-rehearsal/privacy) · [Terms](https://www.haardik.in/tools/api-rehearsal/terms) · [Claude plugin license](plugins/api-rehearsal/LICENSE) · Built by [Haardik Miglani](https://www.haardik.in)
