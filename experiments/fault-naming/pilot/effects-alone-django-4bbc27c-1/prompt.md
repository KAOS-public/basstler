You review one change to the Python project django. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
django.db.backends.base.operations.BaseDatabaseOperations.conditional_expression_supported_in_where_clause
  1. newly, here: reads field conditional [maybe]; reads field django.db.backends.base.operations.BaseDatabaseOperations.connection; reads field expression [maybe]; reads field features [maybe]; reads field has_native_boolean_field [maybe]
  2. newly calls: django.db.backends.base.operations.BaseDatabaseOperations.conditional_expression_supported_in_where_clause
django.db.models.lookups.Lookup.as_oracle
  3. newly, here: reads field conditional [maybe]
  4. newly calls: builtins.getattr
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

Fixed #36492 -- Restored exact boolean lookup against literals on SQLite.

Performance regression in 37e6c5b on SQLite. Just like MySQL, and presumably
Oracle, which don't have a native boolean type and incidently store booleans in
integer columns, indices on such columns cannot be used when explicit boolean
literal equalities are omitted.

Adapt the logic introduced by refs #32691 for MySQL to be used for all backends
that don't support native boolean fields instead of special casing MySQL,
SQLite, and Oracle in their own special way.

Note that review of this work surfaced that SQLite's query planner also cannot
make use of indices when dealing with expressions of form

   WHERE NOT (indexed_bool_field = false)

but that's a long standing problem unrelated to the restorative work performed
in this patch.

Thanks Klaas van Schelven for the report.

## Change

```diff
diff --git a/django/db/backends/base/features.py b/django/db/backends/base/features.py
index 6770c177..c9e78b57 100644
--- a/django/db/backends/base/features.py
+++ b/django/db/backends/base/features.py
@@ -78,6 +78,9 @@ class BaseDatabaseFeatures:
     # Does the backend ignore unnecessary ORDER BY clauses in subqueries?
     ignores_unnecessary_order_by_in_subqueries = True
 
+    # Is there a true datatype for boolean?
+    has_native_boolean_field = False
+
     # Is there a true datatype for uuid?
     has_native_uuid_field = False
 
diff --git a/django/db/backends/base/operations.py b/django/db/backends/base/operations.py
index 29ef7d93..db45d692 100644
--- a/django/db/backends/base/operations.py
+++ b/django/db/backends/base/operations.py
@@ -8,8 +8,10 @@ import sqlparse
 
 from django.conf import settings
 from django.db import NotSupportedError, models, transaction
-from django.db.models.expressions import Col
+from django.db.models import Exists, ExpressionWrapper, Lookup
+from django.db.models.expressions import Col, RawSQL
 from django.db.models.fields.composite import CompositePrimaryKey
+from django.db.models.sql.where import WhereNode
 from django.utils import timezone
 from django.utils.duration import duration_microseconds
 from django.utils.encoding import force_str
@@ -716,10 +718,25 @@ class BaseDatabaseOperations:
 
     def conditional_expression_supported_in_where_clause(self, expression):
         """
-        Return True, if the conditional expression is supported in the WHERE
-        clause.
-        """
-        return True
+        Return True, if the conditional expression is directly supported in the
+        WHERE clause.
+        """
+        # If the backend supports native boolean field it can accept any
+        # direct conditional expression usage.
+        if self.connection.features.has_native_boolean_field:
+            return True
+        # Most backends support direct EXISTS and lookups usage.
+        if isinstance(expression, (Exists, Lookup, WhereNode)):
+            return True
+        # Nested expression wrappers should be unwrapped.
+        if isinstance(expression, ExpressionWrapper) and expression.conditional:
+            return self.conditional_expression_supported_in_where_clause(
+                expression.expression
+            )
+        # Trust that direct usage of RawSQL can be used by itself.
+        if isinstance(expression, RawSQL) and expression.conditional:
+            return True
+        return False
 
     def combine_expression(self, connector, sub_expressions):
         """
diff --git a/django/db/backends/mysql/operations.py b/django/db/backends/mysql/operations.py
index 61fc9da3..7dee7078 100644
--- a/django/db/backends/mysql/operations.py
+++ b/django/db/backends/mysql/operations.py
@@ -3,7 +3,6 @@ import uuid
 from django.conf import settings
 from django.db.backends.base.operations import BaseDatabaseOperations
 from django.db.backends.utils import split_tzname_delta
-from django.db.models import Exists, ExpressionWrapper, Lookup
 from django.db.models.constants import OnConflict
 from django.utils import timezone
 from django.utils.encoding import force_str
@@ -393,19 +392,6 @@ class DatabaseOperations(BaseDatabaseOperations):
                 lookup = "JSON_UNQUOTE(%s)"
         return lookup
 
-    def conditional_expression_supported_in_where_clause(self, expression):
-        # MySQL ignores indexes with boolean fields unless they're compared
-        # directly to a boolean value.
-        if isinstance(expression, (Exists, Lookup)):
-            return True
-        if isinstance(expression, ExpressionWrapper) and expression.conditional:
-            return self.conditional_expression_supported_in_where_clause(
-                expression.expression
-            )
-        if getattr(expression, "conditional", False):
-            return False
-        return super().conditional_expression_supported_in_where_clause(expression)
-
     def on_conflict_suffix_sql(self, fields, on_conflict, update_fields, unique_fields):
         if on_conflict == OnConflict.UPDATE:
             conflict_suffix_sql = "ON DUPLICATE KEY UPDATE %(fields)s"
diff --git a/django/db/backends/oracle/operations.py b/django/db/backends/oracle/operations.py
index 802f27a3..d946e37f 100644
--- a/django/db/backends/oracle/operations.py
+++ b/django/db/backends/oracle/operations.py
@@ -6,14 +6,7 @@ from django.conf import settings
 from django.db import NotSupportedError
 from django.db.backends.base.operations import BaseDatabaseOperations
 from django.db.backends.utils import split_tzname_delta, strip_quotes, truncate_name
-from django.db.models import (
-    AutoField,
-    Exists,
-    ExpressionWrapper,
-    Lookup,
-)
-from django.db.models.expressions import RawSQL
-from django.db.models.sql.where import WhereNode
+from django.db.models import AutoField
 from django.utils import timezone
 from django.utils.encoding import force_bytes, force_str
 from django.utils.functional import cached_property
@@ -705,21 +698,6 @@ END;
             )
         return super().subtract_temporals(internal_type, lhs, rhs)
 
-    def conditional_expression_supported_in_where_clause(self, expression):
-        """
-        Oracle supports only EXISTS(...) or filters in the WHERE clause, others
-        must be compared with True.
-        """
-        if isinstance(expression, (Exists, Lookup, WhereNode)):
-            return True
-        if isinstance(expression, ExpressionWrapper) and expression.conditional:
-            return self.conditional_expression_supported_in_where_clause(
-                expression.expression
-            )
-        if isinstance(expression, RawSQL) and expression.conditional:
-            return True
-        return False
-
     def format_json_path_numeric_index(self, num):
         if num < 0:
             return "[last-%s]" % abs(num + 1)  # Indexing is zero-based.
diff --git a/django/db/backends/postgresql/features.py b/django/db/backends/postgresql/features.py
index d3fae82a..b4a25754 100644
--- a/django/db/backends/postgresql/features.py
+++ b/django/db/backends/postgresql/features.py
@@ -13,6 +13,7 @@ class DatabaseFeatures(BaseDatabaseFeatures):
     can_return_rows_from_bulk_insert = True
     can_return_rows_from_update = True
     has_real_datatype = True
+    has_native_boolean_field = True
     has_native_uuid_field = True
     has_native_duration_field = True
     has_native_json_field = True
diff --git a/django/db/models/lookups.py b/django/db/models/lookups.py
index 4c08999f..eef7bc93 100644
--- a/django/db/models/lookups.py
+++ b/django/db/models/lookups.py
@@ -151,11 +151,16 @@ class Lookup(Expression):
         # expression unless they're wrapped in a CASE WHEN.
         wrapped = False
         exprs = []
-        for expr in (self.lhs, self.rhs):
-            if connection.ops.conditional_expression_supported_in_where_clause(expr):
-                expr = Case(When(expr, then=True), default=False)
-                wrapped = True
-            exprs.append(expr)
+        if getattr(self.lhs, "conditional", False) and getattr(
+            self.rhs, "conditional", False
+        ):
+            for expr in (self.lhs, self.rhs):
+                if connection.ops.conditional_expression_supported_in_where_clause(
+                    expr
+                ):
+                    expr = Case(When(expr, then=True), default=False)
+                    wrapped = True
+                exprs.append(expr)
         lookup = type(self)(*exprs) if wrapped else self
         return lookup.as_sql(compiler, connection)
 
diff --git a/tests/lookup/tests.py b/tests/lookup/tests.py
index b154541e..9314fa05 100644
--- a/tests/lookup/tests.py
+++ b/tests/lookup/tests.py
@@ -2,7 +2,7 @@ import collections.abc
 from datetime import datetime
 from math import ceil
 from operator import attrgetter
-from unittest import mock, skipUnless
+from unittest import mock
 
 from django.core.exceptions import FieldError
 from django.db import connection, models
@@ -19,6 +19,7 @@ from django.db.models import (
     Value,
     When,
 )
+from django.db.models.expressions import RawSQL
 from django.db.models.functions import Abs, Cast, Length, Substr
 from django.db.models.lookups import (
     Exact,
@@ -29,7 +30,7 @@ from django.db.models.lookups import (
     LessThan,
     LessThanOrEqual,
 )
-from django.test import TestCase, skipUnlessDBFeature
+from django.test import TestCase, skipIfDBFeature, skipUnlessDBFeature
 from django.test.utils import ignore_warnings, isolate_apps, register_lookup
 from django.utils.deprecation import RemovedInDjango70Warning
 
@@ -1591,10 +1592,10 @@ class LookupTests(TestCase):
         with self.assertRaisesMessage(ValueError, msg):
             list(Article.objects.filter(author=Author.objects.all()[1:]))
 
-    @skipUnless(connection.vendor == "mysql", "MySQL-specific workaround.")
+    @skipIfDBFeature("has_native_boolean_field")
     def test_exact_booleanfield(self):
-        # MySQL ignores indexes with boolean fields unless they're compared
-        # directly to a boolean value.
+        # Most databases without a native boolean type ignore indexes on them
+        # unless they're compared directly to a literal value.
         product = Product.objects.create(name="Paper", qty_target=5000)
         Stock.objects.create(product=product, short=False, qty_available=5100)
         stock_1 = Stock.objects.create(product=product, short=True, qty_available=180)
@@ -1605,31 +1606,60 @@ class LookupTests(TestCase):
             str(qs.query),
         )
 
-    @skipUnless(connection.vendor == "mysql", "MySQL-specific workaround.")
+    @skipIfDBFeature("has_native_boolean_field")
     def test_exact_booleanfield_annotation(self):
-        # MySQL ignores indexes with boolean fields unless they're compared
-        # directly to a boolean value.
-        qs = Author.objects.annotate(
-            case=Case(
-                When(alias="a1", then=True),
-                default=False,
+        # Most databases without a native boolean type ignore indexes on them
+        # unless they're compared directly to a literal value.
+        product = Product.objects.create(name="Paper", qty_target=5000)
+        Stock.objects.create(product=product, short=False, qty_available=5100)
+        stock_1 = Stock.objects.create(product=product, short=True, qty_available=180)
+        qs = Stock.objects.annotate(
+            short_annotation=F("short"),
+        ).filter(short_annotation=True)
+        self.assertSequenceEqual(qs, [stock_1])
+        self.assertIn(" = True", str(qs.query))
+        # ExpressionWrapper should be unwrapped.
+        qs = Stock.objects.annotate(
+            short_wrapper=ExpressionWrapper(
+                F("short"),
                 output_field=BooleanField(),
             )
-        ).filter(case=True)
-        self.assertSequenceEqual(qs, [self.au1])
+        ).filter(short_wrapper=True)
+        self.assertSequenceEqual(qs, [stock_1])
         self.assertIn(" = True", str(qs.query))
-
+        # Q which resolve to WhereNode should not be compared to a boolean
+        # value as it's compatible by definition.
         qs = Author.objects.annotate(
-            wrapped=ExpressionWrapper(Q(alias="a1"), output_field=BooleanField()),
-        ).filter(wrapped=True)
+            node=Q(alias="a1"),
+        ).filter(node=True)
         self.assertSequenceEqual(qs, [self.au1])
-        self.assertIn(" = True", str(qs.query))
+        self.assertNotIn(" = True", str(qs.query))
         # EXISTS(...) shouldn't be compared to a boolean value.
         qs = Author.objects.annotate(
             exists=Exists(Author.objects.filter(alias="a1", pk=OuterRef("pk"))),
         ).filter(exists=True)
         self.assertSequenceEqual(qs, [self.au1])
         self.assertNotIn(" = True", str(qs.query))
+        # CASE shouldn't be compared to a boolean value.
+        qs = Author.objects.annotate(
+            case=Case(
+                When(alias="a1", then=True),
+                default=False,
+                output_field=BooleanField(),
+            )
+        ).filter(case=True)
+        self.assertSequenceEqual(qs, [self.au1])
+        self.assertEqual(str(qs.query).count(" = True"), 1)
+        # Conditional usage of RawSQL usage should not be compared to a boolean
+        # value.
+        queryset = Author.objects.all()
+        compiler = queryset.query.get_compiler(connection=connection)
+        sql, params = compiler.compile(Q(alias="a1").resolve_expression(queryset.query))
+        qs = Author.objects.alias(
+            raw=RawSQL(sql, params, BooleanField()),
+        ).filter(raw=True)
+        self.assertSequenceEqual(qs, [self.au1])
+        self.assertNotIn(" = True", str(qs.query))
 
     def test_custom_field_none_rhs(self):
         """

```
