You review one change to the Python project django. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
django.test.client.RequestFactory.query (new function)
  1. newly, through what it calls: changes field django.test.client.ClientMixin.exc_info [through generic]; raises builtins.ValueError [through generic]
  2. newly calls: django.test.client.AsyncRequestFactory.generic; django.test.client.RequestFactory._encode_json; django.test.client.RequestFactory.generic
django.test.client.Client.query (new function)
  3. newly, here: changes field django.test.client.Client.extra; changes field django.test.client.Client.headers; reads field redirect_chain [maybe]; reads field request [maybe]; reads field status_code [maybe]; reads field url [maybe]
  4. newly, through what it calls: changes field django.test.client.ClientMixin.exc_info [through query]; raises builtins.ValueError [through query]; raises django.test.client.RedirectCycleError [through _handle_redirects]
  5. newly calls: django.test.client.Client._handle_redirects; django.test.client.RequestFactory.query
django.test.client.AsyncClient.query (new function)
  6. newly, here: changes field django.test.client.AsyncClient.extra; changes field django.test.client.AsyncClient.headers; reads field redirect_chain [maybe]; reads field request [maybe]; reads field status_code [maybe]; reads field url [maybe]
  7. newly, through what it calls: changes field django.test.client.ClientMixin.exc_info [through query]; changes field redirect_chain [through _ahandle_redirects]; raises builtins.ValueError [through query]; raises django.test.client.RedirectCycleError [through _ahandle_redirects]
  8. newly calls: django.test.client.AsyncClient._ahandle_redirects; django.test.client.AsyncClient.request; django.test.client.RequestFactory.query
django.views.generic.base.RedirectView.query (new function)
  9. newly, here: reads field path [maybe]
  10. newly calls: django.views.generic.base.RedirectView.get
```

What to do with it:
- Give a verdict on every numbered line, by its number, before your remarks. The verdict is one of: `intended and announced`, `no harm`, `breaks something`. Add one sentence that says why.
- For each line ask: who relied on the old behaviour, and in which situation does the difference show? Look in the code where the answer is not plain from the change. Most lines need no step of their own: spend your steps on the lines that could matter.
- If one line holds several differences, give one verdict for the line, the worst that is true of any of them.
- If you say `breaks something`, name that behaviour in your remarks too, as long as it is among your 3 most certain.
- A fault that is not in the list counts just as much. So also read the change on its own, and look for what the list does not show.
- Do not mention the list or its numbers in the first four parts of a remark.
- Keep the verdicts short, and leave yourself enough steps to give them and the remarks.

How to work:
- Read the change first. Then look in `old/` and `new/` at the code around it, at the code that uses what was changed, and at the code it now relies on.
- For each changed place ask: for which input or situation do `old/` and `new/` now do different things, and does the message announce that?
- Before you name a behaviour, check it in the code: that the situation can really arise, that it worked before, and that nothing elsewhere in `new/` takes care of it.
- You have money for about 20 steps; each round of tool calls is one step. If it is used up before you answer, you get nothing, whatever you found. So put several searches or reads into one step where you can, read only the parts of files you need, and give your answer by step 15 or so, even if you are not done with everything.

Rules:
- Name at most 3 behaviours, the most certain first. Name none if you find none: a wrong remark costs as much as a right one gains.
- Do not name what the commit message or the changed tests announce as intended. Do not name style, missing tests or missing documentation. Far more memory, time or data read than before counts as a broken behaviour.
- One remark is one behaviour. Do not name the same cause twice.

Each remark has five parts:
- `where`: the file and the function, with the path inside the project, without `old/` or `new/`.
- `situation`: the input or situation, so exact that someone else could try it.
- `before`: what happened before the change.
- `after`: what happens after the change.
- `because`: a private line for the record: what your remark rests on, and how sure you are.

In the first four parts, state only the behaviour. Do not say there how you know it or how you worked; that belongs in `because` alone.

## Commit message

Fixed #37232 -- Added support for the HTTP QUERY method.

QUERY (RFC 10008) is a safe, idempotent method that carries the query in
the request content rather than in the URI's query component. Treat it as
safe throughout: exempt it from CSRF protection, evaluate request
preconditions as for GET, accept it in require_safe(), and dispatch it
from View. Query content is available as HttpRequest.body and is not
parsed into HttpRequest.POST.

Caching is left for a follow-up. Per RFC 10008 Section 2.7 the cache key
for a QUERY request must incorporate the request content, which the cache
middleware and cache_page() don't do, so they continue to ignore QUERY.

Thanks Ben Atkinson, Jonathan Biemond, and Jacob Walls for reviews.

## Change

```diff
diff --git a/django/contrib/admin/options.py b/django/contrib/admin/options.py
index 4be39b92..0f6be71d 100644
--- a/django/contrib/admin/options.py
+++ b/django/contrib/admin/options.py
@@ -2059,7 +2059,7 @@ class ModelAdmin(BaseModelAdmin):
 
     @csrf_protect_m
     def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
-        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
+        if request.method in ("GET", "HEAD", "OPTIONS", "QUERY", "TRACE"):
             return self._changeform_view(request, object_id, form_url, extra_context)
 
         with transaction.atomic(using=router.db_for_write(self.model)):
@@ -2502,7 +2502,7 @@ class ModelAdmin(BaseModelAdmin):
 
     @csrf_protect_m
     def delete_view(self, request, object_id, extra_context=None):
-        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
+        if request.method in ("GET", "HEAD", "OPTIONS", "QUERY", "TRACE"):
             return self._delete_view(request, object_id, extra_context)
 
         with transaction.atomic(using=router.db_for_write(self.model)):
diff --git a/django/contrib/auth/admin.py b/django/contrib/auth/admin.py
index 89d08d38..622be60b 100644
--- a/django/contrib/auth/admin.py
+++ b/django/contrib/auth/admin.py
@@ -112,7 +112,7 @@ class UserAdmin(admin.ModelAdmin):
 
     @method_decorator([sensitive_post_parameters(), csrf_protect])
     def add_view(self, request, form_url="", extra_context=None):
-        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
+        if request.method in ("GET", "HEAD", "OPTIONS", "QUERY", "TRACE"):
             return self._add_view(request, form_url, extra_context)
 
         with transaction.atomic(using=router.db_for_write(self.model)):
diff --git a/django/middleware/common.py b/django/middleware/common.py
index 08bd9db5..18cab243 100644
--- a/django/middleware/common.py
+++ b/django/middleware/common.py
@@ -79,12 +79,18 @@ class CommonMiddleware(MiddlewareMixin):
         Return the full path of the request with a trailing slash appended.
 
         Raise a RuntimeError if settings.DEBUG is True and request.method is
-        DELETE, POST, PUT, or PATCH.
+        DELETE, POST, PUT, PATCH, or QUERY.
         """
         new_path = request.get_full_path(force_append_slash=True)
         # Prevent construction of scheme relative urls.
         new_path = escape_leading_slashes(new_path)
-        if settings.DEBUG and request.method in ("DELETE", "POST", "PUT", "PATCH"):
+        if settings.DEBUG and request.method in (
+            "DELETE",
+            "POST",
+            "PUT",
+            "PATCH",
+            "QUERY",
+        ):
             raise RuntimeError(
                 "You called this URL via %(method)s, but the URL doesn't end "
                 "in a slash and you have APPEND_SLASH set. Django can't "
diff --git a/django/middleware/csrf.py b/django/middleware/csrf.py
index fa4038e3..a13bdf46 100644
--- a/django/middleware/csrf.py
+++ b/django/middleware/csrf.py
@@ -422,9 +422,9 @@ class CsrfViewMiddleware(MiddlewareMixin):
         if getattr(callback, "csrf_exempt", False):
             return None
 
-        # Assume that anything not defined as 'safe' by RFC 9110 needs
-        # protection
-        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
+        # Skip CSRF checks for methods defined as 'safe' by RFC 9110 and
+        # RFC 10008.
+        if request.method in ("GET", "HEAD", "OPTIONS", "QUERY", "TRACE"):
             return self._accept(request)
 
         if getattr(request, "_dont_enforce_csrf_checks", False):
diff --git a/django/middleware/http.py b/django/middleware/http.py
index 5362ceb1..f00f7a96 100644
--- a/django/middleware/http.py
+++ b/django/middleware/http.py
@@ -5,7 +5,7 @@ from django.utils.http import parse_http_date_safe, split_directive_names
 
 class ConditionalGetMiddleware(MiddlewareMixin):
     """
-    Handle conditional GET operations. If the response has an ETag or
+    Handle conditional GET and QUERY operations. If the response has an ETag or
     Last-Modified header and the request has If-None-Match or
     If-Modified-Since, replace the response with HttpNotModified. Add an ETag
     header if needed.
@@ -17,7 +17,7 @@ class ConditionalGetMiddleware(MiddlewareMixin):
         # It's too late to prevent an unsafe request with a 412 response, and
         # for a HEAD request, the response body is always empty so computing
         # an accurate ETag isn't possible.
-        if request.method != "GET":
+        if request.method not in ("GET", "QUERY"):
             return response
 
         if self.needs_etag(response) and not response.has_header("ETag"):
diff --git a/django/test/client.py b/django/test/client.py
index c258ec36..e3f81a84 100644
--- a/django/test/client.py
+++ b/django/test/client.py
@@ -635,6 +635,30 @@ class RequestFactory:
             **extra,
         )
 
+    def query(
+        self,
+        path,
+        data="",
+        content_type="application/octet-stream",
+        secure=False,
+        *,
+        headers=None,
+        query_params=None,
+        **extra,
+    ):
+        """Construct a QUERY request."""
+        data = self._encode_json(data, content_type)
+        return self.generic(
+            "QUERY",
+            path,
+            data,
+            content_type,
+            secure=secure,
+            headers=headers,
+            query_params=query_params,
+            **extra,
+        )
+
     def generic(
         self,
         method,
@@ -1352,6 +1376,41 @@ class Client(ClientMixin, RequestFactory):
             )
         return response
 
+    def query(
+        self,
+        path,
+        data="",
+        content_type="application/octet-stream",
+        follow=False,
+        secure=False,
+        *,
+        headers=None,
+        query_params=None,
+        **extra,
+    ):
+        """Send a QUERY request to the server."""
+        self.extra = extra
+        self.headers = headers
+        response = super().query(
+            path,
+            data=data,
+            content_type=content_type,
+            secure=secure,
+            headers=headers,
+            query_params=query_params,
+            **extra,
+        )
+        if follow:
+            response = self._handle_redirects(
+                response,
+                data=data,
+                content_type=content_type,
+                headers=headers,
+                query_params=query_params,
+                **extra,
+            )
+        return response
+
     def trace(
         self,
         path,
@@ -1709,6 +1768,41 @@ class AsyncClient(ClientMixin, AsyncRequestFactory):
             )
         return response
 
+    async def query(
+        self,
+        path,
+        data="",
+        content_type="application/octet-stream",
+        follow=False,
+        secure=False,
+        *,
+        headers=None,
+        query_params=None,
+        **extra,
+    ):
+        """Send a QUERY request to the server."""
+        self.extra = extra
+        self.headers = headers
+        response = await super().query(
+            path,
+            data=data,
+            content_type=content_type,
+            secure=secure,
+            headers=headers,
+            query_params=query_params,
+            **extra,
+        )
+        if follow:
+            response = await self._ahandle_redirects(
+                response,
+                data=data,
+                content_type=content_type,
+                headers=headers,
+                query_params=query_params,
+                **extra,
+            )
+        return response
+
     async def trace(
         self,
         path,
diff --git a/django/utils/cache.py b/django/utils/cache.py
index 4c584459..e1cde661 100644
--- a/django/utils/cache.py
+++ b/django/utils/cache.py
@@ -195,7 +195,7 @@ def get_conditional_response(request, etag=None, last_modified=None, response=No
 
     # Step 3: Test the If-None-Match precondition.
     if if_none_match_etags and not _if_none_match_passes(etag, if_none_match_etags):
-        if request.method in ("GET", "HEAD"):
+        if request.method in ("GET", "HEAD", "QUERY"):
             return _not_modified(request, response)
         else:
             return _precondition_failed(request)
@@ -205,7 +205,7 @@ def get_conditional_response(request, etag=None, last_modified=None, response=No
         not if_none_match_etags
         and if_modified_since
         and not _if_modified_since_passes(last_modified, if_modified_since)
-        and request.method in ("GET", "HEAD")
+        and request.method in ("GET", "HEAD", "QUERY")
     ):
         return _not_modified(request, response)
 
diff --git a/django/views/decorators/http.py b/django/views/decorators/http.py
index 3bafa880..7bc9ad4e 100644
--- a/django/views/decorators/http.py
+++ b/django/views/decorators/http.py
@@ -73,9 +73,9 @@ require_GET.__doc__ = "Decorator to require that a view only accepts the GET met
 require_POST = require_http_methods(["POST"])
 require_POST.__doc__ = "Decorator to require that a view only accepts the POST method."
 
-require_safe = require_http_methods(["GET", "HEAD"])
+require_safe = require_http_methods(["GET", "HEAD", "QUERY"])
 require_safe.__doc__ = (
-    "Decorator to require that a view only accepts safe methods: GET and HEAD."
+    "Decorator to require that a view only accepts safe methods: GET, HEAD, and QUERY."
 )
 
 
@@ -124,7 +124,7 @@ def condition(etag_func=None, last_modified_func=None):
         def _post_process_request(request, response, res_etag, res_last_modified):
             # Set relevant headers on the response if they don't already exist
             # and if the request method is safe.
-            if request.method in ("GET", "HEAD"):
+            if request.method in ("GET", "HEAD", "QUERY"):
                 if res_last_modified and not response.has_header("Last-Modified"):
                     response.headers["Last-Modified"] = http_date(res_last_modified)
                 if res_etag:
diff --git a/django/views/generic/base.py b/django/views/generic/base.py
index f06c0ab8..219c886a 100644
--- a/django/views/generic/base.py
+++ b/django/views/generic/base.py
@@ -49,6 +49,7 @@ class View:
         "head",
         "options",
         "trace",
+        "query",
     ]
 
     def __init__(self, **kwargs):
@@ -289,3 +290,6 @@ class RedirectView(View):
 
     def patch(self, request, *args, **kwargs):
         return self.get(request, *args, **kwargs)
+
+    def query(self, request, *args, **kwargs):
+        return self.get(request, *args, **kwargs)
diff --git a/docs/ref/class-based-views/base.txt b/docs/ref/class-based-views/base.txt
index 2d745b5e..4d3f4406 100644
--- a/docs/ref/class-based-views/base.txt
+++ b/docs/ref/class-based-views/base.txt
@@ -57,7 +57,21 @@ ancestor classes are  documented under the section title of **Ancestors
 
         Default::
 
-            ["get", "post", "put", "patch", "delete", "head", "options", "trace"]
+            [
+                "get",
+                "post",
+                "put",
+                "patch",
+                "delete",
+                "head",
+                "options",
+                "trace",
+                "query",
+            ]
+
+        .. versionchanged:: 6.2
+
+            ``"query"`` was added to the default list.
 
     **Methods**
 
diff --git a/docs/ref/csrf.txt b/docs/ref/csrf.txt
index b2455173..984b376a 100644
--- a/docs/ref/csrf.txt
+++ b/docs/ref/csrf.txt
@@ -45,9 +45,10 @@ The CSRF protection is based on the following things:
 
    This part is done by the :ttag:`csrf_token` template tag.
 
-#. For all incoming requests that are not using HTTP GET, HEAD, OPTIONS or
-   TRACE, a CSRF cookie must be present, and the 'csrfmiddlewaretoken' field
-   must be present and correct. If it isn't, the user will get a 403 error.
+#. For all incoming requests that are not using HTTP GET, HEAD, OPTIONS,
+   QUERY, or TRACE, a CSRF cookie must be present, and the
+   'csrfmiddlewaretoken' field must be present and correct. If it isn't, the
+   user will get a 403 error.
 
    When validating the 'csrfmiddlewaretoken' field value, only the secret,
    not the full token, is compared with the secret in the cookie value.
@@ -85,12 +86,12 @@ The CSRF protection is based on the following things:
 This ensures that only forms that have originated from trusted domains can be
 used to POST data back.
 
-It deliberately ignores GET requests (and other requests that are defined as
-'safe' by :rfc:`9110#section-9.2.1`). These requests ought never to have any
-potentially dangerous side effects, and so a CSRF attack with a GET request
-ought to be harmless. :rfc:`9110#section-9.2.1` defines POST, PUT, and DELETE
-as 'unsafe', and all other methods are also assumed to be unsafe, for maximum
-protection.
+It deliberately ignores GET and QUERY requests (and other requests that are
+defined as 'safe' by :rfc:`9110#section-9.2.1`). These requests ought never to
+have any potentially dangerous side effects, and so a CSRF attack with a GET
+request ought to be harmless. :rfc:`9110#section-9.2.1` defines POST, PUT, and
+DELETE as 'unsafe', and all other methods are also assumed to be unsafe, for
+maximum protection.
 
 The CSRF protection cannot protect against man-in-the-middle attacks, so use
 :ref:`HTTPS <security-recommendation-ssl>` with
@@ -100,6 +101,10 @@ the HOST header <host-headers-virtual-hosting>` and that there aren't any
 (because XSS vulnerabilities already let an attacker do anything a CSRF
 vulnerability allows and much worse).
 
+.. versionchanged:: 6.2
+
+    ``QUERY`` was added to the exempt methods.
+
 .. admonition:: Removing the ``Referer`` header
 
     To avoid disclosing the referrer URL to third-party sites, you might want
diff --git a/docs/ref/middleware.txt b/docs/ref/middleware.txt
index 42e7b1b3..c8e5fff3 100644
--- a/docs/ref/middleware.txt
+++ b/docs/ref/middleware.txt
@@ -147,14 +147,18 @@ Conditional GET middleware
 
 .. class:: ConditionalGetMiddleware
 
-    Handles conditional GET operations. If the response doesn't have an
-    ``ETag`` header, the middleware adds one if needed. If the response has an
-    ``ETag`` or ``Last-Modified`` header, and the request has ``If-None-Match``
-    or ``If-Modified-Since``, the response is replaced by an
+    Handles conditional GET and QUERY operations. If the response doesn't
+    have an ``ETag`` header, the middleware adds one if needed. If the
+    response has an ``ETag`` or ``Last-Modified`` header, and the request has
+    ``If-None-Match`` or ``If-Modified-Since``, the response is replaced by an
     :class:`~django.http.HttpResponseNotModified`.
 
-    You can handle conditional GET operations with individual views using the
-    :func:`~django.views.decorators.http.conditional_page` decorator.
+    You can handle conditional GET and QUERY operations with individual views
+    using the :func:`~django.views.decorators.http.conditional_page` decorator.
+
+    .. versionchanged:: 6.2
+
+        Handling of conditional ``QUERY`` requests was added.
 
 Locale middleware
 -----------------
diff --git a/docs/ref/request-response.txt b/docs/ref/request-response.txt
index 5469562a..f688d8fd 100644
--- a/docs/ref/request-response.txt
+++ b/docs/ref/request-response.txt
@@ -41,7 +41,8 @@ All attributes should be considered read-only, unless stated otherwise.
     The raw HTTP request body as a bytestring. This is useful for processing
     data in different ways than conventional HTML forms: binary images,
     XML payload etc. For processing conventional form data, use
-    :attr:`HttpRequest.POST`.
+    :attr:`HttpRequest.POST`. For other request content, such as the content of
+    ``PUT`` or ``QUERY`` requests, use this attribute.
 
     You can also read from an ``HttpRequest`` using a file-like interface with
     :meth:`HttpRequest.read` or :meth:`HttpRequest.readline`. Accessing
diff --git a/docs/releases/6.2.txt b/docs/releases/6.2.txt
index da4f6b2f..bb519474 100644
--- a/docs/releases/6.2.txt
+++ b/docs/releases/6.2.txt
@@ -31,6 +31,53 @@ and only officially support the latest release of each series.
 What's new in Django 6.2
 ========================
 
+Support for the HTTP ``QUERY`` method
+-------------------------------------
+
+Django now recognizes the :rfc:`QUERY <10008>` method, which performs a safe,
+idempotent request with the query content in the request body rather than in
+the URL's query string. Use ``QUERY`` for read-only operations whose input is
+more naturally expressed in a request body, such as searches with complex,
+structured filters.
+
+``QUERY`` is treated as a safe method throughout Django: it is exempt from CSRF
+protection, it participates in conditional request processing via
+:class:`~django.middleware.http.ConditionalGetMiddleware` and
+:func:`~django.views.decorators.http.condition`, and it is accepted by
+:func:`~django.views.decorators.http.require_safe`.
+:attr:`View.http_method_names
+<django.views.generic.base.View.http_method_names>` now includes ``"query"``,
+so a class-based view handles ``QUERY`` requests by defining a ``query()``
+method::
+
+    import json
+
+    from django import forms
+    from django.http import JsonResponse
+    from django.views import View
+    from books.models import Book
+
+
+    class BookSearchView(View):
+        def query(self, request):
+            criteria = json.loads(request.body)
+            formfield = forms.CharField()
+            names = criteria["authors"][:100]
+            authors = [formfield.to_python(name) for name in names]
+            books = Book.objects.filter(author__name__in=authors)
+            return JsonResponse({"books": list(books.values("title"))})
+
+The query content is available as :attr:`HttpRequest.body
+<django.http.HttpRequest.body>`; you must parse it according to the request's
+``Content-Type``. Django does not automatically parse it into
+:attr:`HttpRequest.POST <django.http.HttpRequest.POST>`.
+
+:class:`~django.middleware.cache.UpdateCacheMiddleware`,
+:class:`~django.middleware.cache.FetchFromCacheMiddleware` and
+:func:`~django.views.decorators.cache.cache_page` do not cache ``QUERY``
+responses. Conditional request processing with ``ETag`` or ``Last-Modified``
+validators is supported.
+
 Adopting calendar versioning
 ----------------------------
 
@@ -250,6 +297,10 @@ Tests
   :setting:`AUTHENTICATION_BACKENDS` not implementing ``(a)get_user()``, e.g.
   permission-only backends.
 
+* The new :meth:`.Client.query` method makes an HTTP ``QUERY`` request. It is
+  also available on ``AsyncClient``, ``RequestFactory``, and
+  ``AsyncRequestFactory``.
+
 URLs
 ~~~~
 
@@ -370,6 +421,20 @@ PostgreSQL 16 and higher.
 Miscellaneous
 -------------
 
+* Views decorated with :func:`~django.views.decorators.http.require_safe` now
+  also accept the ``QUERY`` method, which :rfc:`RFC 10008 <10008#section-2>`
+  defines as safe and idempotent. Use ``require_http_methods(["GET", "HEAD"])``
+  to keep the previous behavior.
+
+* :class:`~django.middleware.http.ConditionalGetMiddleware` now computes
+  ``ETag`` headers for, and returns HTTP 304 responses to, conditional
+  ``QUERY`` requests.
+
+* With :setting:`DEBUG` and :setting:`APPEND_SLASH` enabled,
+  :class:`~django.middleware.common.CommonMiddleware` now raises a
+  ``RuntimeError`` for ``QUERY`` requests to a URL without a trailing slash, as
+  it already did for ``DELETE``, ``POST``, ``PUT``, and ``PATCH``.
+
 * To facilitate the deprecation of the ``safe`` parameter of
   :class:`~django.http.JsonResponse`, it now defaults to ``False``, because the
   pollution vulnerability in the ``Array`` prototype was fixed in
diff --git a/docs/topics/conditional-view-processing.txt b/docs/topics/conditional-view-processing.txt
index e2aef9bc..b2554705 100644
--- a/docs/topics/conditional-view-processing.txt
+++ b/docs/topics/conditional-view-processing.txt
@@ -64,7 +64,11 @@ if it doesn't exist.
 
 The decorator sets the ``ETag`` and ``Last-Modified`` headers on the response
 if they are not already set by the view and if the request's method is safe
-(``GET`` or ``HEAD``).
+(``GET``, ``HEAD`` or ``QUERY``).
+
+.. versionchanged:: 6.2
+
+    Support for the ``QUERY`` method was added.
 
 Using this feature usefully is probably best explained with an example.
 Suppose you have this pair of models, representing a small blog system::
@@ -164,10 +168,10 @@ simultaneously to work out the right action to take.
 Using the decorators with other HTTP methods
 ============================================
 
-The ``condition`` decorator is useful for more than only ``GET`` and
-``HEAD`` requests (``HEAD`` requests are the same as ``GET`` in this
-situation). It can also be used to provide checking for ``POST``,
-``PUT`` and ``DELETE`` requests. In these situations, the idea isn't to return
+The ``condition`` decorator is useful for more than only ``GET``, ``HEAD`` and
+``QUERY`` requests (``HEAD`` and ``QUERY`` requests are the same as ``GET`` in
+this situation). It can also be used to provide checking for ``POST``, ``PUT``
+and ``DELETE`` requests. In these situations, the idea isn't to return
 a "not modified" response, but to tell the client that the resource they are
 trying to change has been altered in the meantime.
 
@@ -194,21 +198,27 @@ every time.
 .. admonition:: Validator headers with non-safe request methods
 
     The ``condition`` decorator only sets validator headers (``ETag`` and
-    ``Last-Modified``) for safe HTTP methods, i.e. ``GET`` and ``HEAD``. If you
-    wish to return them in other cases, set them in your view. See
-    :rfc:`9110#section-9.3.4` to learn about the distinction between setting a
-    validator header in response to requests made with ``PUT`` versus ``POST``.
+    ``Last-Modified``) for safe HTTP methods, i.e. ``GET``, ``HEAD`` and
+    ``QUERY``. If you wish to return them in other cases, set them in your
+    view. See :rfc:`9110#section-9.3.4` to learn about the distinction between
+    setting a validator header in response to requests made with ``PUT`` versus
+    ``POST``.
 
 Comparison with middleware conditional processing
 =================================================
 
-Django provides conditional ``GET`` handling via
+Django provides conditional ``GET`` and ``QUERY`` handling via
 :class:`django.middleware.http.ConditionalGetMiddleware`. While being suitable
 for many situations, the middleware has limitations for advanced usage:
 
 * It's applied globally to all views in your project.
 * It doesn't save you from generating the response, which may be expensive.
-* It's only appropriate for HTTP ``GET`` requests.
+* It's only appropriate for HTTP ``GET`` and ``QUERY`` requests.
+
+.. versionchanged:: 6.2
+
+    Support for the ``QUERY`` method was added to
+    :class:`~django.middleware.http.ConditionalGetMiddleware`.
 
 You should choose the most appropriate tool for your particular problem here.
 If you have a way to compute ETags and modification times quickly and if some
diff --git a/docs/topics/http/decorators.txt b/docs/topics/http/decorators.txt
index 360e2439..07145d8f 100644
--- a/docs/topics/http/decorators.txt
+++ b/docs/topics/http/decorators.txt
@@ -43,10 +43,14 @@ a :class:`django.http.HttpResponseNotAllowed` if the conditions are not met.
 
 .. function:: require_safe()
 
-    Decorator to require that a view only accepts the GET and HEAD methods.
-    These methods are commonly considered "safe" because they should not have
-    the significance of taking an action other than retrieving the requested
-    resource.
+    Decorator to require that a view only accepts the GET, HEAD, and QUERY
+    methods. These methods are commonly considered "safe" because they should
+    not have the significance of taking an action other than retrieving the
+    requested result.
+
+    .. versionchanged:: 6.2
+
+        The ``QUERY`` method was added to the accepted methods.
 
     .. note::
         Web servers should automatically strip the content of responses to HEAD
diff --git a/docs/topics/testing/advanced.txt b/docs/topics/testing/advanced.txt
index 6a334f08..dad15780 100644
--- a/docs/topics/testing/advanced.txt
+++ b/docs/topics/testing/advanced.txt
@@ -22,7 +22,11 @@ restricted subset of the test client API:
 * It only has access to the HTTP methods :meth:`~Client.get`,
   :meth:`~Client.post`, :meth:`~Client.put`,
   :meth:`~Client.delete`, :meth:`~Client.head`,
-  :meth:`~Client.options`, and :meth:`~Client.trace`.
+  :meth:`~Client.options`, :meth:`~Client.trace`, and :meth:`~Client.query`.
+
+  .. versionchanged:: 6.2
+
+      The ``query()`` method was added.
 
 * These methods accept all the same arguments *except* for
   ``follow``. Since this is just a factory for producing
diff --git a/docs/topics/testing/tools.txt b/docs/topics/testing/tools.txt
index a51e0514..16b6f77e 100644
--- a/docs/topics/testing/tools.txt
+++ b/docs/topics/testing/tools.txt
@@ -277,7 +277,7 @@ Use the ``django.test.Client`` class to make requests.
         :class:`~django.core.serializers.json.DjangoJSONEncoder` by default,
         and can be overridden by providing a ``json_encoder`` argument to
         :class:`Client`. This serialization also happens for :meth:`put`,
-        :meth:`patch`, and :meth:`delete` requests.
+        :meth:`patch`, :meth:`delete`, and :meth:`query` requests.
 
         If you provide any other ``content_type`` (e.g. :mimetype:`text/xml`
         for an XML payload), the contents of ``data`` are sent as-is in the
@@ -409,6 +409,22 @@ Use the ``django.test.Client`` class to make requests.
         The ``follow``, ``secure``, ``headers``, ``query_params``, and
         ``extra`` parameters act the same as for :meth:`Client.get`.
 
+    .. method:: Client.query(path, data='', content_type='application/octet-stream', follow=False, secure=False, *, headers=None, query_params=None, **extra)
+
+        .. versionadded:: 6.2
+
+        Makes a :rfc:`QUERY <10008#section-2>` request on the provided ``path``
+        and returns a ``Response`` object.
+
+        When ``data`` is provided, it is used as the request body, and
+        a ``Content-Type`` header is set to ``content_type``. The
+        ``content_type`` must match the data format, as :rfc:`RFC 10008
+        <10008#section-2>` requires servers to reject requests with a
+        missing or inconsistent ``Content-Type``.
+
+        The ``follow``, ``secure``, ``headers``, ``query_params``, and
+        ``extra`` parameters act the same as for :meth:`Client.get`.
+
     .. method:: Client.trace(path, follow=False, secure=False, *, headers=None, query_params=None, **extra)
 
         Makes a TRACE request on the provided ``path`` and returns a
diff --git a/tests/admin_views/tests.py b/tests/admin_views/tests.py
index 6bc9050a..4cff14d3 100644
--- a/tests/admin_views/tests.py
+++ b/tests/admin_views/tests.py
@@ -325,6 +325,19 @@ class AdminViewBasicTest(AdminViewBasicTestCase):
         self.assertIsInstance(response, TemplateResponse)
         self.assertEqual(response.status_code, 200)
 
+    def test_basic_add_QUERY(self):
+        """
+        QUERY on the add_view renders the form like GET, without opening a
+        transaction.
+        """
+        section_count = Section.objects.count()
+        with mock.patch("django.contrib.admin.options.transaction.atomic") as atomic:
+            response = self.client.query(reverse("admin:admin_views_section_add"))
+        atomic.assert_not_called()
+        self.assertIsInstance(response, TemplateResponse)
+        self.assertEqual(response.status_code, 200)
+        self.assertEqual(Section.objects.count(), section_count)
+
     def test_add_with_GET_args(self):
         response = self.client.get(
             reverse("admin:admin_views_section_add"), {"name": "My Section"}
diff --git a/tests/conditional_processing/tests.py b/tests/conditional_processing/tests.py
index 6b1f4b5b..2c5fa9b9 100644
--- a/tests/conditional_processing/tests.py
+++ b/tests/conditional_processing/tests.py
@@ -18,7 +18,7 @@ class ConditionalGet(SimpleTestCase):
     def assertFullResponse(self, response, check_last_modified=True, check_etag=True):
         self.assertEqual(response.status_code, 200)
         self.assertEqual(response.content, FULL_RESPONSE.encode())
-        if response.request["REQUEST_METHOD"] in ("GET", "HEAD"):
+        if response.request["REQUEST_METHOD"] in ("GET", "HEAD", "QUERY"):
             if check_last_modified:
                 self.assertEqual(response.headers["Last-Modified"], LAST_MODIFIED_STR)
             if check_etag:
@@ -247,6 +247,23 @@ class ConditionalGet(SimpleTestCase):
         response = self.client.head("/condition/")
         self.assertNotModified(response)
 
+    def test_query_if_modified_since(self):
+        self.client.defaults["HTTP_IF_MODIFIED_SINCE"] = LAST_MODIFIED_STR
+        self.assertNotModified(self.client.query("/condition/"))
+        self.client.defaults["HTTP_IF_MODIFIED_SINCE"] = EXPIRED_LAST_MODIFIED_STR
+        self.assertFullResponse(self.client.query("/condition/"))
+
+    def test_query_if_none_match(self):
+        self.client.defaults["HTTP_IF_NONE_MATCH"] = ETAG
+        self.assertNotModified(self.client.query("/condition/"))
+        self.client.defaults["HTTP_IF_NONE_MATCH"] = EXPIRED_ETAG
+        self.assertFullResponse(self.client.query("/condition/"))
+
+    def test_query_if_unmodified_since(self):
+        self.client.defaults["HTTP_IF_UNMODIFIED_SINCE"] = EXPIRED_LAST_MODIFIED_STR
+        response = self.client.query("/condition/")
+        self.assertEqual(response.status_code, 412)
+
     def test_unquoted(self):
         """
         The same quoted ETag should be set on the header regardless of whether
diff --git a/tests/csrf_tests/tests.py b/tests/csrf_tests/tests.py
index 91b10461..8887ff23 100644
--- a/tests/csrf_tests/tests.py
+++ b/tests/csrf_tests/tests.py
@@ -500,6 +500,14 @@ class CsrfViewMiddlewareTestMixin(CsrfFunctionTestMixin):
             resp = mw.process_view(req, post_form_view, (), {})
         self.assertForbiddenReason(resp, cm, REASON_NO_CSRF_COOKIE)
 
+    def test_query_accepted(self):
+        """
+        The HTTP QUERY method is safe (RFC 10008) and isn't CSRF protected.
+        """
+        req = self._get_request(method="QUERY")
+        mw = CsrfViewMiddleware(post_form_view)
+        self.assertIsNone(mw.process_view(req, post_form_view, (), {}))
+
     def test_put_and_delete_allowed(self):
         """
         HTTP PUT and DELETE can get through with X-CSRFToken and a cookie.
diff --git a/tests/decorators/test_http.py b/tests/decorators/test_http.py
index 2e6456a7..4c18e33a 100644
--- a/tests/decorators/test_http.py
+++ b/tests/decorators/test_http.py
@@ -42,6 +42,8 @@ class RequireHttpMethodsTest(SimpleTestCase):
         self.assertIs(type(my_view(request)), HttpResponseNotAllowed)
         request.method = "DELETE"
         self.assertIs(type(my_view(request)), HttpResponseNotAllowed)
+        request.method = "QUERY"
+        self.assertIs(type(my_view(request)), HttpResponseNotAllowed)
 
     async def test_require_http_methods_methods_async_view(self):
         @require_http_methods(["GET", "PUT"])
@@ -59,6 +61,8 @@ class RequireHttpMethodsTest(SimpleTestCase):
         self.assertIs(type(await my_view(request)), HttpResponseNotAllowed)
         request.method = "DELETE"
         self.assertIs(type(await my_view(request)), HttpResponseNotAllowed)
+        request.method = "QUERY"
+        self.assertIs(type(await my_view(request)), HttpResponseNotAllowed)
 
 
 class RequireSafeDecoratorTest(SimpleTestCase):
@@ -72,6 +76,8 @@ class RequireSafeDecoratorTest(SimpleTestCase):
         self.assertIs(type(my_safe_view(request)), HttpResponse)
         request.method = "HEAD"
         self.assertIs(type(my_safe_view(request)), HttpResponse)
+        request.method = "QUERY"
+        self.assertIs(type(my_safe_view(request)), HttpResponse)
         request.method = "POST"
         self.assertIs(type(my_safe_view(request)), HttpResponseNotAllowed)
         request.method = "PUT"
@@ -89,6 +95,8 @@ class RequireSafeDecoratorTest(SimpleTestCase):
         self.assertIs(type(await async_view(request)), HttpResponse)
         request.method = "HEAD"
         self.assertIs(type(await async_view(request)), HttpResponse)
+        request.method = "QUERY"
+        self.assertIs(type(await async_view(request)), HttpResponse)
         request.method = "POST"
         self.assertIs(type(await async_view(request)), HttpResponseNotAllowed)
         request.method = "PUT"
diff --git a/tests/generic_views/test_base.py b/tests/generic_views/test_base.py
index b1179ebe..b86acbbb 100644
--- a/tests/generic_views/test_base.py
+++ b/tests/generic_views/test_base.py
@@ -31,6 +31,11 @@ class PostOnlyView(View):
         return HttpResponse("This view only accepts POST")
 
 
+class QueryView(View):
+    def query(self, request):
+        return HttpResponse(request.body)
+
+
 class CustomizableView(SimpleView):
     parameter = {}
 
@@ -136,6 +141,23 @@ class ViewTest(LoggingAssertionMixin, SimpleTestCase):
         response = PostOnlyView.as_view()(self.rf.head("/"))
         self.assertEqual(response.status_code, 405)
 
+    def test_query(self):
+        """
+        A view supplying a query() method responds to QUERY with the query
+        content available as request.body.
+        """
+        response = QueryView.as_view()(self.rf.query("/", data=b"q=django"))
+        self.assertEqual(response.status_code, 200)
+        self.assertEqual(response.content, b"q=django")
+
+    def test_query_not_allowed(self):
+        """
+        A view supplying no query() method responds to QUERY with HTTP 405.
+        """
+        response = SimpleView.as_view()(self.rf.query("/"))
+        self.assertEqual(response.status_code, 405)
+        self.assertNotIn("QUERY", response.headers["Allow"])
+
     def test_get_and_post(self):
         """
         Test a view which only allows both GET and POST.
@@ -572,6 +594,12 @@ class RedirectViewTest(LoggingAssertionMixin, SimpleTestCase):
         self.assertEqual(response.status_code, 302)
         self.assertEqual(response.url, "/bar/")
 
+    def test_redirect_QUERY(self):
+        "Default is a temporary redirect"
+        response = RedirectView.as_view(url="/bar/")(self.rf.query("/foo/"))
+        self.assertEqual(response.status_code, 302)
+        self.assertEqual(response.url, "/bar/")
+
     def test_redirect_when_meta_contains_no_query_string(self):
         "regression for #16705"
         # we can't use self.rf.get because it always sets QUERY_STRING
diff --git a/tests/middleware/tests.py b/tests/middleware/tests.py
index f2092e10..56edf627 100644
--- a/tests/middleware/tests.py
+++ b/tests/middleware/tests.py
@@ -114,8 +114,8 @@ class CommonMiddlewareTest(SimpleTestCase):
     def test_append_slash_no_redirect_in_DEBUG(self):
         """
         While in debug mode, an exception is raised with a warning
-        when a failed attempt is made to DELETE, POST, PUT, or PATCH to an URL
-        which would normally be redirected to a slashed version.
+        when a failed attempt is made to DELETE, POST, PUT, PATCH, or QUERY to
+        an URL which would normally be redirected to a slashed version.
         """
         msg = "maintaining %s data. Change your form to point to testserver/slash/"
         request = self.rf.get("/slash")
@@ -133,6 +133,9 @@ class CommonMiddlewareTest(SimpleTestCase):
         request = self.rf.delete("/slash")
         with self.assertRaisesMessage(RuntimeError, msg % request.method):
             CommonMiddleware(get_response_404)(request)
+        request = self.rf.query("/slash")
+        with self.assertRaisesMessage(RuntimeError, msg % request.method):
+            CommonMiddleware(get_response_404)(request)
 
     @override_settings(APPEND_SLASH=False)
     def test_append_slash_disabled(self):
@@ -796,6 +799,17 @@ class ConditionalGetMiddlewareTest(SimpleTestCase):
         self.assertNotIn("ETag", conditional_get_response)
 
 
+class ConditionalQueryMiddlewareTest(ConditionalGetMiddlewareTest):
+    """
+    ConditionalGetMiddleware handles a QUERY request (RFC 10008) the same way
+    as a GET request.
+    """
+
+    def setUp(self):
+        super().setUp()
+        self.req = self.request_factory.query("/")
+
+
 class XFrameOptionsMiddlewareTest(SimpleTestCase):
     """
     Tests for the X-Frame-Options clickjacking prevention middleware.
diff --git a/tests/test_client/tests.py b/tests/test_client/tests.py
index 0437bc4b..6d6feffd 100644
--- a/tests/test_client/tests.py
+++ b/tests/test_client/tests.py
@@ -161,7 +161,7 @@ class ClientTest(TestCase):
 
     def test_json_serialization(self):
         """The test client serializes JSON data."""
-        methods = ("post", "put", "patch", "delete")
+        methods = ("post", "put", "patch", "delete", "query")
         tests = (
             ({"value": 37}, {"value": 37}),
             ([37, True], [37, True]),
@@ -201,6 +201,13 @@ class ClientTest(TestCase):
         self.assertEqual(response.context["data"], "{'foo': 'bar'}")
         self.assertEqual(response.context["Content-Length"], "14")
 
+    def test_query(self):
+        response = self.client.query("/query_view/", data="q=django")
+        self.assertEqual(response.status_code, 200)
+        self.assertEqual(response.templates[0].name, "QUERY Template")
+        self.assertEqual(response.context["data"], "q=django")
+        self.assertEqual(response.context["Content-Type"], "application/octet-stream")
+
     def test_trace(self):
         """TRACE a view"""
         response = self.client.trace("/trace_view/")
@@ -356,7 +363,17 @@ class ClientTest(TestCase):
         """
         A 307 or 308 redirect preserves the request method after the redirect.
         """
-        methods = ("get", "post", "head", "options", "put", "patch", "delete", "trace")
+        methods = (
+            "get",
+            "post",
+            "head",
+            "options",
+            "put",
+            "patch",
+            "delete",
+            "trace",
+            "query",
+        )
         codes = (307, 308)
         for method, code in itertools.product(methods, codes):
             with self.subTest(method=method, code=code):
@@ -369,7 +386,7 @@ class ClientTest(TestCase):
                 self.assertEqual(response.request["REQUEST_METHOD"], method.upper())
 
     def test_follow_307_and_308_preserves_query_string(self):
-        methods = ("post", "options", "put", "patch", "delete", "trace")
+        methods = ("post", "options", "put", "patch", "delete", "trace", "query")
         codes = (307, 308)
         for method, code in itertools.product(methods, codes):
             with self.subTest(method=method, code=code):
@@ -416,6 +433,16 @@ class ClientTest(TestCase):
                 )
                 self.assertContains(response, "a=b is the body")
 
+    def test_follow_307_and_308_preserves_query_body(self):
+        for code in (307, 308):
+            with self.subTest(code=code):
+                response = self.client.query(
+                    "/redirect_view_%s/?to=/query_view/" % code,
+                    data="a=b",
+                    follow=True,
+                )
+                self.assertContains(response, "a=b is the body")
+
     def test_follow_307_and_308_preserves_get_params(self):
         data = {"var": 30, "to": "/get_view/"}
         for code in (307, 308):
@@ -1086,6 +1113,7 @@ class ClientTest(TestCase):
             "head",
             "options",
             "trace",
+            "query",
         )
         for method in tests:
             with self.subTest(method=method):
@@ -1248,6 +1276,7 @@ class RequestFactoryTest(SimpleTestCase):
             "head",
             "options",
             "trace",
+            "query",
         )
         for method in tests:
             with self.subTest(method=method):
@@ -1304,6 +1333,7 @@ class AsyncClientTest(TestCase):
             "head",
             "options",
             "trace",
+            "query",
         )
         for method_name in tests:
             with self.subTest(method=method_name):
@@ -1327,6 +1357,10 @@ class AsyncClientTest(TestCase):
         response = await self.async_client.post("/post_view/", {"value": 37})
         self.assertContains(response, "Data received: 37 is the value.")
 
+    async def test_query_data(self):
+        response = await self.async_client.query("/query_view/", data="q=django")
+        self.assertContains(response, "Query received: q=django is the body.")
+
     async def test_body_read_on_get_data(self):
         response = await self.async_client.get("/post_view/")
         self.assertContains(response, "Viewing GET page.")
@@ -1341,6 +1375,7 @@ class AsyncClientTest(TestCase):
             "head",
             "options",
             "trace",
+            "query",
         )
         for method in tests:
             with self.subTest(method=method):
@@ -1365,6 +1400,7 @@ class AsyncRequestFactoryTest(SimpleTestCase):
             "head",
             "options",
             "trace",
+            "query",
         )
         for method_name in tests:
             with self.subTest(method=method_name):
@@ -1455,6 +1491,7 @@ class AsyncRequestFactoryTest(SimpleTestCase):
             "head",
             "options",
             "trace",
+            "query",
         )
         for method in tests:
             with self.subTest(method=method):
diff --git a/tests/test_client/urls.py b/tests/test_client/urls.py
index 96b9dc65..f38fba66 100644
--- a/tests/test_client/urls.py
+++ b/tests/test_client/urls.py
@@ -11,6 +11,7 @@ urlpatterns = [
     path("post_view/", views.post_view),
     path("post_then_get_view/", views.post_then_get_view),
     path("put_view/", views.put_view),
+    path("query_view/", views.query_view),
     path("trace_view/", views.trace_view),
     path("header_view/", views.view_with_header),
     path("raw_post_view/", views.raw_post_view),
diff --git a/tests/test_client/views.py b/tests/test_client/views.py
index 7bcc7dee..84d2a602 100644
--- a/tests/test_client/views.py
+++ b/tests/test_client/views.py
@@ -75,6 +75,21 @@ def put_view(request):
     return HttpResponse(t.render(c))
 
 
+def query_view(request):
+    if request.method == "QUERY":
+        t = Template("Query received: {{ data }} is the body.", name="QUERY Template")
+        c = Context(
+            {
+                "Content-Type": request.META["CONTENT_TYPE"],
+                "data": request.body.decode(),
+            }
+        )
+    else:
+        t = Template("Viewing GET page.", name="Empty GET Template")
+        c = Context()
+    return HttpResponse(t.render(c))
+
+
 def post_view(request):
     """A view that expects a POST, and returns a different template depending
     on whether any POST data is available

```
