# API Rehearsal Guide

Turn a reviewed API example into repeatable local regression checks, with explicit expected status, captured values, type assertions and a visible execution boundary.

← Back to [README](../README.md)

## Build, review, then run

Build a kit from a JSON plan:

```sh
python3 scripts/build.py plan.json kit.zip
python3 -m zipfile -e kit.zip rehearsal
```

Kit generation creates a file and makes no target requests. Review `scenarios.txt`, the target origin, methods and any writes before execution. To run checks, use `python3 rehearsal/run.py --check`; `--json` adds a machine-readable step summary without raw traces or timings. `--junit report.xml` writes the same results, with timings, in the format CI systems read.

## Draft a plan from OpenAPI or cURL

```sh
python3 scripts/draft.py openapi.json plan.json
```

The drafter reads OpenAPI 3 or Swagger 2 in JSON, or a text file of cURL commands, and sends nothing. It keeps examples from the document, turns path IDs and credentials into environment placeholders, and prints what it left out. A plan holds 50 steps, so use `--match TEXT` to pick paths in a large document. `--writes` includes operations that can change data. Correct the result before you build it: a drafted check is only as good as the document behind it.

## Model the assertions

- Give each step a relative `path` and integer expected `status`.
- Use `headers` with an environment placeholder such as `"Authorization": "Bearer ${API_KEY}"`; declare the variable in `env` and supply its value to the extracted local `.env` or process environment.
- Use `save` to capture a dotted response field for a later step, for example `{"id":"items.0.id"}`. A missing capture skips dependent requests.
- Use `equals` for literal JSON comparisons and `types` for values such as `integer`, `array` or `null`.
- Use `matches` for text that varies but has a known shape, such as an ID or a date. The regular expression must fit the whole value, and a mismatch does not print it.
- Use `json` for a JSON body or `form` for a URL-encoded one. A step has one or the other.

Use one sandbox HTTPS origin for real API plans, or `http://` with `localhost`, `127.0.0.1` or `[::1]` for a server on your own computer. `demo` is available for local fixtures. Host checks are syntactic and do not make an origin safe by themselves.

## Read the exit status

| Exit code | Meaning |
| --- | --- |
| 0 | Every planned check passed. |
| 1 | A check failed or a dependent step was skipped. |
| 2 | Plan or configuration error. |

## Keep execution deliberate

`--check` immediately executes each request, including writes. The builder does not. Use synthetic data and a sandbox, keep credentials in the local environment, and do not paste secrets into plans. Review each target and side effect before running a generated kit.
