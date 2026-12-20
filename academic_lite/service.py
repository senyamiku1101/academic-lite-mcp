"""Source selection, graceful degradation and result budgets."""
import asyncio
import json
import re

from .catalogs import Catalogs, OA, S2, year_filter
from .http import Client, LookupFailure
from .records import merge, paper_key, render


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def bounded(result, field, rows, limit):
    result[field] = []
    for row in rows[:limit]:
        result[field].append(row)
        if len(encode(result).encode("utf-8")) > 30_000:
            result[field].pop()
            result["truncated"] = "输出达到大小上限，请缩小范围或改用 compact。"
            if not result[field]:
                raise LookupFailure(result["truncated"])
            break
    return result


async def collect(source, owner, lookup):
    if owner and source not in (owner, "auto"):
        raise LookupFailure(f"这个 ID 仅适用于 {owner}；跨库查论文请用 DOI，查作者请用姓名。")
    errors = {}

    async def attempt(provider):
        try:
            return await lookup(provider)
        except LookupFailure as exc:
            errors[provider] = str(exc)
        except (KeyError, ValueError, TypeError, AttributeError):
            errors[provider] = "上游数据格式异常。"
        return None

    if source == "both":
        providers = [OA, S2]
        batches = await asyncio.gather(*(attempt(p) for p in providers))
    elif source == "auto" and not owner:
        providers = [OA]
        batches = [await attempt(OA)]
        if not batches[0]:
            providers.append(S2)
            batches.append(await attempt(S2))
    else:
        providers = [owner or source]
        batches = [await attempt(providers[0])]
    successful = {p: rows for p, rows in zip(providers, batches) if rows is not None}
    if not successful:
        raise LookupFailure("; ".join(f"{p}: {errors[p]}" for p in providers))
    result = {"sources": list(successful)}
    if errors:
        result["warnings"] = errors
    return result, list(successful.values())


class AcademicLite:
    def __init__(self, client=None):
        self.api = Catalogs(client or Client())

    async def call(self, name, args):
        source = args.get("source", "auto")
        limit = int(args.get("limit", 5))
        mode = args.get("mode", "standard" if name == "get_paper" else "compact")
        sort = args.get("sort", "relevance")
        year = args.get("year", "").strip()
        query = args.get("query", "").strip()
        if "query" in args and not query:
            raise LookupFailure("检索词不能为空。")
        year_filter(year)
        if name == "analyze_trends":
            group = args.get("group_by", "year")
            groups = await self.api.trends(query, year, group, limit)
            return {"source": OA, "group_by": group, "groups": groups}
        if name == "get_author":
            owner = OA if re.fullmatch("[Aa][0-9]+", query) else S2 if query.isascii() and query.isdigit() else None
            result, batches = await collect(source, owner, lambda p: self.api.author(
                p, query, owner is not None, int(args.get("papers", 0))))
            result["authors"] = [row for batch in batches for row in batch]
            if not owner and result["authors"]:
                result["note"] = "按姓名仅返回各库首位候选，请核对身份后使用 ID。"
            return result

        if name == "search_papers":
            result, batches = await collect(source, None, lambda p: self.api.search(
                p, query, year, sort, limit, mode))
            if sort != "relevance" and S2 in result["sources"]:
                result["sort_scope"] = "Semantic Scholar 仅重排相关性前 50 条，非全库排序。"
        elif name in ("get_paper", "get_citations", "get_related"):
            owner, key = paper_key(args["id"])
            if name == "get_paper":
                result, batches = await collect(source, owner, lambda p: self.api.paper(p, key, mode))
            else:
                direction = "related" if name == "get_related" else args.get("direction", "citations")
                result, batches = await collect(source, owner, lambda p: self.api.graph(
                    p, key, direction, limit, mode))
                result["direction"] = direction
        else:
            raise LookupFailure("未知工具。")
        rows = [render(row, mode) for row in merge(batches, sort)]
        return bounded(result, "papers", rows, limit)
