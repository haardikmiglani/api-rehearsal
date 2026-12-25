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


FIELDS = {"name", "method", "path", "status", "equals", "save", "json", "form", "headers", "types", "matches"}
METHODS = "GET POST PUT PATCH DELETE HEAD OPTIONS".split()


def check_origin(origin):
    if not isinstance(origin, str) or re.search(r"[\s\\\x00-\x1f]", origin):
        raise ValueError("Invalid origin")
    if origin == "demo":
        return
    url = urlsplit(origin)
    # Plain HTTP would expose credentials on a network, so it is only for a server on this computer.
    local = url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1")
    if (not (url.scheme == "https" or local) or not url.hostname or url.port == 0 or
            url.username is not None or origin != f"{url.scheme}://{url.netloc}"):
        raise ValueError("Use an HTTPS origin without credentials, path or query. http:// works for localhost only")


def check_step(step, names):
    """Raise ValueError for a bad step. Adds the names it captures to `names`."""
    if not isinstance(step, dict):
        raise ValueError("Use an object for each step")
    unknown, absent = sorted(set(step) - FIELDS), sorted({"name", "method", "path", "status"} - set(step))
    if unknown:
        raise ValueError(f"Unknown step fields: {', '.join(unknown)}. Use {', '.join(sorted(FIELDS))}")
    if absent:
        raise ValueError(f"Add {', '.join(absent)}")
    if (not isinstance(step["name"], str) or not step["name"].strip() or step["method"] not in METHODS
            or type(step["status"]) is not int or not 100 <= step["status"] <= 599):
        raise ValueError("Check name, method and integer HTTP status")
    runner.check_path(step["path"])
    runner.check_headers(step.get("headers", {}), template=True)
    if "form" in step:
        form = step["form"]
        if "json" in step:
            raise ValueError("Use json or form, not both")
        if not isinstance(form, dict) or len(form) > 50 or any(isinstance(v, (dict, list)) or v is None for v in form.values()):
            raise ValueError("Provide up to 50 form fields with text, number or boolean values")
    serialized = json.dumps(step, ensure_ascii=False)
    missing = sorted(set(re.findall(r'\$\{([^}]*)\}', serialized)) - names)
    if missing:
        raise ValueError("Add " + ", ".join("${%s}" % m for m in missing) + " to env, or save it in an earlier step")
    if '${' in re.sub(r'\$\{\w+\}', '', serialized):
        raise ValueError("Check environment names and earlier captures")
    for field in ("equals", "save", "types", "matches"):
        mapping = step.get(field, {})
        if not isinstance(mapping, dict) or len(mapping) > 20:
            raise ValueError(f"Provide up to 20 entries for {field}")
        for key, value in mapping.items():
            path = value if field == "save" else key
            if not isinstance(path, str) or not re.fullmatch(r"[^.\s]+(?:\.[^.\s]+)*", path):
                raise ValueError(f"Check the dotted path in {field}")
            if field == "types" and value not in runner.TYPES:
                raise ValueError("Use JSON types " + ", ".join(runner.TYPES))
            if field == "matches":
                try:
                    if not isinstance(value, str) or len(value) > 200:
                        raise ValueError
                    re.compile(value)
                except (ValueError, re.error):
                    raise ValueError(f"Use a regular expression of up to 200 characters for {key}") from None
            if field == "save":
                if key in names or not re.fullmatch("[a-z][a-z0-9_]{0,39}", key):
                    raise ValueError("Use a unique lowercase capture name")
                names.add(key)


def validate(plan):
    if not isinstance(plan, dict) or set(plan) != {"title", "origin", "env", "steps"}:
        raise ValueError("Expected title, origin, env and steps")
    if len(json.dumps(plan, ensure_ascii=False).encode()) > 96000:
        raise ValueError("Plan exceeds 96 KB")
    if not isinstance(plan["title"], str) or not plan["title"].strip():
        raise ValueError("Provide a plan title")
    check_origin(plan["origin"])
    env = plan["env"]
    if (not isinstance(env, list) or len(env) > 20 or
            not all(isinstance(n, str) and re.fullmatch("[A-Z][A-Z0-9_]{0,39}", n) for n in env)
            or len(set(env)) != len(env)):
        raise ValueError("Use up to 20 unique uppercase environment names")
    if not isinstance(plan["steps"], list) or not 1 <= len(plan["steps"]) <= 50:
        raise ValueError("Provide 1 to 50 steps")
    names, problems = set(env), []
    for i, step in enumerate(plan["steps"], 1):
        try:
            check_step(step, names)
        except (KeyError, ValueError, TypeError) as exc:
            problems.append(f"Step {i} — {exc}")
            # Later steps may use these captures, which are not the mistake to report.
            saved = step.get("save") if isinstance(step, dict) else None
            if isinstance(saved, dict):
                names.update(k for k in saved if isinstance(k, str))
    if problems:
        raise ValueError("\n".join(problems))


def build(plan, output):
    validate(plan)
    lines = [plan["title"], plan["origin"], "", "Run with python3 run.py or python3 run.py --check", ""]
    for i, s in enumerate(plan["steps"], 1):
        lines.append(f'{i}. {s["name"]} — {s["method"]} {s["path"]} → {s["status"]}')
        for field in ("json", "form", "equals", "types", "matches", "save"):
            if field in s:
                lines.append(f'   {field} {json.dumps(s[field], ensure_ascii=False)}')
    source = Path(__file__).with_name("runner.py").read_text(encoding="utf8")
    source = source.replace("PLAN = None", f"PLAN = {plan!r}", 1)
    compile(source, "run.py", "exec")
    with ZipFile(output, "x") as archive:
        for name, content in [
            ("run.py", source),
            (".env", "# Paste each value after the = sign\n" + "".join(n + "=\n" for n in plan["env"])),
            (".gitignore", "# Keeps your credentials out of Git\n.env\n"),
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
