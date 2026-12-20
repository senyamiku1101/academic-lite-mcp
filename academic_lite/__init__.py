"""Academic Lite: a read-only academic search MCP server."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def _version() -> str:
    # A source checkout can run with python -m even without installation.
    project = Path(__file__).resolve().parent.parent / "pyproject.toml"
    if project.is_file() and (project.parent / "academic_lite" / "__init__.py").is_file():
        import tomllib

        metadata = tomllib.loads(project.read_text(encoding="utf-8")).get("project", {})
        if metadata.get("name") == "academic-lite-mcp":
            return metadata["version"]
    try:
        return version("academic-lite-mcp")
    except PackageNotFoundError:
        return "0+unknown"


__version__ = _version()
