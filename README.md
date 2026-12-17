# Prefetch for Scrapy

Download selected pages with [Prefetch](https://docs.prefetch.io/web-data/scrape) and parse them with your existing CSS and XPath selectors. Other requests follow Scrapy's usual download path.

## Install

Use Python 3.10+ and a virtual environment. From this repository's root, run `python -m pip install .`. Set `PREFETCH_API_KEY` to a [dashboard key](https://prefetch.io/dashboard) in the environment.

## Try a spider

Save this as `titles.py` and run `scrapy runspider titles.py -O titles.json`.

```python
import scrapy


class Titles(scrapy.Spider):
    name = "titles"
    custom_settings = {
        "DOWNLOADER_MIDDLEWARES": {"scrapy_prefetch.PrefetchMiddleware": 543},
    }

    def start_requests(self):
        yield scrapy.Request("https://example.org", meta={"prefetch": True})

    async def start(self):
        for request in self.start_requests():
            yield request

    def parse(self, response):
        yield {
            "url": response.url,
            "title": response.css("title::text").get(),
            "request_id": response.meta["prefetch_meta"].get("requestId"),
        }
```

You can also configure `DOWNLOADER_MIDDLEWARES` in your project settings. Use `meta={"prefetch": {"mobile": True, "wait_for_selector": "h1"}}` to supply scrape options.

## Behavior

- Only GET requests without a body can opt in. Each opt-in request calls `POST /scrape` with the original URL and `formats: ["raw_html"]`. Normal API credit charges apply.
- The result is a UTF-8 `HtmlResponse` with the final URL, target status, original request, and the `prefetch` flag. Response headers and cookies from the destination are unavailable.
- The downloader uses a Twisted worker thread. It never adds your API key to the target request. It does not forward Scrapy cookies or request headers to Prefetch.
- API failures raise `IgnoreRequest`. Handle these with a request errback. Target HTTP statuses still pass through Scrapy's normal response middleware.
- `PREFETCH_TIMEOUT` defaults to 120 seconds. Set `PREFETCH_BASE_URL` in Scrapy settings only for a trusted API server.

## Tests

Run `python -m unittest discover -s tests` to test against a loopback server without a real key.

## License

[MIT](LICENSE)
