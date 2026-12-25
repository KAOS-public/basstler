You review one change to the Python project django. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
django.template.base.Token.__init__
  1. newly, here: changes field django.template.base.Token.raw_contents
django.template.base.Lexer._raw_end_tag_re
django.template.base.Parser._multiline_block_tag_message (new function)
  2. newly, here: reads field lineno [maybe]; reads field raw_contents [maybe]
django.template.base.Parser.invalid_block_tag
  3. newly, here: reads field raw_contents [maybe]
  4. newly calls: django.template.base.Parser._multiline_block_tag_message
django.template.base.Parser.unclosed_block_tag
  5. newly, here: reads field raw_contents [maybe]
  6. newly calls: django.template.base.Parser._multiline_block_tag_message
django.template.defaulttags.partialdef_func
  7. no longer: reads field contents
django.template.loader_tags.do_block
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

Fixed #35899 -- Allowed multiline template tags.

Co-authored-by: tim-mccurrach <34194722+tim-mccurrach@users.noreply.github.com>

## Change

```diff
diff --git a/django/template/base.py b/django/template/base.py
index 85115fb6..fe19a91c 100644
--- a/django/template/base.py
+++ b/django/template/base.py
@@ -90,7 +90,7 @@ UNKNOWN_SOURCE = "<unknown source>"
 # Match BLOCK_TAG_*, VARIABLE_TAG_*, and COMMENT_TAG_* tags and capture the
 # entire tag, including start/end delimiters. Using re.compile() is faster
 # than instantiating SimpleLazyObject with _lazy_re_compile().
-tag_re = re.compile(r"({%.*?%}|{{.*?}}|{#.*?#})")
+tag_re = re.compile(r"({%[\s\S]*?%}|{{.*?}}|{#.*?#})")
 
 logger = logging.getLogger("django.template")
 
@@ -257,11 +257,16 @@ class Template:
         source_lines = []
         before = during = after = ""
         for num, next in enumerate(linebreak_iter(self.source)):
-            if start >= upto and end <= next:
+            if start >= upto and start < next:
                 line = num
                 before = self.source[upto:start]
                 during = self.source[start:end]
-                after = self.source[end:next]
+                after_end = self.source.find("\n", end)
+                if after_end == -1:
+                    after_end = len(self.source)
+                else:
+                    after_end += 1
+                after = self.source[end:after_end]
             source_lines.append((num, self.source[upto:next]))
             upto = next
         total = len(source_lines)
@@ -357,7 +362,14 @@ def linebreak_iter(template_source):
 
 
 class Token:
-    def __init__(self, token_type, contents, position=None, lineno=None):
+    def __init__(
+        self,
+        token_type,
+        contents,
+        position=None,
+        lineno=None,
+        raw_contents=None,
+    ):
         """
         A token representing a string from the template.
 
@@ -375,11 +387,16 @@ class Token:
         lineno
             The line number the token appears on in the template source.
             This is used for traceback information and gettext files.
+
+        raw_contents
+            The original token raw contents, including its opening and closing
+            delimiters.
         """
         self.token_type = token_type
         self.contents = contents
         self.lineno = lineno
         self.position = position
+        self.raw_contents = raw_contents
 
     def __repr__(self):
         token_name = self.token_type.name.capitalize()
@@ -409,11 +426,10 @@ class Lexer:
         r"%s\s*(?:comment|verbatim)\b" % re.escape(BLOCK_TAG_START)
     )
     _comment_end_re = re.compile(
-        r"%s[^\S\n]*endcomment[^\S\n]*%s"
-        % (re.escape(BLOCK_TAG_START), re.escape(BLOCK_TAG_END))
+        r"%s\s*endcomment\s*%s" % (re.escape(BLOCK_TAG_START), re.escape(BLOCK_TAG_END))
     )
     _verbatim_end_re = re.compile(
-        r"%s[^\S\n]*endverbatim[^\S\n]*%s"
+        r"%s\s*endverbatim\s*%s"
         % (re.escape(BLOCK_TAG_START), re.escape(BLOCK_TAG_END))
     )
 
@@ -442,9 +458,10 @@ class Lexer:
             return self._comment_end_re
         if len(bits) == 1:
             return self._verbatim_end_re
-        end_content = re.escape("end" + token_string[2:-2].strip())
+        end_bits = ["endverbatim", *bits[1:]]
+        end_content = r"\s*".join(re.escape(bit) for bit in end_bits)
         return re.compile(
-            r"%s[^\S\n]*%s[^\S\n]*%s"
+            r"%s\s*%s\s*%s"
             % (
                 re.escape(BLOCK_TAG_START),
                 end_content,
@@ -520,7 +537,13 @@ class Lexer:
                 VARIABLE_TAG_START: TokenType.VAR,
                 COMMENT_TAG_START: TokenType.COMMENT,
             }
-            return Token(token_type_match[token_start], content, position, lineno)
+            return Token(
+                token_type_match[token_start],
+                content,
+                position,
+                lineno,
+                raw_contents=token_string if "\n" in token_string else None,
+            )
         return Token(TokenType.TEXT, token_string, position, lineno)
 
 
@@ -692,23 +715,46 @@ class Parser:
             e.token = token
         return e
 
+    def _multiline_block_tag_message(self, token, opening=False):
+        if token.raw_contents is None or "\n" not in token.raw_contents:
+            return ""
+
+        source = token.raw_contents
+        if len(source) > 200:
+            source = f"{source[:100]}[…]{source[-100:]}"
+
+        end_lineno = token.lineno + token.raw_contents.count("\n")
+        if opening:
+            message = (
+                f"\nThe opening tag spans lines {token.lineno}-{end_lineno}: "
+                f"{source!r}."
+            )
+        else:
+            message = (
+                f"\nDjango interpreted lines {token.lineno}-{end_lineno} as a single "
+                f"block tag: {source!r}."
+            )
+
+        return message + (
+            "\nIf the '{%' and '%}' sequences were intended as text, use "
+            "'{% templatetag openblock %}' and "
+            "'{% templatetag closeblock %}', respectively."
+        )
+
     def invalid_block_tag(self, token, command, parse_until=None):
         if parse_until:
-            raise self.error(
-                token,
-                "Invalid block tag on line %d: '%s', expected %s. Did you "
-                "forget to register or load this tag?"
-                % (
-                    token.lineno,
-                    command,
-                    get_text_list(["'%s'" % p for p in parse_until], "or"),
-                ),
+            expected = get_text_list(["'%s'" % p for p in parse_until], "or")
+            error_msg = (
+                f"Invalid block tag on line {token.lineno}: '{command}', "
+                f"expected {expected}. Did you forget to register or load this tag?"
             )
-        raise self.error(
-            token,
-            "Invalid block tag on line %d: '%s'. Did you forget to register "
-            "or load this tag?" % (token.lineno, command),
-        )
+        else:
+            error_msg = (
+                f"Invalid block tag on line {token.lineno}: '{command}'. "
+                "Did you forget to register or load this tag?"
+            )
+        error_msg += self._multiline_block_tag_message(token)
+        raise self.error(token, error_msg)
 
     def unclosed_block_tag(self, parse_until):
         command, token = self.command_stack.pop()
@@ -717,6 +763,7 @@ class Parser:
             command,
             ", ".join(parse_until),
         )
+        msg += self._multiline_block_tag_message(token, opening=True)
         raise self.error(token, msg)
 
     def next_token(self):
diff --git a/django/template/defaulttags.py b/django/template/defaulttags.py
index 56f0e592..fd799ab9 100644
--- a/django/template/defaulttags.py
+++ b/django/template/defaulttags.py
@@ -1247,7 +1247,7 @@ def partialdef_func(parser, token):
 
     nodelist = parser.parse(valid_endpartials)
     endpartial = parser.next_token()
-    if endpartial.contents not in valid_endpartials:
+    if " ".join(endpartial.split_contents()) not in valid_endpartials:
         parser.invalid_block_tag(endpartial, "endpartialdef", valid_endpartials)
 
     pos_close = getattr(endpartial, "position", None)
diff --git a/django/template/loader_tags.py b/django/template/loader_tags.py
index 3a0d054e..ccb8c8a6 100644
--- a/django/template/loader_tags.py
+++ b/django/template/loader_tags.py
@@ -237,7 +237,7 @@ def do_block(parser, token):
     # This check is kept for backwards-compatibility. See #3100.
     endblock = parser.next_token()
     acceptable_endblocks = ("endblock", "endblock %s" % block_name)
-    if endblock.contents not in acceptable_endblocks:
+    if " ".join(endblock.split_contents()) not in acceptable_endblocks:
         parser.invalid_block_tag(endblock, "endblock", acceptable_endblocks)
 
     return BlockNode(block_name, nodelist)
diff --git a/docs/ref/templates/language.txt b/docs/ref/templates/language.txt
index bcf4c26e..7220c6c2 100644
--- a/docs/ref/templates/language.txt
+++ b/docs/ref/templates/language.txt
@@ -202,6 +202,25 @@ some load external information into the template to be used by later variables.
 Some tags require beginning and ending tags (i.e. ``{% tag %} ... tag contents
 ... {% endtag %}``).
 
+Tags can span multiple lines, which can make tags with several arguments
+easier to read:
+
+.. code-block:: html+django
+
+    {% include
+        "blog/includes/article_card.html"
+        with
+            article=article
+            show_author=True
+            show_publication_date=True
+            extra_classes="featured-article"
+        only
+    %}
+
+.. versionchanged:: 6.2
+
+    Support for template tags spanning multiple lines was added.
+
 Django ships with about two dozen built-in template tags. You can read all
 about them in the :ref:`built-in tag reference <ref-templates-builtins-tags>`.
 To give you a taste of what's available, here are some of the more commonly
diff --git a/docs/releases/6.2.txt b/docs/releases/6.2.txt
index bb519474..5784c1b9 100644
--- a/docs/releases/6.2.txt
+++ b/docs/releases/6.2.txt
@@ -78,6 +78,28 @@ The query content is available as :attr:`HttpRequest.body
 responses. Conditional request processing with ``ETag`` or ``Last-Modified``
 validators is supported.
 
+Multiline template tags
+-----------------------
+
+The :class:`~django.template.backends.django.DjangoTemplates` backend now
+supports template tags spanning multiple lines. This can make tags with several
+arguments easier to read:
+
+.. code-block:: html+django
+
+    {% include
+        "blog/includes/article_card.html"
+        with
+            article=article
+            show_author=True
+            extra_classes="featured-article"
+        only
+    %}
+
+This change to template parsing may cause template errors or unexpected
+rendering in some existing templates. See
+:ref:`multiline-template-tags-compatibility` for details.
+
 Adopting calendar versioning
 ----------------------------
 
@@ -335,6 +357,37 @@ Validators
 Backwards incompatible changes in 6.2
 =====================================
 
+.. _multiline-template-tags-compatibility:
+
+Multiline template tag parsing
+------------------------------
+
+Previously, ``{%`` and ``%}`` sequences on separate lines were treated as text.
+These may now be interpreted as a template tag. This can change the rendered
+output or raise a :exc:`~django.template.TemplateSyntaxError`. Use the
+:ttag:`templatetag` tag with ``openblock`` and ``closeblock`` to output these
+sequences as text.
+
+For example, previously the following was rendered as text:
+
+.. code-block:: text
+
+    This is the opening delimiter {%.
+    This is the closing delimiter %}.
+
+To preserve this output, use:
+
+.. code-block:: html+django
+
+    This is the opening delimiter {% templatetag openblock %}.
+    This is the closing delimiter {% templatetag closeblock %}.
+
+Whitespace within the names of named :ttag:`verbatim` tags is now treated as
+equivalent when matching closing tags. Previously, ``{% verbatim a   b %}``
+required ``{% endverbatim a   b %}`` to close it. It now also matches
+``{% endverbatim a b %}``, which may cause a verbatim block to end earlier than
+intended.
+
 Database backend API
 --------------------
 
diff --git a/tests/template_tests/syntax_tests/test_basic.py b/tests/template_tests/syntax_tests/test_basic.py
index 6f0ce2ea..712d8667 100644
--- a/tests/template_tests/syntax_tests/test_basic.py
+++ b/tests/template_tests/syntax_tests/test_basic.py
@@ -328,6 +328,152 @@ class BasicSyntaxTests(SimpleTestCase):
         )
         self.assertEqual(output, "foo bar")
 
+    @setup({"multiline_block_token": """
+                {% if
+                    foo
+                    or bar
+                %}a{%
+                    else
+                %}b{%
+                    endif
+                %}{% with a=3
+                     b='bar'|upper
+                     c=foo|upper
+                %}{{ a }} {{ b }} {{ c }}{% endwith %}
+            """})
+    def test_multiline_block_tags(self):
+        for context, expected_output in [
+            ({"foo": "cat", "bar": True}, "a3 BAR CAT"),
+            ({"foo": "cat", "bar": False}, "a3 BAR CAT"),
+            ({"foo": "", "bar": True}, "a3 BAR"),
+            ({"foo": "", "bar": False}, "b3 BAR"),
+        ]:
+            with self.subTest(context=context):
+                output = self.engine.render_to_string(
+                    "multiline_block_token", context
+                ).strip()
+                self.assertEqual(output, expected_output)
+
+    @setup({"newline_rendering": """
+              <p
+                data-test='{{% for item in item_list %}
+                  "{{ item }}": {"key": "value"},
+                {% endfor %}}'
+              ></p>
+            """})
+    def test_multiline_block_tag_between_literal_braces(self):
+        for context, contains_output in [
+            ({"item_list": []}, "data-test='{}'"),
+            ({"item_list": ["item_1"]}, '"item_1": {"key": "value"},'),
+        ]:
+            with self.subTest(context=context):
+                output = self.engine.render_to_string("newline_rendering", context)
+                self.assertIn(contains_output, output)
+
+    @setup({"unclosed_multiline_tag": "The open tag: {%\nif user %}"})
+    def test_unclosed_multiline_block_tag_error_suggests_templatetag(self):
+        msg = (
+            "Unclosed tag on line 1: 'if'. Looking for one of: elif, else, "
+            "endif.\n"
+            "The opening tag spans lines 1-2: '{%\\nif user %}'.\n"
+            "If the '{%' and '%}' sequences were intended as text, use "
+            "'{% templatetag openblock %}' and "
+            "'{% templatetag closeblock %}', respectively."
+        )
+        with self.assertRaisesMessage(TemplateSyntaxError, msg):
+            self.engine.render_to_string("unclosed_multiline_tag")
+
+    @setup(
+        {
+            "inside_block": (
+                "{% if user %}\n"
+                "<p>The open tag: {%</p>\n"
+                "<p>The close tag: %}</p>\n"
+                "{% endif %}"
+            ),
+        }
+    )
+    def test_multiline_block_tag_error_inside_block(self):
+        msg = (
+            "Invalid block tag on line 2: '</p>', expected 'elif', 'else' or "
+            "'endif'. Did you forget to register or load this tag?\n"
+            "Django interpreted lines 2-3 as a single block tag: "
+            "'{%</p>\\n<p>The close tag: %}'.\n"
+            "If the '{%' and '%}' sequences were intended as text, use "
+            "'{% templatetag openblock %}' and "
+            "'{% templatetag closeblock %}', respectively."
+        )
+        with self.assertRaisesMessage(TemplateSyntaxError, msg):
+            self.engine.render_to_string("inside_block")
+
+    @setup({"long_error": "{%" + ("a" * 150) + "\n" + ("b" * 150) + "%}"})
+    def test_multiline_block_tag_message_truncates_source(self):
+        command = "a" * 150
+        start = "a" * 98
+        end = "b" * 98
+        msg = (
+            f"Invalid block tag on line 1: {command!r}. Did you forget to "
+            "register or load this tag?\n"
+            "Django interpreted lines 1-2 as a single block tag: "
+            f"'{{%{start}[…]{end}%}}'.\n"
+            "If the '{%' and '%}' sequences were intended as text, use "
+            "'{% templatetag openblock %}' and "
+            "'{% templatetag closeblock %}', respectively."
+        )
+        with self.assertRaisesMessage(TemplateSyntaxError, msg):
+            self.engine.render_to_string("long_error")
+
+    @setup({"in_text": "<p>The open tag: {%</p>\n<p>The close tag: %}</p>"})
+    def test_multiline_block_tag_error_message(self):
+        msg = (
+            "Invalid block tag on line 1: '</p>'. Did you forget to register "
+            "or load this tag?\n"
+            "Django interpreted lines 1-2 as a single block tag: "
+            "'{%</p>\\n<p>The close tag: %}'.\n"
+            "If the '{%' and '%}' sequences were intended as text, use "
+            "'{% templatetag openblock %}' and "
+            "'{% templatetag closeblock %}', respectively."
+        )
+        with self.assertRaisesMessage(TemplateSyntaxError, msg):
+            self.engine.render_to_string("in_text")
+
+    def test_multiline_block_tag_debug_info(self):
+        engine = Engine(debug=True)
+        source = "<p>The open tag: {%</p>\n<p>The close tag: %}</p>"
+
+        with self.assertRaises(TemplateSyntaxError) as cm:
+            engine.from_string(source)
+
+        self.assertEqual(
+            cm.exception.template_debug["during"],
+            "{%</p>\n<p>The close tag: %}",
+        )
+        self.assertEqual(cm.exception.template_debug["line"], 1)
+        self.assertEqual(
+            cm.exception.template_debug["start"],
+            source.index("{%"),
+        )
+        self.assertEqual(
+            cm.exception.template_debug["end"],
+            source.index("%}") + 2,
+        )
+        self.assertEqual(cm.exception.template_debug["after"], "</p>")
+
+    @setup(
+        {
+            "escaped_block_tags": (
+                "<p>The open tag: {% templatetag openblock %}</p>\n"
+                "<p>The close tag: {% templatetag closeblock %}</p>"
+            ),
+        }
+    )
+    def test_block_tags_rendered_as_text(self):
+        output = self.engine.render_to_string("escaped_block_tags")
+        self.assertEqual(
+            output,
+            "<p>The open tag: {%</p>\n<p>The close tag: %}</p>",
+        )
+
     @setup({"template": "{% block content %}"})
     def test_unclosed_block(self):
         msg = "Unclosed tag on line 1: 'block'. Looking for one of: endblock."
diff --git a/tests/template_tests/syntax_tests/test_comment.py b/tests/template_tests/syntax_tests/test_comment.py
index 94ab750e..20a0df74 100644
--- a/tests/template_tests/syntax_tests/test_comment.py
+++ b/tests/template_tests/syntax_tests/test_comment.py
@@ -99,6 +99,11 @@ class CommentSyntaxTests(SimpleTestCase):
         output = self.engine.render_to_string("comment")
         self.assertEqual(output, "visible")
 
+    @setup({"comment": "{% comment %}content{%\nendcomment\n%}"})
+    def test_multiline_raw_block_closing_tags(self):
+        output = self.engine.render_to_string("comment")
+        self.assertEqual(output, "")
+
     @setup(
         {
             "comment": (
diff --git a/tests/template_tests/syntax_tests/test_named_endblock.py b/tests/template_tests/syntax_tests/test_named_endblock.py
index 7469a287..9230b29b 100644
--- a/tests/template_tests/syntax_tests/test_named_endblock.py
+++ b/tests/template_tests/syntax_tests/test_named_endblock.py
@@ -80,3 +80,13 @@ class NamedEndblockTests(SimpleTestCase):
     def test_namedendblocks07(self):
         output = self.engine.render_to_string("namedendblocks07")
         self.assertEqual(output, "1_2_3")
+
+    @setup({"namedendblock_multiline": """
+        {% block navheader %}header
+        {%
+            endblock
+            navheader
+        %}"""})
+    def test_namedendblock_multiline(self):
+        output = self.engine.render_to_string("namedendblock_multiline", {}).strip()
+        self.assertEqual(output, "header")
diff --git a/tests/template_tests/syntax_tests/test_partials.py b/tests/template_tests/syntax_tests/test_partials.py
index a2cd3ae9..79cc2775 100644
--- a/tests/template_tests/syntax_tests/test_partials.py
+++ b/tests/template_tests/syntax_tests/test_partials.py
@@ -287,7 +287,9 @@ class PartialTagTests(SimpleTestCase):
             "partialdef_opening_closing_name_mismatch": (
                 "{% partialdef testing-name %}TEST{% endpartialdef invalid %}"
             ),
-            "partialdef_invalid_name": gen_partial_template("with\nnewline"),
+            "partialdef_inline_without_parameters": gen_partial_template(
+                "with\nnewline"
+            ),
             "partialdef_extra_params": (
                 "{% partialdef testing-name inline extra %}TEST{% endpartialdef %}"
             ),
@@ -319,7 +321,11 @@ class PartialTagTests(SimpleTestCase):
                 "partialdef_opening_closing_name_mismatch",
                 "expected 'endpartialdef' or 'endpartialdef testing-name'.",
             ),
-            ("partialdef_invalid_name", "Invalid block tag on line 3: 'endpartialdef'"),
+            (
+                "partialdef_inline_without_parameters",
+                "The 'inline' argument does not have any parameters; "
+                "either use 'inline' or remove it completely.",
+            ),
             ("partialdef_extra_params", "'partialdef' tag takes at most 2 arguments"),
             (
                 "partialdef_duplicated_names",
@@ -495,15 +501,17 @@ class PartialTagTests(SimpleTestCase):
         }
     )
     def test_partial_with_syntax_error_exception_info(self):
-        with self.assertRaises(TemplateSyntaxError) as cm:
+        msg = (
+            'Malformed template tag at line 5: "endif\n'
+            "    <p>Missing closing tag above</p>\n"
+            '{% endpartialdef"'
+        )
+        with self.assertRaisesMessage(TemplateSyntaxError, msg) as cm:
             self.engine.get_template("partial_with_syntax_error")
 
-        self.assertIn("endif", str(cm.exception).lower())
-
         if self.engine.debug:
             exc_debug = cm.exception.template_debug
-
-            self.assertIn("endpartialdef", exc_debug["during"])
+            self.assertEqual("{% if user %}", exc_debug["during"])
             self.assertEqual(exc_debug["name"], "partial_with_syntax_error")
             self.assertIn("endif", exc_debug["message"].lower())
 
@@ -650,3 +658,20 @@ class PartialTagTests(SimpleTestCase):
         exception_value = str(traceback_data.get("exception_value", ""))
         self.assertIn("Invalid block tag", exception_value)
         self.assertIn("'endpartialdef outer'", str(cm.exception))
+
+    @setup(
+        {
+            "multiline_endpartialdef": (
+                "{% partialdef greeting %}"
+                "Hello!"
+                "{%\n"
+                "    endpartialdef\n"
+                "    greeting\n"
+                "%}"
+                "{% partial greeting %}"
+            ),
+        }
+    )
+    def test_multiline_named_closing_tag(self):
+        output = self.engine.render_to_string("multiline_endpartialdef")
+        self.assertEqual(output, "Hello!")
diff --git a/tests/template_tests/syntax_tests/test_verbatim.py b/tests/template_tests/syntax_tests/test_verbatim.py
index 2bb3c7b2..dc7f19a6 100644
--- a/tests/template_tests/syntax_tests/test_verbatim.py
+++ b/tests/template_tests/syntax_tests/test_verbatim.py
@@ -113,14 +113,17 @@ class VerbatimTagTests(SimpleTestCase):
             "\n{%\n{% endverbatim %}\n",
         )
 
+    @setup({"verbatim": "{% verbatim %}content{%\nendverbatim\n%}"})
+    def test_multiline_raw_block_closing_tags(self):
+        output = self.engine.render_to_string("verbatim")
+        self.assertEqual(output, "content")
+
     @setup(
         {"verbatim": "{% verbatim a  b %}{% endverbatim a b %}{% endverbatim a  b %}"}
     )
-    def test_named_verbatim_preserves_name_whitespace(self):
-        self.assertEqual(
-            self.engine.render_to_string("verbatim"),
-            "{% endverbatim a b %}",
-        )
+    def test_named_verbatim_name_whitespace_not_preserved(self):
+        with self.assertRaises(TemplateSyntaxError):
+            self.engine.render_to_string("verbatim")
 
     @setup(
         {
@@ -140,6 +143,22 @@ class VerbatimTagTests(SimpleTestCase):
         output = self.engine.render_to_string("verbatim")
         self.assertEqual(output, "\n{%\n")
 
+    @setup(
+        {
+            "verbatim": (
+                "{% verbatim example %}"
+                "content"
+                "{%\n"
+                "    endverbatim\n"
+                "    example\n"
+                "%}"
+            ),
+        }
+    )
+    def test_multiline_named_closing_tag(self):
+        output = self.engine.render_to_string("verbatim")
+        self.assertEqual(output, "content")
+
     @setup(
         {
             "no_spaces": "{%verbatim%}{{ x }}{%endverbatim%}",
diff --git a/tests/template_tests/test_base.py b/tests/template_tests/test_base.py
index 33a200c3..4b42296a 100644
--- a/tests/template_tests/test_base.py
+++ b/tests/template_tests/test_base.py
@@ -28,6 +28,15 @@ class LexerTestMixin:
         ]
         self.assertEqual(token_tuples, self.make_expected())
 
+    def test_tokenize_multiline_block(self):
+        template = "before\n{%\nif foo\n%}after"
+        token = self.lexer_class(template).tokenize()[1]
+
+        self.assertEqual(token.token_type, TokenType.BLOCK)
+        self.assertEqual(token.contents, "if foo")
+        self.assertEqual(token.lineno, 2)
+        self.assertEqual(token.raw_contents, "{%\nif foo\n%}")
+
     def make_expected(self):
         raise NotImplementedError("This method must be implemented by a subclass.")
 

```
