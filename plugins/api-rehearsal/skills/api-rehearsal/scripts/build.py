import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED


def build(plan, output):
    origin = plan["origin"]
    url = urlsplit(origin)
    if origin != "demo" and (url.scheme != "https" or not url.hostname or
                             url.username is not None or origin != "https://" + url.netloc):
        raise ValueError("Use an HTTPS origin without credentials, path or query")
    lines = [plan["title"], origin, "", "Run with python3 run.py", ""]
    names = set(plan["env"])
    if not all(re.fullmatch("[A-Z][A-Z0-9_]*", n) for n in names) or not plan["steps"]:
        raise ValueError("Check environment names and steps")
    for i, s in enumerate(plan["steps"], 1):
        if (s["method"] not in "GET POST PUT PATCH DELETE HEAD OPTIONS".split()
                or not s["path"].startswith("/") or not 100 <= s["status"] <= 599):
            raise ValueError(s["name"])
        missing = set(re.findall(r'\$\{([^}]*)\}', json.dumps(s))) - names
        if missing:
            raise ValueError(f"Undefined variables: {missing}")
        for key in s.get("save", {}):
            if key in names or not re.fullmatch("[a-z][a-z0-9_]*", key):
                raise ValueError(key)
            names.add(key)
        lines.append(f'{i}. {s["name"]} — {s["method"]} {s["path"]} → {s["status"]}')
        for field in ("equals", "save"):
            if field in s:
                lines.append(f'   {field} {json.dumps(s[field])}')
    source = Path(__file__).with_name("runner.py").read_text(encoding="utf8")
    source = source.replace("PLAN = None", f"PLAN = {plan!r}", 1)
    compile(source, "run.py", "exec")
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        archive.writestr("run.py", source)
        archive.writestr(".env", "# Paste values after = without quotes\n" +
                         "".join(n + "=\n" for n in plan["env"]))
        archive.writestr("scenarios.txt", "\n".join(lines) + "\n")


if __name__ == "__main__":
    build(json.loads(Path(sys.argv[1]).read_text(encoding="utf8")), sys.argv[2])
