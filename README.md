# API Rehearsal

Turn an OpenAPI spec, cURL example or API guide into a Python test kit with Claude, ChatGPT or Codex. Review each request before you run it, then inspect the response alongside it.

[Open API Rehearsal](https://www.haardik.in/tools/api-rehearsal) · [Download the offline demo](https://raw.githubusercontent.com/haardikmiglani/api-rehearsal/main/downloads/inventory-demo.zip) · [Connect your assistant](#connect-your-assistant) · [Example plan](example.json)

![Inventory test results with the HTTP request and response side by side](docs/inspector.png)

## Try the offline demo

1. Extract the demo ZIP and open a terminal in the folder containing `run.py`.
2. Run `python3 run.py` on macOS or Linux, or `py run.py` on Windows. You need Python 3.9+.
3. Select **Run flow** in the browser. Expand a result to see headers, timing and the response body.

**Expect three passes.** The last test asks for a missing item. It passes only when the API returns both a 404 and the expected error message.

The demo runs entirely on your computer. Press **Ctrl+C** to stop it.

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
