"""Download selected Scrapy requests through Prefetch."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scrapy.exceptions import IgnoreRequest
from scrapy.http import HtmlResponse
from scrapy.utils.defer import maybe_deferred_to_future
from twisted.internet.threads import deferToThread


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class PrefetchMiddleware:
    def __init__(self, key, base_url="https://api.prefetch.io", timeout=120):
        self._key = key
        self._url = base_url.rstrip("/") + "/scrape"
        self._timeout = timeout

    @classmethod
    def from_crawler(cls, crawler):
        settings = crawler.settings
        return cls(
            settings.get("PREFETCH_API_KEY") or os.getenv("PREFETCH_API_KEY"),
            settings.get("PREFETCH_BASE_URL", "https://api.prefetch.io"),
            settings.getfloat("PREFETCH_TIMEOUT", 120),
        )

    async def process_request(self, request, spider=None):
        options = request.meta.get("prefetch", False)
        if options is False:
            return None
        if not self._key:
            raise IgnoreRequest("Missing PREFETCH_API_KEY")
        if request.method != "GET" or request.body:
            raise IgnoreRequest("Prefetch supports only GET requests without a body")
        if options is True:
            options = {}
        if not isinstance(options, dict) or {"name", "url", "formats"}.intersection(options):
            raise IgnoreRequest("Use True or scrape options without url, name or formats")
        payload = {**options, "url": request.url, "formats": ["raw_html"]}
        result = await maybe_deferred_to_future(deferToThread(self._download, payload))
        return self._response(request, result)

    def _download(self, payload):
        api_request = Request(
            self._url, data=json.dumps(payload).encode(),
            headers={"X-API-Key": self._key, "Content-Type": "application/json"},
        )
        try:
            with build_opener(_NoRedirect).open(api_request, timeout=self._timeout) as response:
                return json.load(response)
        except HTTPError as exc:
            with exc:
                raise IgnoreRequest(f"Prefetch HTTP {exc.code}") from exc
        except (URLError, OSError, ValueError) as exc:
            raise IgnoreRequest("Prefetch download failed") from exc

    @staticmethod
    def _response(request, result):
        try:
            data = result["data"]
            content = data["raw_html"]["content"]
            if not isinstance(content, str) or result.get("success") is False:
                raise ValueError
            response = HtmlResponse(
                url=data.get("final_url") or request.url,
                status=int(data.get("status_code") or 200),
                body=content.encode("utf-8"), encoding="utf-8",
                request=request, flags=["prefetch"],
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise IgnoreRequest("Invalid Prefetch HTML response") from exc
        request.meta["prefetch_meta"] = result.get("meta", {})
        return response
