"""Draft a test plan from an OpenAPI JSON file or a text file of cURL commands.

Nothing is sent. Credentials found in the input are replaced with placeholders and never written out.
The draft is a starting point: read it, correct the expected results, then build a kit from it.
"""
import argparse
import json
import re
import shlex
import sys
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

if __package__:
    from . import runner
    from .build import METHODS, validate
else:
    import runner
    from build import METHODS, validate

READS = ("GET", "HEAD", "OPTIONS")
SECRET = re.compile(r"(?:^|[_.-])(?:api[_-]?key|key|secret|password|passwd|pwd|token|auth|authorization|signature|sig|cookie)$", re.I)
CREDENTIAL = re.compile(r"\b(?:sk|pk|rk|ghp|gho|xox[abp]|eyJ)[-_A-Za-z0-9.]{12,}|\bbearer\s+(?!\$\{)\S+", re.I)


class Draft:
    def __init__(self, title):
        self.plan = {"title": title, "origin": "", "env": [], "steps": []}
        self.notes = []

    def variable(self, name):
        """A placeholder for a value that the user fills in locally."""
        name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name))
        name = re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")[:40] or "VALUE"
        name = name if name[0].isalpha() else "V_" + name[:38]
        if name not in self.plan["env"]:
            self.plan["env"].append(name)
        return "${%s}" % name

    def hide(self, value, name=""):
        """Copy a JSON value with anything that looks like a credential replaced."""
        if isinstance(value, dict):
            return {k: self.hide(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self.hide(v, name) for v in value]
        camel = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
        if value not in (None, "") and not isinstance(value, bool) and (
                SECRET.search(camel) or (isinstance(value, str) and CREDENTIAL.search(value))):
            return self.variable(name or "SECRET")
        return value.replace("${", "$ {") if isinstance(value, str) else value

    def header(self, name, value):
        scheme = re.match(r"(bearer|basic|token)\s+", value, re.I)
        if name.lower() == "authorization":
            return (value[:scheme.end(1)] + " " if scheme else "") + self.variable(
                "BASIC_CREDENTIALS" if scheme and scheme[1].lower() == "basic" else "API_TOKEN")
        if name.lower() in runner.AUTH or SECRET.search(name):
            return self.variable(name)
        return self.hide(value)

    def query(self, pairs):
        safe = [(k, self.hide(v, k)) for k, v in pairs]
        # Leave ${NAME} readable, so that the runner can fill it in.
        return urlencode(safe, quote_via=lambda v, *_: v if re.fullmatch(r"\$\{\w+\}", v) else quote(v, safe=""))

    def address(self, scheme, host):
        if scheme == "http" and urlsplit("//" + host).hostname not in ("localhost", "127.0.0.1", "::1"):
            self.notes.append("The address was http://. A kit sends requests to another computer over HTTPS only, so it was changed.")
            scheme = "https"
        return f"{scheme}://{host}"

    def add(self, step):
        self.plan["steps"].append(step)


def commands(text):
    """Split a file into cURL commands. A command ends at a line that does not finish with a backslash."""
    text = re.sub(r"[\\^`][ \t]*\r?\n", " ", text)
    lexer = shlex.shlex(text.replace("\r\n", "\n"), posix=True, punctuation_chars=";&|\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t", True, "#"
    current = []
    for token in list(lexer) + [";"]:
        if re.fullmatch(r"[;&|\n]+", token):
            if current and current[0] == "curl":
                yield current[1:]
            current = []
        else:
            # Shell prompts are common in documentation.
            if current or token not in ("$", ">"):
                current.append(token)


ALIASES = {"-X": "--request", "-H": "--header", "-d": "--data", "-u": "--user", "-A": "--user-agent",
           "-e": "--referer", "-b": "--cookie", "-F": "--form", "-I": "--head", "-G": "--get", "-o": "--output",
           "-m": "--max-time", "-w": "--write-out", "-x": "--proxy", "-E": "--cert", "-T": "--upload-file"}
VALUED = {"--request", "--header", "--data", "--data-raw", "--data-ascii", "--data-binary", "--data-urlencode", "--json",
          "--user", "--user-agent", "--referer", "--cookie", "--form", "--form-string", "--output", "--max-time",
          "--connect-timeout", "--write-out", "--proxy", "--cert", "--key", "--cacert", "--retry", "--url", "--upload-file",
          "--oauth2-bearer"}
REFUSED = {"--form": "file uploads and multipart forms", "--form-string": "multipart forms", "--upload-file": "file uploads",
           "--cert": "client certificates", "--key": "client certificates", "--proxy": "proxies"}


def from_curl(text, draft):
    for number, words in enumerate(commands(text), 1):
        method, url, headers, data, flags, words = None, None, {}, [], set(), list(words)
        while words:
            word = words.pop(0)
            name, joined, value = word.partition("=") if word.startswith("--") else (word, "", "")
            if re.match(r"-[A-Za-z].", word) and word[:2] in ALIASES and ALIASES[word[:2]] in VALUED:
                name, joined, value = word[:2], "=", word[2:]
            name = ALIASES.get(name, name)
            if name in VALUED:
                if not joined:
                    if not words:
                        raise ValueError(f"cURL command {number}: {name} needs a value")
                    value = words.pop(0)
                if name in REFUSED:
                    raise ValueError(f"cURL command {number}: {REFUSED[name]} are not supported")
                if name == "--request":
                    method = value.upper()
                elif name == "--url":
                    url = value
                elif name == "--header" and ":" in value:
                    key, _, content = value.partition(":")
                    headers[key.strip()] = content.strip()
                elif name == "--user":
                    headers["Authorization"] = "Basic x"
                    draft.notes.append("BASIC_CREDENTIALS is the Base64 form of user:password.")
                elif name == "--oauth2-bearer":
                    headers["Authorization"] = "Bearer x"
                elif name == "--cookie":
                    headers["Cookie"] = value
                elif name == "--json":
                    headers.setdefault("Content-Type", "application/json")
                    headers.setdefault("Accept", "application/json")
                    data.append((name, value))
                elif name.startswith("--data"):
                    data.append((name, value))
            elif name in ("--head", "--get"):
                flags.add(name)
            elif not word.startswith("-") and url is None:
                url = word
        if not url:
            raise ValueError(f"cURL command {number}: add the URL")
        parts = urlsplit(url if "://" in url else "https://" + url)
        origin = draft.address(parts.scheme, parts.netloc.rpartition("@")[2])
        if draft.plan["origin"] not in ("", origin):
            raise ValueError(f"cURL command {number}: a plan has one address, but this uses {origin} after {draft.plan['origin']}")
        draft.plan["origin"] = origin
        if any(value.startswith("@") for name, value in data if name != "--data-raw"):
            raise ValueError(f"cURL command {number}: put the body in the command. A file such as @body.json is not read")
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        if "--get" in flags:
            pairs += [p for _, value in data for p in parse_qsl(value, keep_blank_values=True)]
            data = []
        path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._{}")
        step = {"name": "", "method": method or ("HEAD" if "--head" in flags else "POST" if data else "GET"), "path": path}
        if pairs:
            step["path"] += "?" + draft.query(pairs)
        kind = next((v for k, v in headers.items() if k.lower() == "content-type"), "")
        if data:
            body = "&".join(value for _, value in data) if len(data) > 1 else data[0][1]
            try:
                step["json"] = draft.hide(json.loads(body))
            except ValueError:
                if "json" in kind:
                    raise ValueError(f"cURL command {number}: the body is not valid JSON") from None
                step["form"] = {k: draft.hide(v, k) for k, v in parse_qsl(body, keep_blank_values=True)}
        headers = {k: draft.header(k, v) for k, v in headers.items() if k.lower() not in runner.RESERVED
                   and not (k.lower() == "content-type" and ("json" in step or "form" in step)
                            and v.split(";")[0].strip() in ("application/json", "application/x-www-form-urlencoded"))}
        if headers:
            step["headers"] = headers
        step["name"] = f"{step['method'].title()} {parts.path or '/'}"
        step["status"] = 200
        draft.add(step)
    if draft.plan["steps"]:
        draft.notes.append("A cURL command does not say what to expect. Every step expects 200, so set the real status and add checks.")


def resolve(spec, node, depth=0):
    """Follow a local $ref and merge allOf."""
    while isinstance(node, dict) and "$ref" in node and depth < 20:
        ref, depth = node["$ref"], depth + 1
        if not isinstance(ref, str) or not ref.startswith("#/"):
            return {}
        node = spec
        for part in ref[2:].split("/"):
            node = node.get(part.replace("~1", "/").replace("~0", "~"), {}) if isinstance(node, dict) else {}
    if isinstance(node, dict) and "allOf" in node and depth < 20:
        merged = {k: v for k, v in node.items() if k != "allOf"}
        for part in node["allOf"]:
            part = resolve(spec, part, depth + 1)
            merged = {**part, **merged, "properties": {**part.get("properties", {}), **merged.get("properties", {})},
                      "required": part.get("required", []) + merged.get("required", [])}
        return merged
    return node if isinstance(node, dict) else {}


def sample(spec, schema, depth=0):
    """An example value for a request, from the examples in the document where there are any."""
    schema = resolve(spec, schema)
    for key in ("example", "default", "const"):
        if key in schema:
            return schema[key]
    for key in ("examples", "enum"):
        if isinstance(schema.get(key), list) and schema[key]:
            return schema[key][0]
    for key in ("oneOf", "anyOf"):
        if schema.get(key):
            return sample(spec, schema[key][0], depth + 1)
    kind = schema.get("type")
    kind = next((k for k in kind if k != "null"), None) if isinstance(kind, list) else kind
    if kind == "object" or "properties" in schema:
        if depth > 6:
            return {}
        return {k: sample(spec, v, depth + 1) for k, v in schema.get("properties", {}).items() if k in schema.get("required", [])}
    if kind == "array":
        return [sample(spec, schema.get("items", {}), depth + 1)] if depth < 6 else []
    formats = {"date": "2026-01-31", "date-time": "2026-01-31T09:30:00Z", "email": "test@example.com",
               "uuid": "00000000-0000-4000-8000-000000000000", "uri": "https://example.com"}
    return {"integer": schema.get("minimum", 1), "number": schema.get("minimum", 1), "boolean": True}.get(
        kind, formats.get(schema.get("format"), "test"))


def media(content, wanted):
    return next((v for k, v in (content or {}).items() if re.search(wanted, k)), None)


def checks(spec, schema):
    """Type checks for the fields the document promises, one level down in lists."""
    schema, prefix, found = resolve(spec, schema), "", {}
    if schema.get("type") == "array":
        return {}
    for name, value in schema.get("properties", {}).items():
        value = resolve(spec, value)
        # A field that may be missing or null cannot be checked for one type.
        if (name in schema.get("required", []) and value.get("type") in runner.TYPES and not value.get("nullable")
                and re.fullmatch(r"[^.\s]+", name) and len(found) < 20):
            found[prefix + name] = value["type"]
    return found


def from_openapi(spec, draft, writes, match):
    version = str(spec.get("openapi") or spec.get("swagger") or "")
    if not re.match(r"[23]\.", version) or not isinstance(spec.get("paths"), dict):
        raise ValueError("Expected an OpenAPI 3 or Swagger 2 document with paths")
    if "swagger" in spec:
        base = f"{'https' if 'https' in spec.get('schemes', ['https']) else 'http'}://{spec.get('host', '')}{spec.get('basePath', '')}"
        schemes = spec.get("securityDefinitions", {})
    else:
        server = resolve(spec, (spec.get("servers") or [{}])[0])
        base = re.sub(r"\{(\w+)\}", lambda m: str(server.get("variables", {}).get(m[1], {}).get("default", "")), server.get("url", ""))
        schemes = spec.get("components", {}).get("securitySchemes", {})
    address = urlsplit(base)
    draft.plan["origin"] = draft.address(address.scheme, address.netloc) if address.netloc else "https://api.example.com"
    if not address.netloc:
        draft.notes.append("The document has no full server address. Replace https://api.example.com with your sandbox.")
    skipped = {"write": 0, "limit": 0}
    for path, item in spec["paths"].items():
        item = resolve(spec, item)
        for verb, operation in item.items():
            method = verb.upper()
            if method not in METHODS or not isinstance(operation, dict) or (match and match not in path):
                continue
            if method not in READS and not writes:
                skipped["write"] += 1
                continue
            if len(draft.plan["steps"]) == 50:
                skipped["limit"] += 1
                continue
            known = list(draft.plan["env"])
            step = operation_step(spec, schemes, address.path.rstrip("/"), path, item, method, operation, draft)
            if len(draft.plan["env"]) > 20:
                # A plan holds 20 names, so leave out an operation that needs another one.
                draft.plan["env"] = known
                skipped["limit"] += 1
                continue
            draft.add(step)
    if skipped["write"]:
        draft.notes.append(f"Left out {skipped['write']} operations that can change data. Add --writes to include them.")
    if skipped["limit"]:
        draft.notes.append(f"Left out {skipped['limit']} more operations. A plan holds 50 steps and 20 variables. Use --match to pick a path.")


def operation_step(spec, schemes, base, path, item, method, operation, draft):
    params = {}
    for param in item.get("parameters", []) + operation.get("parameters", []):
        param = resolve(spec, param)
        params[param.get("in"), param.get("name")] = param
    query, headers, form, body = [], {}, {}, None
    for (place, name), param in params.items():
        schema = param.get("schema", param)
        given = next((s[k] for s in (param, resolve(spec, schema)) for k in ("example", "default") if k in s), None)
        if place == "path":
            # An ID has to exist in the user's sandbox, so a made-up one is no use.
            value = quote(str(given), safe="") if given is not None else draft.variable(name)
            path = path.replace("{%s}" % name, value)
        elif not param.get("required"):
            continue
        elif place == "query":
            query.append((name, runner.text(given if given is not None else sample(spec, schema))))
        elif place == "header" and name.lower() not in runner.RESERVED:
            headers[name] = draft.header(name, str(given if given is not None else sample(spec, schema)))
        elif place == "formData":
            form[name] = given if given is not None else sample(spec, schema)
        elif place == "body":
            body = sample(spec, schema)
    for name in (spec.get("security") if operation.get("security") is None else operation["security"]) or []:
        for key in name:
            scheme = resolve(spec, schemes.get(key, {}))
            kind, place = scheme.get("type"), scheme.get("in")
            if kind == "apiKey" and place == "header":
                headers[scheme["name"]] = draft.variable(scheme["name"])
            elif kind == "apiKey" and place == "query":
                query.append((scheme["name"], draft.variable(scheme["name"])))
            elif kind == "basic" or scheme.get("scheme", "").lower() == "basic":
                headers["Authorization"] = "Basic " + draft.variable("BASIC_CREDENTIALS")
                draft.notes.append("BASIC_CREDENTIALS is the Base64 form of user:password.")
            elif kind in ("http", "oauth2", "openIdConnect"):
                headers["Authorization"] = "Bearer " + draft.variable("API_TOKEN")
        break  # The list holds alternatives. One is enough.
    request = resolve(spec, operation.get("requestBody", {})).get("content")
    for pattern in ("json", "x-www-form-urlencoded"):
        content = media(request, pattern)
        if content and body is None and not form:
            examples = [resolve(spec, e).get("value") for e in (content.get("examples") or {}).values()]
            value = content.get("example", examples[0] if examples else sample(spec, content.get("schema", {})))
            body, form = (value, form) if pattern == "json" else (body, value if isinstance(value, dict) else {})
    full = quote(base + path, safe="/%:@!$&'()*+,;=~-._{}")
    step = {"name": str(operation.get("summary") or operation.get("operationId") or f"{method.title()} {path}")[:120],
            "method": method, "path": full + ("?" + draft.query(query) if query else "")}
    responses = {str(k): v for k, v in operation.get("responses", {}).items()}
    status = next((k for k in sorted(responses) if re.fullmatch(r"2\d\d", k)), "200")
    step["status"] = int(status)
    if headers:
        step["headers"] = headers
    if form:
        step["form"] = {k: runner.text(v) if isinstance(v, (dict, list)) else v for k, v in draft.hide(form).items() if v is not None}
    elif body is not None:
        step["json"] = draft.hide(body)
    response = resolve(spec, responses.get(status, {}))
    content = media(response.get("content"), "json") or {"schema": response.get("schema", {})}
    types = checks(spec, content.get("schema", {})) if method != "HEAD" else {}
    if types:
        step["types"] = types
    return step


def draft(text, title=None, writes=False, match=""):
    """Return (plan, notes) for OpenAPI JSON or cURL commands. Sends nothing."""
    try:
        spec = json.loads(text)
    except ValueError:
        spec = None
    result = Draft(title or "Drafted API checks")
    if isinstance(spec, dict):
        result.plan["title"] = title or str(spec.get("info", {}).get("title") or result.plan["title"])[:120]
        from_openapi(spec, result, writes, match)
    elif re.search(r"(?m)^\s*(?:openapi|swagger)\s*:", text):
        raise ValueError("This looks like YAML. Save the OpenAPI document as JSON and try again")
    else:
        from_curl(text, result)
    if not result.plan["steps"]:
        raise ValueError("Found no requests to draft. Give an OpenAPI JSON file or cURL commands")
    validate(result.plan)
    return result.plan, list(dict.fromkeys(result.notes))


def main():
    cli = argparse.ArgumentParser(description="Draft a plan from OpenAPI JSON or cURL commands. Nothing is sent.")
    cli.add_argument("source", help="OpenAPI JSON file or a text file of cURL commands, or - to read standard input")
    cli.add_argument("output", type=Path, help="New plan JSON (never overwritten)")
    cli.add_argument("--title", help="Plan title")
    cli.add_argument("--writes", action="store_true", help="Include OpenAPI operations that can change data")
    cli.add_argument("--match", default="", metavar="TEXT", help="Only OpenAPI paths that contain this text")
    args = cli.parse_args()
    try:
        text = sys.stdin.read() if args.source == "-" else Path(args.source).read_text(encoding="utf-8-sig")
        plan, notes = draft(text, args.title, args.writes, args.match)
        with args.output.open("x", encoding="utf8") as file:
            file.write(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    except (ValueError, OSError, RecursionError) as exc:
        cli.error(str(exc))
    count = len(plan["steps"])
    risky = [str(i) for i, s in enumerate(plan["steps"], 1) if s["method"] not in READS]
    print(f"Drafted {count} step{'' if count == 1 else 's'} for {plan['origin']} in {args.output}. Nothing was sent.")
    for note in notes + ([f"Steps that can change data: {', '.join(risky)}."] if risky else []) + (
            [f"Fill in after building: {', '.join(plan['env'])}."] if plan["env"] else []):
        print("- " + note)


if __name__ == "__main__":
    main()
