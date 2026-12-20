"""Provider-specific endpoints and field selections. No raw payload reaches MCP."""
import re
from urllib.parse import quote

from .http import LookupFailure
from .records import clean, normalize, render

OA = "openalex"
S2 = "semantic"
OA_FIELDS = "id,doi,title,publication_year,publication_date,authorships,primary_location,cited_by_count"
S2_FIELDS = "title,externalIds,year,publicationDate,authors,venue,citationCount"
GROUPS = {"year": "publication_year", "venue": "primary_location.source.id",
          "institution": "authorships.institutions.id", "country": "authorships.countries"}


def records(payload, key):
    rows = payload.get(key)
    if not isinstance(rows, list):
        raise LookupFailure("上游缺少结果列表。")
    return rows


def year_filter(year):
    if not year:
        return {}
    if not re.fullmatch(r"[0-9]{4}(-[0-9]{4})?", year) or year[:4] > year[-4:]:
        raise LookupFailure("年份格式为 YYYY 或 YYYY-YYYY，起始年不能大于结束年。")
    return {"filter": "publication_year:" + year}


def fields(source, mode):
    if source == OA:
        selection = OA_FIELDS
        if mode != "compact":
            selection += ",abstract_inverted_index"
        if mode == "full":
            selection += ",type,language,open_access,referenced_works_count"
        return {"select": selection}
    selection = S2_FIELDS
    if mode != "compact":
        selection += ",abstract,url"
    if mode == "full":
        selection += ",openAccessPdf,referenceCount,publicationTypes"
    return {"fields": selection}


class Catalogs:
    def __init__(self, client):
        self.get = client.get

    async def search(self, source, query, year, sort, limit, mode):
        params = fields(source, mode)
        if source == OA:
            params.update(search=query, per_page=limit, **year_filter(year))
            if sort != "relevance":
                params["sort"] = "cited_by_count:desc" if sort == "citations" else "publication_date:desc"
            data = records(await self.get(OA, "works", **params), "results")
        else:
            # The bulk endpoint always downloads up to 1,000 records, even for limit=1.
            params.update(query=query, limit=limit if sort == "relevance" else 50)
            if year:
                params["year"] = year
            data = records(await self.get(S2, "graph/v1/paper/search", **params), "data")
        return [normalize(source, row) for row in data]

    async def paper(self, source, key, mode):
        ident = quote(key, safe=":/")
        if source == OA:
            ident = "doi:" + ident if key.startswith("10.") else ident
            path = "works/" + ident
        else:
            ident = "DOI:" + ident if key.startswith("10.") else ident
            path = "graph/v1/paper/" + ident
        row = normalize(source, await self.get(source, path, **fields(source, mode)))
        if not row.get("ids"):
            raise LookupFailure("上游未返回论文标识。")
        return [row]

    async def graph(self, source, key, direction, limit, mode):
        params = fields(source, mode)
        if source == OA:
            if not key.startswith("W"):
                key = (await self.paper(source, key, "compact"))[0]["ids"][OA]
            relation = {"citations": "cites", "references": "cited_by", "related": "related_to"}[direction]
            payload = await self.get(OA, "works", filter=f"{relation}:{key}", per_page=limit, **params)
            data = records(payload, "results")
        elif direction == "related":
            if not re.fullmatch("[a-f0-9]{40}", key, re.I):
                key = (await self.paper(source, key, "compact"))[0]["ids"][S2]
            path = "recommendations/v1/papers/forpaper/" + quote(key, safe="")
            data = records(await self.get(S2, path, limit=limit, **params), "recommendedPapers")
        else:
            ident = quote("DOI:" + key if key.startswith("10.") else key, safe=":/")
            path = f"graph/v1/paper/{ident}/{direction}"
            edge = "citingPaper" if direction == "citations" else "citedPaper"
            payload = await self.get(S2, path, limit=limit, **params)
            if "data" in payload and payload["data"] is None:
                raise LookupFailure("上游未公开这组引用关系，可能受出版方限制。")
            edges = records(payload, "data")
            data = [item[edge] for item in edges if item.get(edge)]
        return [normalize(source, row) for row in data if row]

    async def author(self, source, query, by_id, limit):
        if source == OA:
            selection = "id,display_name,orcid,summary_stats,cited_by_count,works_count"
            if by_id:
                raw = await self.get(OA, "authors/" + query.upper(), select=selection)
            else:
                hits = await self.get(OA, "authors", search=query, per_page=1, select=selection)
                if not records(hits, "results"):
                    return []
                raw = hits["results"][0]
            ident = raw["id"].rsplit("/", 1)[-1]
            author = dict(name=raw.get("display_name"), orcid=raw.get("orcid"),
                          h_index=(raw.get("summary_stats") or {}).get("h_index"),
                          citations=raw.get("cited_by_count"), works=raw.get("works_count"))
        else:
            selection = "name,hIndex,citationCount,paperCount,url,affiliations"
            if by_id:
                raw = await self.get(S2, "graph/v1/author/" + query, fields=selection)
            else:
                hits = await self.get(S2, "graph/v1/author/search", query=query, limit=1, fields=selection)
                if not records(hits, "data"):
                    return []
                raw = hits["data"][0]
            ident = raw["authorId"]
            author = dict(name=raw.get("name"), url=raw.get("url"), affiliations=raw.get("affiliations"),
                          h_index=raw.get("hIndex"), citations=raw.get("citationCount"), works=raw.get("paperCount"))
        author.update(source=source, id=ident)
        if limit:
            try:
                if source == OA:
                    hits = await self.get(OA, "works", filter="authorships.author.id:" + ident,
                                          per_page=limit, sort="publication_date:desc", select=OA_FIELDS)
                    papers = records(hits, "results")
                else:
                    hits = await self.get(S2, f"graph/v1/author/{ident}/papers", limit=limit, fields=S2_FIELDS)
                    papers = records(hits, "data")
                author["papers"] = [render(normalize(source, p), "compact") for p in papers[:limit]]
            except LookupFailure as exc:
                author["papers_error"] = str(exc)
        return [clean(author)]

    async def trends(self, query, year, group_by, limit):
        sort = "key:desc" if group_by == "year" else "count:desc"
        payload = await self.get(OA, "works", search=query, per_page=limit, sort=sort,
                                 group_by=GROUPS[group_by], **year_filter(year))
        groups = records(payload, "group_by")
        return [{"group": g.get("key_display_name") or g["key"], "count": g["count"]} for g in groups[:limit]]
