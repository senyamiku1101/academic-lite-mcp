"""Offline provider fixtures and tests over the official MCP client/server pair."""
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from mcp.shared.memory import create_connected_server_and_client_session

from academic_lite.http import Client, LookupFailure, fetch
from academic_lite.records import abstract_text, merge, normalize, paper_key, render
from academic_lite.server import TOOLS, server, service
from academic_lite.service import AcademicLite, bounded, encode

OA_ROW = {
    "id": "https://openalex.org/W12", "doi": "https://doi.org/10.1111/Test",
    "title": "One paper", "publication_year": 2020, "cited_by_count": 0,
    "authorships": [{"author": {"display_name": "Alice"}}],
    "primary_location": {"source": {"display_name": "Journal"}},
    "abstract_inverted_index": {"text": [1], "Example": [0]},
}
S2_ROW = {
    "paperId": "a" * 40, "title": "One paper", "year": 2020, "citationCount": 9,
    "externalIds": {"DOI": "10.1111/test"}, "authors": [{"name": "Alice"}],
    "url": "https://example.org/paper",
}


class FakeClient:
    def __init__(self, replies):
        self.calls = []
        self.replies = replies

    async def get(self, source, path, **params):
        self.calls.append((source, path, params))
        reply = self.replies[(source, path)]
        if isinstance(reply, Exception):
            raise reply
        return reply


class RecordTests(unittest.TestCase):
    def test_id_formats(self):
        for entry in ("10.1111/Ab", "https://doi.org/10.1111%2FAb", "doi: 10.1111/Ab"):
            self.assertEqual(paper_key(entry), (None, "10.1111/Ab"))
        self.assertEqual(paper_key("https://openalex.org/W12"), ("openalex", "W12"))
        for entry in ("a" * 40, "ArXiv:1706.03762", "PMID:123"):
            self.assertEqual(paper_key(entry), ("semantic", entry))
        for entry in ("https://example.com/", "10.1234/../works", "", "Wnotanid"):
            with self.assertRaises(LookupFailure):
                paper_key(entry)

    def test_distinct_records_with_same_title(self):
        a = normalize("openalex", {**OA_ROW, "doi": None})
        b = normalize("semantic", {**S2_ROW, "externalIds": None})
        self.assertEqual(len(merge([[a, a], [b]])), 2)
        self.assertEqual(render(a, "compact")["ids"], {"openalex": "W12"})

    def test_details_and_output_limits(self):
        self.assertEqual(abstract_text({"a": [0, 3], "b": [2]}), "a b a")
        row = normalize("openalex", OA_ROW)
        self.assertEqual(row["abstract"], "Example text")
        row.update(abstract="甲" * 6500, authors=["A"] * 150, language="en")
        compact = render(row, "compact")
        self.assertNotIn("abstract", compact)
        self.assertNotIn("language", render(row, "standard"))
        full = render(row, "full")
        self.assertEqual(full["omitted_authors"], 50)
        self.assertEqual(full["truncated"], ["abstract"])
        result = bounded({}, "papers", [full] * 3, 3)
        self.assertIn("truncated", result)
        self.assertLess(len(encode(result).encode()), 32000)

    @patch.dict(os.environ, OPENALEX_API_KEY="fake_oa", SEMANTIC_SCHOLAR_API_KEY="fake_s2")
    @patch("academic_lite.http.build_opener")
    def test_provider_keys_and_errors(self, opener):
        for src in ("openalex", "semantic"):
            opener.return_value.open.side_effect = HTTPError("fake_oa", 429, "fake_s2", {}, None)
            with self.assertRaisesRegex(LookupFailure, "429") as error:
                fetch(src, "works", {})
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual("fake_oa" in request.full_url, src == "openalex")
            self.assertEqual(request.headers.get("X-api-key"), "fake_s2" if src == "semantic" else None)
            self.assertNotIn("fake_", str(error.exception))


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_merge_with_source_counts(self):
        client = FakeClient({("openalex", "works"): {"results": [OA_ROW]},
                             ("semantic", "graph/v1/paper/search"): {"data": [S2_ROW]}})
        result = await AcademicLite(client).call("search_papers", dict(
            query="test", year="2019-2021", source="both", mode="standard"))
        self.assertEqual(len(result["papers"]), 1)
        row = result["papers"][0]
        self.assertEqual(row["citations"], {"openalex": 0, "semantic": 9})
        self.assertEqual(row["ids"], {"openalex": "W12", "semantic": S2_ROW["paperId"]})
        self.assertEqual(row["abstract"], "Example text")
        self.assertEqual(client.calls[0][2]["filter"], "publication_year:2019-2021")
        self.assertEqual(client.calls[1][2]["year"], "2019-2021")

    async def test_auto_skip_and_fallback(self):
        client = FakeClient({("openalex", "works"): {"results": [OA_ROW]},
                             ("semantic", "graph/v1/paper/search"): {"data": [S2_ROW]}})
        app = AcademicLite(client)
        await app.call("search_papers", {"query": "test"})
        self.assertEqual(len(client.calls), 1)
        client.replies[("openalex", "works")] = {"results": []}
        result = await app.call("search_papers", {"query": "test"})
        self.assertEqual(result["papers"][0]["citations"], {"semantic": 9})
        self.assertEqual(len(client.calls), 3)

    async def test_partial_or_all_failed(self):
        client = FakeClient({("openalex", "works"): {"results": [OA_ROW]},
                             ("semantic", "graph/v1/paper/search"): LookupFailure("HTTP 429")})
        app = AcademicLite(client)
        args = {"query": "test", "source": "both"}
        result = await app.call("search_papers", args)
        self.assertEqual(result["warnings"], {"semantic": "HTTP 429"})
        self.assertEqual(result["sources"], ["openalex"])
        client.replies[("openalex", "works")] = LookupFailure("timeout")
        with self.assertRaisesRegex(LookupFailure, "timeout.*429"):
            await app.call("search_papers", args)

    async def test_sort_scope_and_limit(self):
        client = FakeClient({("semantic", "graph/v1/paper/search"): {"data": [S2_ROW, {
            "title": "Cited", "citationCount": 55, "paperId": "b" * 40}]}})
        result = await AcademicLite(client).call("search_papers", dict(
            query="test", source="semantic", sort="citations", limit=1))
        self.assertIn("50", result["sort_scope"])
        self.assertEqual([p["title"] for p in result["papers"]], ["Cited"])

    async def test_openalex_edges_and_doi_resolution(self):
        client = FakeClient({("openalex", "works/doi:10.1111/Test"): OA_ROW,
                             ("openalex", "works"): {"results": []}})
        app = AcademicLite(client)
        for direction, relation in [("citations", "cites"), ("references", "cited_by")]:
            await app.call("get_citations", dict(id="10.1111/Test", source="openalex", direction=direction))
            self.assertEqual(client.calls[-1][2]["filter"], relation + ":W12")
        await app.call("get_related", {"id": "W12"})
        self.assertEqual(client.calls[-1][2]["filter"], "related_to:W12")

    async def test_semantic_edges_and_restrictions(self):
        key = S2_ROW["paperId"]
        path = "graph/v1/paper/" + key
        for direction, edge in [("citations", "citingPaper"), ("references", "citedPaper")]:
            route = ("semantic", path + "/" + direction)
            client = FakeClient({route: {"data": [{edge: S2_ROW}, {edge: None}]}})
            app = AcademicLite(client)
            result = await app.call("get_citations", dict(id=key, direction=direction))
            self.assertEqual(result["papers"][0]["title"], "One paper")
            client.replies[route] = {"data": None}
            with self.assertRaisesRegex(LookupFailure, "未公开"):
                await app.call("get_citations", dict(id=key, direction=direction))

    async def test_author_and_trends(self):
        client = FakeClient({("openalex", "authors/A23"): {"id": "A23", "summary_stats": {"h_index": 7}},
                             ("openalex", "works"): {"results": [OA_ROW]}})
        app = AcademicLite(client)
        author = (await app.call("get_author", dict(query="A23", papers=1)))["authors"][0]
        self.assertEqual(author["h_index"], 7)
        self.assertEqual(author["papers"][0]["first_author"], "Alice")
        client.replies[("openalex", "works")] = {"group_by": [{"key": "2024", "count": 9}]}
        result = await app.call("analyze_trends", dict(query="test", year="2024"))
        self.assertEqual(result["groups"], [{"group": "2024", "count": 9}])
        self.assertEqual(client.calls[-1][2]["sort"], "key:desc")

    async def test_cache(self):
        with patch("academic_lite.http.fetch", return_value={"results": []}) as fetcher:
            client = Client()
            for query in ("a", "a", "b"):
                await client.get("openalex", "works", search=query)
            self.assertEqual(fetcher.call_count, 2)

    async def test_mcp_session(self):
        client = FakeClient({("openalex", "works/W12"): OA_ROW})
        with patch.object(service.api, "get", client.get):
            async with create_connected_server_and_client_session(server) as session:
                listing = await session.list_tools()
                self.assertEqual(len({tool.name for tool in listing.tools}), 6)
                self.assertEqual(len(listing.tools), len(TOOLS))
                for name, args in [("search_papers", {"query": "a", "limit": 21}),
                                   ("search_papers", {"query": "a", "year": "2023-2019"}),
                                   ("get_paper", {"id": "W12", "source": "both"}),
                                   ("get_paper", {"id": "W12", "extra": True})]:
                    self.assertTrue((await session.call_tool(name, args)).isError)
                self.assertFalse(client.calls)
                reply = await session.call_tool("get_paper", {"id": "W12"})
                self.assertFalse(reply.isError)
                self.assertIsNone(reply.structuredContent)
                self.assertEqual(len(reply.content), 1)
                self.assertEqual(json.loads(reply.content[0].text)["papers"][0]["abstract"], "Example text")
