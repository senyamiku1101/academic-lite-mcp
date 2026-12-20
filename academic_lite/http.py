"""Small read-only API client. Only fixed HTTPS hosts can receive credentials."""
import asyncio
import json
import os
import time
from collections import OrderedDict
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__

BASE = {
    "openalex": "https://api.openalex.org/",
    "semantic": "https://api.semanticscholar.org/",
}
MAX_BYTES = 8 * 1024 * 1024


class LookupFailure(Exception):
    """A user-facing error that never contains request URLs, keys or remote bodies."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(source: str, path: str, params: dict) -> dict:
    headers = {"Accept": "application/json", "User-Agent": f"Academic-Lite-MCP/{__version__}"}
    if source == "openalex" and (key := os.getenv("OPENALEX_API_KEY")):
        params = {**params, "api_key": key}
    if source == "semantic" and (key := os.getenv("SEMANTIC_SCHOLAR_API_KEY")):
        headers["x-api-key"] = key
    url = BASE[source] + path + "?" + urlencode(params)
    try:
        request = Request(url, headers=headers)
        with build_opener(NoRedirect).open(request, timeout=12) as response:
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise LookupFailure("响应过大，请缩小范围或使用 compact。")
        result = json.loads(data)
        if not isinstance(result, dict):
            raise LookupFailure("上游响应格式异常。")
        return result
    except HTTPError as exc:
        exc.close()
        reason = {400: "请检查检索条件或标识符", 401: "请检查 API Key",
                  403: "请检查 API 权限或配额", 404: "未找到该记录",
                  429: "已限流，请稍后重试或配置 API Key"}.get(exc.code, "上游请求失败")
        raise LookupFailure(f"HTTP {exc.code}: {reason}") from None
    except (URLError, OSError, ValueError, UnicodeError) as exc:
        raise LookupFailure(f"请求或解析失败（{type(exc).__name__}）") from None


class Client:
    """Cache small successful responses in this process only, never request headers."""

    def __init__(self):
        self.cache = OrderedDict()

    async def get(self, source, path, **params):
        key = (source, path, tuple(sorted(params.items())))
        if key in self.cache:
            expires, result = self.cache.pop(key)
            if time.monotonic() < expires:
                self.cache[key] = (expires, result)
                return result
        try:
            result = await asyncio.wait_for(asyncio.to_thread(fetch, source, path, params), 15)
        except TimeoutError:
            raise LookupFailure("请求超时，请稍后重试。") from None
        if len(json.dumps(result)) < 256_000:
            self.cache[key] = (time.monotonic() + 300, result)
            if len(self.cache) > 64:
                self.cache.popitem(last=False)
        return result
