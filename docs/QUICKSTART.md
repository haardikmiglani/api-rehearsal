# Quickstart Guide

Run the offline inventory kit with Python alone, then compare its passing checks with a regression fixture that deliberately detects incorrect API behavior.

← Back to [README](../README.md)

## Requirements

- Python 3.9 or newer
- No account, API key, or third-party Python package for the bundled demo

## Run the happy-path demo

```sh
git clone --depth 1 https://github.com/haardikmiglani/api-rehearsal.git
cd api-rehearsal
python3 -m zipfile -e downloads/inventory-demo.zip happy
python3 happy/run.py --check
```

The kit starts a loopback API and checks a saved item, its stock value, and a missing item expected to return 404. The three demo scenarios should pass.

## See a regression fail

```sh
python3 scripts/build.py examples/regression.json drift.zip
python3 -m zipfile -e drift.zip drift
python3 drift/run.py --check
```

The final command is expected to exit 1: the fixture catches a type mismatch and an incorrect stock value. It uses the local demo endpoint, not a production API.

## Build from your own plan

```sh
python3 scripts/build.py plan.json kit.zip
```

Building creates a kit and does not send requests. Read the [API Rehearsal Guide](GUIDE.md) before running a kit against a target, especially if its steps can write data.
