"""
Builds scrapy requests with fixed arguments and prints them.
"""

from __future__ import annotations

from scrapy import Spider
from scrapy.http import FormRequest, JsonRequest, Request
from scrapy.http.request import NO_CALLBACK, _find_method


class ProbeSpider(Spider):
    """
    A spider with two callbacks.
    """

    name = "probe"

    def parse(self, response):
        """
        Do nothing.
        """

    def failed(self, failure):
        """
        Do nothing.
        """


spider = ProbeSpider()
arguments = [
    {"url": "http://example.org/a b?q=é"},
    {"url": "http://example.org", "method": "post", "body": "é", "encoding": "latin-1"},
    {"url": "http://example.org", "headers": {"A": "1"}, "cookies": {"c": "d"}},
    {"url": "http://example.org", "meta": {"m": 1}, "priority": 3, "dont_filter": True},
    {"url": "http://example.org", "flags": ["f"], "cb_kwargs": {"k": 2}},
    {"url": "http://example.org/a b", "meta": {"verbatim_url": True}},
    {"url": "http://e.org", "callback": spider.parse, "errback": spider.failed},
    {"url": "http://e.org", "callback": NO_CALLBACK},
    {"url": "http://e.org", "callback": 5},
    {"url": "http://e.org", "callback": spider.parse, "errback": 5},
    {"url": "http://e.org", "priority": "high"},
    {"url": "data:,text", "body": b"b"},
    {"url": "example.org"},
    {"url": 5},
]


def shown(call):
    """
    Print the result or the error of a call.
    """
    try:
        print(repr(call()))
    except Exception as error:
        print(type(error).__name__, str(error)[:200].partition(" at 0x")[0])


def described(request):
    """
    :return: Everything a request holds.
    """
    data = request.to_dict(spider=spider)
    return sorted(
        (key, str(value).partition(" at 0x")[0]) for key, value in data.items()
    )


for named in arguments:
    shown(lambda: Request(**named))
    shown(lambda: described(Request(**named)))
    shown(lambda: described(Request(**named).copy()))
    shown(
        lambda: described(Request(**named).replace(url="http://new.org", method="PUT"))
    )
    shown(lambda: described(Request(**named).replace(cls=JsonRequest)))
    shown(lambda: Request(**named).to_curl())
request = Request("http://e.org")
shown(
    lambda: (
        request.cookies,
        request.headers,
        request.flags,
        request.meta,
        request.cb_kwargs,
    )
)
request.flags = ["x"]
request.cookies = {"y": 1}
request.headers = {"Z": "1"}
shown(lambda: described(request))
request.headers = None
shown(lambda: request.headers)
curl = "curl -X PUT 'http://e.org/x' -H 'A: b' -d 'q=1' --cookie 'a=b'"
shown(lambda: described(Request.from_curl(curl)))
shown(lambda: described(Request.from_curl(curl, method="GET")))
shown(lambda: described(Request.from_curl("curl http://e.org --nosuch")))
shown(
    lambda: Request.from_curl(
        "curl http://e.org --nosuch", ignore_unknown_options=False
    )
)
shown(lambda: described(FormRequest("http://e.org", formdata={"a": "b"})))
shown(lambda: _find_method(spider, spider.failed))
shown(lambda: _find_method(spider, print))
shown(lambda: _find_method(None, spider.parse))
shown(lambda: NO_CALLBACK("response"))
shown(lambda: Request.attributes)
