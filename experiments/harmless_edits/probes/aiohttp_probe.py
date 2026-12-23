"""
Builds aiohttp requests and responses with fixed arguments and prints them.
"""

from __future__ import annotations

import asyncio
import datetime

from aiohttp import web
from aiohttp.helpers import ETag
from aiohttp.test_utils import make_mocked_request


def shown(label, call):
    """
    Print the result or the error of a call.
    """
    try:
        print(label, repr(call()))
    except Exception as error:
        print(label, type(error).__name__, str(error)[:200])


RESPONSES = [
    {},
    {"text": "é", "charset": "latin-1"},
    {"body": b"b", "content_type": "a/b"},
    {"text": "t", "headers": {"Content-Type": "text/x; charset=utf-8"}},
    {"text": "t", "body": b"b"},
    {"text": "t", "headers": {"Content-Type": "a/b"}, "content_type": "a/b"},
    {"body": b"b", "headers": {"Content-Type": "a/b"}, "charset": "x"},
    {"status": 404, "reason": "Gone away"},
    {"status": 204},
    {"content_type": "text/plain; charset=x"},
    {"text": 5},
    {"reason": "a\nb"},
]


async def main():
    """
    Run every call in one event loop.
    """
    for number, named in enumerate(RESPONSES):
        shown(number, lambda: web.Response(**named))
        shown(number, lambda: described(web.Response(**named)))
    response = web.Response(text="abc")
    response.last_modified = 100
    shown("date", lambda: response.last_modified)
    response.last_modified = datetime.datetime(2020, 1, 1, tzinfo=datetime.UTC)
    shown("date", lambda: response.last_modified)
    response.last_modified = "text"
    shown("date", lambda: response.headers.get("Last-Modified"))
    for tag in ("a", ETag(value="b", is_weak=True), None, 'q"', 5):
        shown("etag", lambda: setattr(response, "etag", tag))
        shown("etag", lambda: (response.etag, response.headers.get("ETag")))
    response.set_status(201)
    shown("status", lambda: (response.status, response.reason))
    response.set_status(299, "odd")
    shown("status", lambda: (response.status, response.reason))
    shown("length", lambda: setattr(response, "content_length", 5))
    shown("type", lambda: setattr(response, "content_type", "x/y"))
    shown("charset", lambda: setattr(response, "charset", "UTF-16"))
    shown("all", lambda: described(response))
    response.text = "new"
    response["k"] = 1
    shown(
        "mapping", lambda: (response["k"], len(response), list(response), response.body)
    )
    stream = web.StreamResponse()
    shown("chunk", lambda: (stream.enable_chunked_encoding(), stream.chunked))
    shown("compress", lambda: (stream.enable_compression(), stream.compression))
    shown("force", lambda: stream.enable_compression(web.ContentCoding.gzip))
    shown("json", lambda: described(web.json_response({"a": 1}, status=202)))
    shown("json", lambda: web.json_response({"a": 1}, text="x"))
    shown("json", lambda: described(web.json_response(text="x")))
    shown(
        "json", lambda: described(web.json_response({"a": 1}, dumps=lambda data: "D"))
    )
    request = make_mocked_request(
        "GET",
        "/path/a%20b?x=1&y=2",
        headers={
            "Host": "example.org",
            "Cookie": "a=b; c=d",
            "Range": "bytes=2-9",
            "If-Match": '"x", W/"y"',
            "If-None-Match": "*",
            "If-Modified-Since": "Sat, 01 Jan 2020 00:00:00 GMT",
            "Forwarded": 'for=1.2.3.4;proto=https, by="[::1]:80";host=h',
            "Accept-Encoding": "gzip, deflate",
        },
    )
    for name in (
        "method",
        "version",
        "host",
        "path",
        "path_qs",
        "raw_path",
        "query",
        "query_string",
        "scheme",
        "secure",
        "remote",
        "rel_url",
        "url",
        "cookies",
        "http_range",
        "if_match",
        "if_none_match",
        "if_modified_since",
        "if_unmodified_since",
        "if_range",
        "forwarded",
        "keep_alive",
        "body_exists",
        "can_read_body",
        "content_type",
        "charset",
    ):
        shown(name, lambda: getattr(request, name))
    shown("repr", lambda: request)
    shown(
        "clone", lambda: request.clone(method="POST", rel_url="/z", scheme="https").url
    )
    shown("clone", lambda: request.clone(host="h", remote="r").remote)
    for text in ("bytes=5-", "bytes=-5", "bytes=9-2", "bytes=x", "bytes=-", "bytes=-0"):
        ranged = make_mocked_request("GET", "/", headers={"Range": text})
        shown(text, lambda: ranged.http_range)
    request["key"] = "v"
    shown("mapping", lambda: (request["key"], len(request), list(request)))
    prepared = web.Response(text="body" * 300)
    prepared.enable_compression()
    writer = await prepared.prepare(request)
    shown("prepared", lambda: (type(writer).__name__, described(prepared)))
    await prepared.write_eof()
    shown(
        "sent", lambda: (prepared.prepared, prepared.body_length, prepared.keep_alive)
    )
    shown("late", lambda: prepared.enable_chunked_encoding())


def described(response):
    """
    :return: What a response would send.
    """
    kept = {
        key: value
        for key, value in response.headers.items()
        if key not in {"Date", "Server"}
    }
    return (
        response.status,
        response.reason,
        kept,
        response.content_type,
        response.charset,
        response.content_length,
        getattr(response, "body", None),
        getattr(response, "text", None),
    )


asyncio.run(main())
