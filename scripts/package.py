"""Refresh the bundled skill, plugin and demo from the same reviewed sources."""
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build import build

root = Path(__file__).resolve().parents[1]
plugin = root / "plugins/api-rehearsal"
out = root / "downloads"
out.mkdir(exist_ok=True)
sources = ["SKILL.md", "example.json", "scripts/build.py", "scripts/draft.py", "scripts/runner.py"]
for name in sources:
    dest = plugin / "skills/api-rehearsal" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / name, dest)


def pack(name, files):
    with ZipFile(out / name, "w") as archive:
        for target, source in files:
            archive.writestr(ZipInfo(target), source.read_bytes(), compress_type=ZIP_DEFLATED)


pack("api-rehearsal.zip", [("api-rehearsal/" + s, root / s) for s in sources])
plugin_files = ["plugin.json", "mcp.json", "assets/icon.png"] + ["skills/api-rehearsal/" + s for s in sources]
pack("api-rehearsal-plugin.zip", [(s, plugin / s) for s in plugin_files])
with tempfile.TemporaryDirectory() as temp:
    kit = Path(temp) / "inventory-demo.zip"
    build(json.loads((root / "example.json").read_text()), kit)
    shutil.copyfile(kit, out / kit.name)
