import json
import tomllib
import unittest
from pathlib import Path

from academic_lite import __version__
from academic_lite.server import TOOLS, server

ROOT = Path(__file__).resolve().parents[1]


class PackagingTests(unittest.TestCase):
    def test_versions_and_dependencies(self):
        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual(metadata["version"], __version__)
        self.assertEqual(server.version, __version__)
        self.assertEqual(metadata["scripts"]["academic-lite-mcp"], "academic_lite.__main__:main")
        if (ROOT / "package.json").exists():
            legacy = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
            self.assertEqual(legacy["version"], __version__)
        if (ROOT / "requirements.txt").exists():
            requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(metadata["dependencies"], requirements)

    def test_public_tool_contract(self):
        required = {
            "search_papers": "query", "analyze_trends": "query", "get_author": "query",
            "get_paper": "id", "get_citations": "id", "get_related": "id",
        }
        self.assertEqual(len(TOOLS), len(required))
        self.assertEqual({t.name: t.inputSchema["required"] for t in TOOLS},
                         {name: [key] for name, key in required.items()})
        for tool in TOOLS:
            schema = tool.inputSchema
            self.assertFalse(schema["additionalProperties"])
            self.assertFalse(any("key" in arg for arg in schema["properties"]))
