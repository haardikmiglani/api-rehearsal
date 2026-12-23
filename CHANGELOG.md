# Changelog

Version history for API Rehearsal plans and generated Python kits, including assertions, assistant integrations and the explicit request-execution boundary for generated tests.

← Back to [README](README.md)

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [Unreleased]

### Fixed

- Saving a `null`, an object or an array now fails that step. The next request used to go out as `/items/None`, and could still pass.
- Saved booleans are sent as `true` and `false`.
- Secrets that contain quotes, backslashes or accents are hidden in the local inspector when they sit inside a JSON body.

### Added

- A `.gitignore` for extracted kits and their `.env` files.

## [1.3.3] - 2026-12-19

### Added

- OpenAPI, cURL and API-guide workflows that produce reviewable Python test kits.
- Expected-status, type and equality checks, captured values for later steps, and clear exit codes for passed, failed and invalid plans.
- Offline inventory fixtures and an intentional regression example for checking the runner.
- Claude, ChatGPT, Codex and MCP integration materials.

### Safety

- Kit creation does not contact the target API; running a kit can perform writes and requires target and side-effect review.
