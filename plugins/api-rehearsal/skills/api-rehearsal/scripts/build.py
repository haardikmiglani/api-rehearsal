import json
import re
import argparse
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


if __package__:
    from . import runner
else:
    import runner


def validate(plan):
    if not isinstance(plan, dict) or set(plan) != {"title", "origin", "env", "steps"}:
        raise ValueError("Expected title, origin, env and steps")
    if len(json.dumps(plan, ensure_ascii=False).encode()) > 96000:
        raise ValueError("Plan exceeds 96 KB")
    if not isinstance(plan["title"], str) or not plan["title"].strip():
        raise ValueError("Provide a plan title")
    if not isinstance(plan["origin"], str) or re.search(r"[\s\\\x00-\x1f]", plan["origin"]):
        raise ValueError("Invalid origin")
    origin = plan["origin"]
    url = urlsplit(origin)
    if origin != "demo" and (url.scheme != "https" or not url.hostname or url.port == 0 or
                             url.username is not None or origin != "https://" + url.netloc):
        raise ValueError("Use an HTTPS origin without credentials, path or query")
    env = plan["env"]
    if (not isinstance(env, list) or len(env) > 20 or
            not all(isinstance(n, str) and re.fullmatch("[A-Z][A-Z0-9_]{0,39}", n) for n in env)
            or len(set(env)) != len(env)):
        raise ValueError("Use up to 20 unique uppercase environment names")
    if not isinstance(plan["steps"], list) or not 1 <= len(plan["steps"]) <= 50:
        raise ValueError("Provide 1 to 50 steps")
    names = set(env)
    for i, step in enumerate(plan["steps"], 1):
        try:
            if not isinstance(step, dict) or set(step) - {
                    "name", "method", "path", "status", "equals", "save", "json", "headers", "types"}:
                raise ValueError("Unknown step fields")
            if (not isinstance(step["name"], str) or not step["name"].strip()
                    or step["method"] not in "GET POST PUT PATCH DELETE HEAD OPTIONS".split()
                    or type(step["status"]) is not int or not 100 <= step["status"] <= 599):
                raise ValueError("Check name, method and integer HTTP status")
            runner.check_path(step["path"])
            runner.check_headers(step.get("headers", {}), template=True)
            serialized = json.dumps(step)
            missing = set(re.findall(r'\$\{([^}]*)\}', serialized)) - names
            if missing or '${' in re.sub(r'\$\{\w+\}', '', serialized):
                raise ValueError("Check environment names and earlier captures")
            for field in ("equals", "save", "types"):
                mapping = step.get(field, {})
                if not isinstance(mapping, dict) or len(mapping) > 20:
                    raise ValueError(f"Provide up to 20 entries for {field}")
                for key, value in mapping.items():
                    path = value if field == "save" else key
                    if not isinstance(path, str) or not re.fullmatch(r"[^.\s]+(?:\.[^.\s]+)*", path):
                        raise ValueError(f"Check the dotted path in {field}")
                    if field == "types" and value not in runner.TYPES:
                        raise ValueError("Use JSON types " + ", ".join(runner.TYPES))
                    if field == "save":
                        if key in names or not re.fullmatch("[a-z][a-z0-9_]{0,39}", key):
                            raise ValueError("Use a unique lowercase capture name")
                        names.add(key)
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"Step {i} — {exc}") from exc


def build(plan, output):
    validate(plan)
    lines = [plan["title"], plan["origin"], "", "Run with python3 run.py or python3 run.py --check", ""]
    for i, s in enumerate(plan["steps"], 1):
        lines.append(f'{i}. {s["name"]} — {s["method"]} {s["path"]} → {s["status"]}')
        for field in ("equals", "types", "save"):
            if field in s:
                lines.append(f'   {field} {json.dumps(s[field])}')
    source = Path(__file__).with_name("runner.py").read_text(encoding="utf8")
    source = source.replace("PLAN = None", f"PLAN = {plan!r}", 1)
    compile(source, "run.py", "exec")
    with ZipFile(output, "x") as archive:
        for name, content in [
            ("run.py", source),
            (".env", "# Paste values after = without quotes\n" + "".join(n + "=\n" for n in plan["env"])),
            ("scenarios.txt", "\n".join(lines) + "\n"),
        ]:
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Package a reviewed JSON plan without sending requests.")
    cli.add_argument("plan", type=Path)
    cli.add_argument("output", type=Path, help="New ZIP path (never overwritten)")
    args = cli.parse_args()
    try:
        build(json.loads(args.plan.read_text(encoding="utf8")), args.output)
    except (ValueError, OSError, RecursionError) as exc:
        cli.error(str(exc))
