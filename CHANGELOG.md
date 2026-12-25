# Changelog

Version history for API Rehearsal plans and generated Python kits, including assertions, assistant integrations and the explicit request-execution boundary for generated tests.

← Back to [README](README.md)

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [1.4.2] - 2026-12-25

### Changed

- The plugin links to the one privacy policy for all haardik.in tools, https://www.haardik.in/tools/privacy, which has a section about API Rehearsal.

## [1.4.1] - 2026-12-25

### Fixed

- The plugin's privacy policy, support and terms links work again. They had returned 404 since 19 December.

## [1.4.0] - 2026-12-25

### Fixed

- Saving a `null`, an object or an array now fails that step. The next request used to go out as `/items/None`, and could still pass.
- Saved booleans are sent as `true` and `false`.
- Secrets that contain quotes, backslashes or accents are hidden in the local inspector when they sit inside a JSON body. The same goes for their URL-encoded spelling.
- A token saved by one step can now sign the next ones, as in `"Authorization": "Bearer ${access_token}"`. Login flows used to be rejected.
- Quotes around a value in `.env`, and a leading `export`, are no longer sent as part of the value.
- A step name that the terminal cannot show no longer stops the run.

### Added

- `scripts/draft.py` drafts a plan from an OpenAPI JSON file or cURL commands, offline and without an assistant. Credentials become placeholders.
- `form` sends a URL-encoded body, as OAuth token requests and many payment APIs expect.
- `matches` checks text against a regular expression.
- `http://` addresses work for a server on your own computer.
- `--check --junit report.xml` writes a report that CI systems can show.
- Every kit has a `.gitignore` that covers `.env`, and `scenarios.txt` lists request bodies.

### Changed

- A rejected plan lists every step with a problem, and names the unknown field or missing placeholder.
- CI tests Python 3.9 and 3.14 on Linux and 3.13 on Windows.

## [1.3.3] - 2026-12-19

### Added

- OpenAPI, cURL and API-guide workflows that produce reviewable Python test kits.
- Expected-status, type and equality checks, captured values for later steps, and clear exit codes for passed, failed and invalid plans.
- Offline inventory fixtures and an intentional regression example for checking the runner.
- Claude, ChatGPT, Codex and MCP integration materials.

### Safety

- Kit creation does not contact the target API; running a kit can perform writes and requires target and side-effect review.
