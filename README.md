# Academic Lite MCP

[简体中文](https://github.com/senyamiku1101/academic-lite-mcp/blob/main/README.zh-CN.md) · [Changelog](https://github.com/senyamiku1101/academic-lite-mcp/blob/main/CHANGELOG.md) · [Report a bug](https://github.com/senyamiku1101/academic-lite-mcp/issues)

Find papers across **OpenAlex** and **Semantic Scholar** from a single MCP client. Academic Lite merges duplicate DOIs while keeping each catalog’s citation count separate. Search results omit abstracts by default; retrieve them only for papers you want to read.

The server runs locally over stdio. Its six tools are read-only. It does not open an HTTP port, download PDFs, or read your reference manager. Tool descriptions and diagnostic messages are in Chinese.

## Quick start

Use [uv](https://docs.astral.sh/uv/) and Python 3.11 or later. Once version 0.2.0 is on [PyPI](https://pypi.org/project/academic-lite-mcp/), check that it launches:

```sh
uvx academic-lite-mcp@0.2.0 --version
```

For a source checkout, including before the first release, use `uvx --from . academic-lite-mcp --version` in the project root instead. The first run may download dependencies.

Choose **local command / stdio** in your MCP client. Set the command to `uvx` and the single argument to `academic-lite-mcp@0.2.0`. For clients that accept an `mcpServers` object:

```json
{
  "mcpServers": {
    "academic-lite": {
      "command": "uvx",
      "args": ["academic-lite-mcp@0.2.0"]
    }
  }
}
```

Do not include `--version` in the client configuration. A command started without it waits for MCP input and does not print a banner. To run a local checkout or wheel, replace the arguments with `["--from", "/absolute/path/to/project-or-wheel", "academic-lite-mcp"]`. No `PYTHONPATH` is needed.

### Credentials and privacy

Set `OPENALEX_API_KEY` and `SEMANTIC_SCHOLAR_API_KEY` in the client’s environment settings, not in the arguments or prompts. Each key is sent only to its provider. Anonymous access depends on provider policy and may be rate-limited. See [OpenAlex](https://openalex.org/settings/api) and [Semantic Scholar](https://www.semanticscholar.org/product/api).

Queries and IDs leave your machine. `auto` can forward a lookup to the second provider; use `openalex` or `semantic` to restrict a request. The server caches up to 64 small responses in memory for five minutes and does not persist them to disk.

## Try it

> Search both catalogs for information retrieval papers from 2021–2024. Show five results without abstracts. For the first paper with a DOI, get its abstract and compare the two citation counts.

The first tool call could be:

```json
{"query":"information retrieval","year":"2021-2024","source":"both","limit":5}
```

| Tool | Example arguments | Result |
| --- | --- | --- |
| `search_papers` | `{"query":"graph learning","source":"both"}` | Ranked papers, deduplicated by DOI |
| `get_paper` | `{"id":"10.1145/3065386","source":"both"}` | Metadata and available abstract |
| `get_citations` | `{"id":"W2919115771","direction":"references"}` | Works cited by this paper; the default `citations` reverses the direction |
| `get_related` | `{"id":"W2919115771","limit":3}` | Related works or recommendations |
| `get_author` | `{"query":"A5108093963","papers":2}` | Author metrics and optionally 0–5 papers. Names return only the first match per catalog; verify identity by ID |
| `analyze_trends` | `{"query":"information retrieval","year":"2020-2024","group_by":"year"}` | OpenAlex counts by `year`, `venue`, `country` or `institution` |

### Reading the results

- `source` defaults to `auto`: native IDs select their own provider; otherwise OpenAlex is tried first, followed by Semantic Scholar on failure or no results. `both` queries both concurrently. Use a DOI or DOI URL for cross-catalog paper lookup. Other inputs include OpenAlex W IDs, 40-character Semantic Scholar IDs, `ArXiv:1706.03762` and `PMID:` identifiers.
- `limit` defaults to 5 (1–20). `year` accepts `YYYY` or an inclusive `YYYY-YYYY` range. Trends list the latest years first, other groups by descending count. Countries and institutions can overlap; do not sum their counts.
- Paper lists default to `compact`; `get_paper` defaults to `standard`. `standard` and `full` include up to 20/100 authors and 1,600/6,000 abstract characters, respectively. `full` adds selected fields, **not** full text. Check `truncated` and `omitted_authors` for omissions.
- `sort` supports `relevance`, `citations` and `date`. Results alternate by catalog rank before merging. Citation sorting uses the larger reported count, not the sum. Semantic Scholar date and citation sorting reranks at most 50 relevance hits, not its whole index.
- Each success is one compact JSON text block (`content[0].text`). Check `sources` and `warnings` when only one catalog answers. An empty list is not the same as an MCP error. For HTTP 429, wait or use your own provider quota.

## Development and updates

From the repository root:

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv build --no-sources
uv run --locked python scripts/check_dist.py
```

Tests use fixtures, not research API keys. The distribution check runs the built wheel outside the checkout and verifies MCP initialization, tool discovery and invalid input handling. For a pinned release, change the version in the client and restart the server. `academic-lite-mcp@latest` requests the latest release at startup.

## License

Copyright © 2026 Zhang Yuhan. [MIT License](https://github.com/senyamiku1101/academic-lite-mcp/blob/main/LICENSE). The license covers this software, not third-party publications or data. This project is independent of both catalog providers.
