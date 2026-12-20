"""Check local artifacts without publishing, installing globally or making paper queries."""
import configparser
import json
import os
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
NAME, VERSION = PROJECT["name"], PROJECT["version"]
STEM = f"{NAME.replace('-', '_')}-{VERSION}"
TOOLS = {"search_papers", "get_paper", "get_citations", "get_related", "get_author", "analyze_trends"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_artifacts():
    dist = ROOT / "dist"
    wheel = dist / f"{STEM}-py3-none-any.whl"
    source = dist / f"{STEM}.tar.gz"
    found = set(dist.glob("*.whl")) | set(dist.glob("*.tar.gz"))
    require(found == {wheel, source}, "Expected only the current wheel and sdist in dist/")
    modules = {str(p.relative_to(ROOT).as_posix()) for p in (ROOT / "academic_lite").glob("*.py")}
    info = f"{STEM}.dist-info"
    with zipfile.ZipFile(wheel) as archive:
        files = {p for p in archive.namelist() if not p.endswith("/")}
        expected = modules | {f"{info}/{n}" for n in ("WHEEL", "RECORD", "METADATA", "entry_points.txt")}
        require(files == expected, f"Unexpected or missing wheel files: {files ^ expected}")
        metadata = BytesParser().parsebytes(archive.read(f"{info}/METADATA"))
        require(metadata["Name"] == NAME and metadata["Version"] == VERSION, "Bad wheel identity")
        require(any(d.startswith("mcp") for d in metadata.get_all("Requires-Dist", [])), "Missing MCP dependency")
        entry = configparser.ConfigParser()
        entry.read_string(archive.read(f"{info}/entry_points.txt").decode())
        require(entry["console_scripts"][NAME] == PROJECT["scripts"][NAME], "Wrong console script")
        for module in modules:
            require(archive.read(module) == (ROOT / module).read_bytes(), f"Stale module: {module}")
    with tarfile.open(source, "r:gz") as archive:
        files = {p.name for p in archive if not p.isdir()}
        expected = modules | {"PKG-INFO", "README.md", "pyproject.toml", "CHANGELOG.md", "scripts/check_dist.py"}
        expected |= {p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("*.py")}
        expected = {f"{STEM}/{path}" for path in expected}
        require(files == expected, f"Unexpected or missing sdist files: {files ^ expected}")
    print(f"Verified {wheel.name} and {source.name}", flush=True)
    return wheel


def check_stdio(wheel):
    # Replay a bounded offline exchange; file streams work without an async pipe broker.
    args = ["uvx", "--no-config", "--isolated", "--from", str(wheel), NAME]
    omitted = {"PYTHONPATH", "PYTHONHOME", "OPENALEX_API_KEY", "SEMANTIC_SCHOLAR_API_KEY", "VIRTUAL_ENV"}
    env = {k: v for k, v in os.environ.items() if k.upper() not in omitted}
    messages = [
        {"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "academic-lite-check", "version": VERSION},
        }},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list", "params": {}},
        {"id": 3, "method": "tools/call", "params": {
            "name": "search_papers", "arguments": {"query": "test", "limit": 0},
        }},
    ]
    with tempfile.TemporaryDirectory(prefix="academic-lite-test-") as cwd:
        requests = Path(cwd) / "requests.jsonl"
        replies = Path(cwd) / "replies.jsonl"
        requests.write_text("\n".join(json.dumps({"jsonrpc": "2.0", **m}) for m in messages) + "\n",
                            encoding="utf-8")
        with replies.open("wb") as output:
            subprocess.run([*args, "--version"], cwd=cwd, env=env, check=True, stdout=output, timeout=90)
        require(replies.read_text(encoding="utf-8").strip() == f"{NAME} {VERSION}", "Unexpected CLI version")
        with requests.open("rb") as inputs, replies.open("wb") as output:
            subprocess.run(args, cwd=cwd, env=env, check=True, stdin=inputs, stdout=output, timeout=90)
        results = [json.loads(line) for line in replies.read_text(encoding="utf-8").splitlines()]
    require(len(results) == 3 and all(r.get("jsonrpc") == "2.0" for r in results), "Bad JSON-RPC response")
    responses = {r["id"]: r["result"] for r in results}
    require(responses[1]["serverInfo"]["version"] == VERSION, "MCP version mismatch")
    listing = responses[2]["tools"]
    require(len(listing) == len(TOOLS) and {t["name"] for t in listing} == TOOLS, "Tool list mismatch")
    require(responses[3].get("isError"), "The package accepted invalid arguments")
    print(f"uvx: {NAME} {VERSION}, {len(listing)} tools; stdio OK")


if __name__ == "__main__":
    check_stdio(check_artifacts())
