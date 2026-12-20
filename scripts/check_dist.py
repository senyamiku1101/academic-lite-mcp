"""Check local artifacts without publishing, installing globally or making paper queries."""
import asyncio
import configparser
import os
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
NAME, VERSION = PROJECT["name"], PROJECT["version"]
STEM = f"{NAME.replace('-', '_')}-{VERSION}"
TOOLS = {"search_papers", "get_paper", "get_citations", "get_related", "get_author", "analyze_trends"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_metadata(data):
    metadata = BytesParser().parsebytes(data)
    require(metadata["Name"] == NAME and metadata["Version"] == VERSION, "Bad package identity")
    require(metadata["Author"] == "Zhang Yuhan", "Missing or incorrect author")
    require(metadata["License-Expression"] == "MIT", "Missing MIT license expression")
    require(metadata.get_all("License-File") == ["LICENSE"], "Missing license file declaration")
    urls = {f"{k}, {v}" for k, v in PROJECT["urls"].items()}
    require(set(metadata.get_all("Project-URL", [])) == urls, "Missing project URLs")
    require(any(d.startswith("mcp") for d in metadata.get_all("Requires-Dist", [])), "Missing MCP dependency")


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
        expected.add(f"{info}/licenses/LICENSE")
        require(files == expected, f"Unexpected or missing wheel files: {files ^ expected}")
        check_metadata(archive.read(f"{info}/METADATA"))
        require(archive.read(f"{info}/licenses/LICENSE") == (ROOT / "LICENSE").read_bytes(), "Stale MIT text")
        entry = configparser.ConfigParser()
        entry.read_string(archive.read(f"{info}/entry_points.txt").decode())
        require(entry["console_scripts"][NAME] == PROJECT["scripts"][NAME], "Wrong console script")
        for module in modules:
            require(archive.read(module) == (ROOT / module).read_bytes(), f"Stale module: {module}")
    with tarfile.open(source, "r:gz") as archive:
        files = {p.name for p in archive if not p.isdir()}
        expected = modules | {"PKG-INFO", "README.md", "pyproject.toml", "CHANGELOG.md", "scripts/check_dist.py"}
        expected |= {"LICENSE", "README.zh-CN.md"}
        expected |= {p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("*.py")}
        expected = {f"{STEM}/{path}" for path in expected}
        require(files == expected, f"Unexpected or missing sdist files: {files ^ expected}")
        check_metadata(archive.extractfile(f"{STEM}/PKG-INFO").read())
        for path in ("LICENSE", "README.md", "README.zh-CN.md"):
            data = archive.extractfile(f"{STEM}/{path}").read()
            require(data == (ROOT / path).read_bytes(), f"Stale sdist file: {path}")
    print(f"Verified {wheel.name} and {source.name}", flush=True)
    return wheel


async def check_stdio(wheel):
    # Avoid loading the checkout. Use the actual MCP client so it keeps stdin open
    # until each response arrives, rather than sending EOF with work outstanding.
    args = ["--no-config", "--isolated", "--from", str(wheel), NAME]
    omitted = {"PYTHONPATH", "PYTHONHOME", "OPENALEX_API_KEY", "SEMANTIC_SCHOLAR_API_KEY", "VIRTUAL_ENV",
               "UV_PUBLISH_TOKEN", "UV_PUBLISH_PASSWORD", "PYPI_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"}
    env = {k: v for k, v in os.environ.items() if k.upper() not in omitted}
    with tempfile.TemporaryDirectory(prefix="academic-lite-test-") as cwd:
        cli = subprocess.run(["uvx", *args, "--version"], cwd=cwd, env=env, check=True,
                             stdout=subprocess.PIPE, text=True, timeout=90)
        require(cli.stdout.strip() == f"{NAME} {VERSION}", "Unexpected CLI version")
        params = StdioServerParameters(command="uvx", args=args, cwd=cwd, env=env)
        async with asyncio.timeout(90), stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as client:
                hello = await client.initialize()
                require(hello.serverInfo.version == VERSION, "MCP version mismatch")
                listing = (await client.list_tools()).tools
                require(len(listing) == len(TOOLS) and {t.name for t in listing} == TOOLS, "Tool list mismatch")
                invalid = await client.call_tool("search_papers", {"query": "test", "limit": 0})
                require(invalid.isError, "The package accepted invalid arguments")
    print(f"uvx: {NAME} {VERSION}, {len(listing)} tools; stdio OK")


if __name__ == "__main__":
    asyncio.run(check_stdio(check_artifacts()))
