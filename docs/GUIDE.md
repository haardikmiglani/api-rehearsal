# API Rehearsal Guide

Turn a reviewed API example into repeatable local regression checks, with explicit expected status, captured values, type assertions and a visible execution boundary.

← Back to [README](../README.md)

## Build, review, then run

Build a kit from a JSON plan:

```sh
python3 scripts/build.py plan.json kit.zip
python3 -m zipfile -e kit.zip rehearsal
```

Kit generation creates a file and makes no target requests. Review `scenarios.txt`, the target origin, methods and any writes before execution. To run checks, use `python3 rehearsal/run.py --check`; `--json` adds a machine-readable step summary without raw traces or timings.

## Model the assertions

- Give each step a relative `path` and integer expected `status`.
- Use `headers` with an environment placeholder such as `"Authorization": "Bearer ${API_KEY}"`; declare the variable in `env` and supply its value to the extracted local `.env` or process environment.
- Use `save` to capture a dotted response field for a later step, for example `{"id":"items.0.id"}`. A missing capture skips dependent requests.
- Use `equals` for literal JSON comparisons and `types` for values such as `integer`, `array` or `null`.

Use one sandbox HTTPS origin for real API plans. `demo` is available for local fixtures. Host checks are syntactic and do not make an origin safe by themselves.

## Read the exit status

| Exit code | Meaning |
| --- | --- |
| 0 | Every planned check passed. |
| 1 | A check failed or a dependent step was skipped. |
| 2 | Plan or configuration error. |

## Keep execution deliberate

`--check` immediately executes each request, including writes. The builder does not. Use synthetic data and a sandbox, keep credentials in the local environment, and do not paste secrets into plans. Review each target and side effect before running a generated kit.
