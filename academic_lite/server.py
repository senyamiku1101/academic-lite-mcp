"""Short, explicit schemas and a single minified text block per result."""
from mcp import types
from mcp.server.lowlevel import Server

from . import __version__
from .catalogs import GROUPS
from .http import LookupFailure
from .service import AcademicLite, encode

server = Server("academic-lite", version=__version__)
service = AcademicLite()


def choice(*values, description=None):
    schema = {"type": "string", "enum": list(values), "default": values[0]}
    if description:
        schema["description"] = description
    return schema


def tool(name, description, required, **properties):
    return types.Tool(name=name, description=description, inputSchema={
        "type": "object", "properties": properties, "required": [required], "additionalProperties": False,
    })


query = {"type": "string", "minLength": 1, "maxLength": 500}
paper_id = {**query, "description": "DOI、W 编号、Semantic ID、ArXiv:… 或 PMID:…；双源用 DOI"}
year = {"type": "string", "pattern": "^[0-9]{4}(-[0-9]{4})?$", "description": "YYYY 或 YYYY-YYYY"}
source = choice("auto", "openalex", "semantic", "both",
                description="auto 按 ID 选库，否则优先 OpenAlex，失败或空结果才回退；both 同查两库。")
limit = {"type": "integer", "minimum": 1, "maximum": 20, "default": 5}
mode = choice("compact", "standard", "full", description="精简 / 含可用摘要 / 扩展元数据，非全文。")
listing = dict(source=source, limit=limit, mode=mode)

TOOLS = [
    tool("search_papers", "按关键词检索论文；both 按 DOI 合并，默认精简。", "query",
         query=query, year=year, **listing,
         sort=choice("relevance", "citations", "date", description="Semantic 仅重排相关性前 50 条。")),
    tool("get_paper", "按 ID 获取论文详情和可用摘要。", "id", id=paper_id, source=source,
         mode={**mode, "default": "standard"}),
    tool("get_citations", "查施引文献 citations 或参考文献 references。", "id",
         id=paper_id, direction=choice("citations", "references"), **listing),
    tool("get_related", "按论文 ID 推荐相似研究。", "id", id=paper_id, **listing),
    tool("get_author", "查作者 ID 或姓名的 h 指数；姓名仅取各库首位候选，papers 指附带论文数。", "query",
         query=query, source=source, papers={**limit, "minimum": 0, "maximum": 5, "default": 0}),
    tool("analyze_trends", "按年份、期刊、机构或国家统计 OpenAlex 发文量。", "query",
         query=query, year=year, group_by=choice(*GROUPS), limit=limit),
]


@server.list_tools()
async def list_tools():
    return TOOLS


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    try:
        output = encode(await service.call(name, arguments))
        if len(output.encode("utf-8")) > 32_000:
            raise LookupFailure("结果过大，请减少返回条数。")
    except LookupFailure as exc:
        return types.CallToolResult(isError=True, content=[types.TextContent(type="text", text=str(exc))])
    except Exception:
        # SDK otherwise sends exception text (possibly a request URL) back over stdio.
        return types.CallToolResult(isError=True, content=[types.TextContent(
            type="text", text="请求处理失败，请检查输入或更换数据源。")])
    return [types.TextContent(type="text", text=output)]
