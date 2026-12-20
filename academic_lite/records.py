"""Normalize the two catalogs without equating their citation counts."""
import re
from itertools import zip_longest
from urllib.parse import unquote

from .http import LookupFailure


def clean(row):
    return {key: value for key, value in row.items() if value not in (None, "", [], {})}


def doi_text(value):
    value = (value or "").strip()
    if re.match(r"https?://(?:dx[.])?doi[.]org/", value, re.I):
        value = unquote(value.split("/", 3)[-1])
    return re.sub(r"^doi:", "", value, flags=re.I).strip()


def paper_key(value):
    value = doi_text(value)
    if re.fullmatch(r"10[.]\d{4,9}/\S+", value) and not {".", ".."}.intersection(value.split("/")):
        return None, value
    short = re.sub(r"^https?://(?:api[.])?openalex[.]org/(?:works/)?", "", value, flags=re.I)
    if re.fullmatch(r"[wW][0-9]+", short):
        return "openalex", short.upper()
    if re.fullmatch(r"[a-f0-9]{40}|arxiv:\d{4}[.]\d{4,5}(?:v\d+)?|pmid:\d+", value, re.I):
        return "semantic", value
    raise LookupFailure("请输入 DOI、OpenAlex W 编号、Semantic 论文 ID、ArXiv:编号或 PMID:编号。")


def abstract_text(index):
    words = [(pos, word) for word, positions in (index or {}).items() for pos in positions]
    return " ".join(word for _, word in sorted(words))


def normalize(source, raw):
    if source == "openalex":
        location = raw.get("primary_location") or {}
        ident = (raw.get("id") or "").rsplit("/", 1)[-1]
        authors = [(a.get("author") or {}).get("display_name") for a in raw.get("authorships") or []]
        doi = doi_text(raw.get("doi"))
        count = raw.get("cited_by_count")
        fields = dict(venue=(location.get("source") or {}).get("display_name"),
                      year=raw.get("publication_year"), date=raw.get("publication_date"),
                      abstract=abstract_text(raw.get("abstract_inverted_index")),
                      url=location.get("landing_page_url") or raw.get("id"),
                      open_url=(raw.get("open_access") or {}).get("oa_url"),
                      references=raw.get("referenced_works_count"), language=raw.get("language"),
                      type=raw.get("type"))
    else:
        ident = raw.get("paperId")
        authors = [a.get("name") for a in raw.get("authors") or []]
        doi = doi_text((raw.get("externalIds") or {}).get("DOI"))
        count = raw.get("citationCount")
        fields = dict(venue=raw.get("venue"), year=raw.get("year"), date=raw.get("publicationDate"),
                      abstract=raw.get("abstract"), url=raw.get("url"),
                      open_url=(raw.get("openAccessPdf") or {}).get("url"),
                      references=raw.get("referenceCount"), type=raw.get("publicationTypes"))
    return clean(dict(title=raw.get("title"), doi=doi, ids=clean({source: ident}),
                      citations=clean({source: count}), authors=[a for a in authors if a], **fields))


def merge(batches, sort="relevance"):
    # Round-robin by provider rank. A shared title alone is not proof of identity.
    rows = {}
    for pair in zip_longest(*batches):
        for row in pair:
            if not row:
                continue
            key = row.get("doi", "").casefold() or tuple(row.get("ids", {}).items()) or len(rows)
            if key not in rows:
                rows[key] = row.copy()
                continue
            previous = rows[key]
            for field, value in row.items():
                if field in ("ids", "citations"):
                    previous[field] = {**value, **previous.get(field, {})}
                else:
                    previous.setdefault(field, value)
    result = list(rows.values())
    if sort == "citations":
        result.sort(key=lambda r: max(r.get("citations", {}).values(), default=-1), reverse=True)
    elif sort == "date":
        result.sort(key=lambda r: r.get("date") or str(r.get("year") or ""), reverse=True)
    return result


def render(row, mode):
    authors = row.get("authors", [])
    if mode == "compact":
        fields = {k: row[k] for k in ("title", "year", "venue", "doi", "citations") if k in row}
        if authors:
            fields["first_author"] = authors[0]
        if not row.get("doi") or not row.get("citations"):
            fields["ids"] = row.get("ids", {})
    else:
        fields = row.copy()
        if mode == "standard":
            for k in ("type", "references", "open_url", "language"):
                fields.pop(k, None)
        cap = 20 if mode == "standard" else 100
        if len(authors) > cap:
            fields.update(authors=authors[:cap], omitted_authors=len(authors) - cap)
    for k, cap in (("title", 500), ("venue", 180), ("abstract", 1600 if mode == "standard" else 6000)):
        if len(fields.get(k, "")) > cap:
            fields[k] = fields[k][:cap] + "…"
            fields.setdefault("truncated", []).append(k)
    return fields
