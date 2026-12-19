# API Rehearsal for AI Coding Agents

Use these checks when changing plan validation, test-kit generation, the local runner, assistant integrations, website content, safety guarantees or test coverage.

← Back to [README](README.md)

## Preserve the safety boundary

- Building a kit must not execute the plan or contact its target.
- Running a kit may issue writes; make that boundary explicit in tool descriptions and UI copy.
- Keep secrets out of logs and generated examples; use placeholders and synthetic fixtures.
- Preserve status, capture, equality, type, skip and configuration-error behavior in tests.

## Verify changes

Use the repository's documented offline inventory demo and CI workflow. The first three demo scenarios should pass; the regression fixture should report the expected mismatch and exit 1. When editing site-facing copy, keep `site/tool-page.json` and the matching README instructions aligned.

Before committing, review `git diff --check` and ensure examples never point at an uncontrolled production target.
