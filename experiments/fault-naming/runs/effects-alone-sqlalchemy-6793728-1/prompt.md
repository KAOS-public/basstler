You review one change to the Python project sqlalchemy. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
sqlalchemy.orm.mapper.Mapper._insert_orm_defaults (new function)
  1. newly, here: reads field _default_scalar_value [maybe]; reads field default [maybe]; reads field key [maybe]; reads field name [maybe]; reads field sqlalchemy.orm.mapper.Mapper._cols_by_table; reads field sqlalchemy.orm.mapper.Mapper._columntoproperty; reads field table [maybe]
  2. newly, through what it calls: raises sqlalchemy.orm.exc.UnmappedColumnError [through __missing__]
  3. newly calls: sqlalchemy.orm.mapper._ColumnMapping.__missing__
sqlalchemy.orm.persistence._set_insert_value (new function)
  4. newly, here: changes argument params; changes argument value_params; raises builtins.IndexError or a subclass [maybe]; reads field __clause_element__ [maybe]; reads field key [maybe]
  5. newly calls: builtins.hasattr
sqlalchemy.orm.persistence._collect_insert_commands
  6. newly, here: reads field _insert_orm_defaults [maybe]
  7. newly calls: sqlalchemy.orm.persistence._set_insert_value
  8. no longer calls: builtins.hasattr; builtins.isinstance
sqlalchemy.orm.persistence._postfetch
  9. newly, here: reads field _insert_orm_defaults [maybe]
sqlalchemy.sql.schema.ColumnDefault.compare (new function)
  10. newly, here: reads field __class__ [maybe]; reads field sqlalchemy.sql.schema.DefaultGenerator.for_update; reads field sqlalchemy.sql.schema._InsertSentinelColumnDefault.for_update
  11. newly, through what it calls: raises builtins.NotImplementedError [through compare_argument]
  12. newly calls: sqlalchemy.sql.schema.CallableColumnDefault._given_arg; sqlalchemy.sql.schema.CallableColumnDefault.compare_argument; sqlalchemy.sql.schema.ColumnDefault._given_arg; sqlalchemy.sql.schema.ColumnDefault.compare_argument; sqlalchemy.sql.schema.ColumnElementColumnDefault.compare_argument; sqlalchemy.sql.schema.ScalarElementColumnDefault.compare_argument; sqlalchemy.sql.schema._InsertSentinelColumnDefault.compare_argument
sqlalchemy.sql.schema.ColumnDefault.compare_argument (new function)
  13. newly, here: raises builtins.NotImplementedError
  14. newly calls: builtins.NotImplementedError
sqlalchemy.sql.schema.ColumnDefault._given_arg (new function)
  15. newly, here: reads field sqlalchemy.sql.schema.ColumnDefault.arg; reads field sqlalchemy.sql.schema._InsertSentinelColumnDefault.arg
sqlalchemy.sql.schema.ScalarElementColumnDefault.compare_argument (new function)
  16. newly, here: reads field sqlalchemy.sql.schema.ScalarElementColumnDefault.arg
  17. newly calls: builtins.bool; builtins.callable
sqlalchemy.sql.schema._InsertSentinelColumnDefault.compare_argument (new function)
sqlalchemy.sql.schema.ColumnElementColumnDefault.compare_argument (new function)
  18. newly, here: reads field sqlalchemy.sql.schema.ColumnElementColumnDefault.arg
sqlalchemy.sql.schema.CallableColumnDefault.__init__
  19. newly, here: changes field sqlalchemy.sql.schema.CallableColumnDefault._fn
sqlalchemy.sql.schema.CallableColumnDefault._copy
  20. newly, here: reads field sqlalchemy.sql.schema.CallableColumnDefault._fn
  21. no longer: reads field sqlalchemy.sql.schema.CallableColumnDefault.arg
sqlalchemy.sql.schema.CallableColumnDefault.compare_argument (new function)
  22. newly, here: reads field sqlalchemy.sql.schema.CallableColumnDefault._fn
sqlalchemy.sql.schema.CallableColumnDefault._given_arg (new function)
  23. newly, here: reads field sqlalchemy.sql.schema.CallableColumnDefault._fn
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

flush dataclass defaults for use_existing_column

Fixed regression caused by #12168 where a mapped_column() using
use_existing_column along with default in an ORM mapped dataclass
would not persist the given default value.  As the existing Column
from the superclass table is mapped in this case, the default value
would not take effect for INSERT, and the default from the superclass
column, if any, would be used instead.  The unit of work now delivers
the dataclass default of an attribute that was never set to the
INSERT statement in those cases where the mapped Column does not
supply that same default, while the attribute continues to remain
un-set until the object is flushed, so that the behaviors established
by #12168 are maintained.

This includes a behavioral change for an attribute that is set to None
explicitly, which the ORM treats as the default case for a column that
has a default.  Such an attribute now receives the dataclass default of
the subclass, consistent with an attribute that was never set, where
previously the default of the superclass column would take effect.

Clarifies in the inheritance documentation that use_existing_column
maps the existing Column as is, and does not apply the arguments given
to mapped_column() to it.

Adds ColumnDefault.compare() and ColumnDefault.compare_argument() to
compare column defaults to each other and to a given default
argument.

Fixes: #13748
Change-Id: Ic26baefa29be91e81d3374be109545292e1b1469

## Change

```diff
diff --git a/doc/build/changelog/unreleased_21/13748.rst b/doc/build/changelog/unreleased_21/13748.rst
new file mode 100644
index 0000000..1606bd7
--- /dev/null
+++ b/doc/build/changelog/unreleased_21/13748.rst
@@ -0,0 +1,25 @@
+.. change::
+    :tags: bug, orm, regression
+    :tickets: 13748
+
+    Fixed regression caused by :ticket:`12168` where a
+    :func:`_orm.mapped_column` using
+    :paramref:`_orm.mapped_column.use_existing_column` along with
+    :paramref:`_orm.mapped_column.default` in an
+    :ref:`orm_declarative_native_dataclasses` mapping would not persist the
+    given default value.  As the existing :class:`_schema.Column` from the
+    superclass table is mapped in this case, the default value would not take
+    effect for INSERT, and the default from the superclass column, if any,
+    would be used instead.  The unit of work now delivers the dataclass
+    default of an attribute that was never set to the INSERT statement in
+    those cases where the mapped :class:`_schema.Column` does not supply that
+    same default, while the attribute continues to remain un-set until the
+    object is flushed, so that the behaviors established by :ticket:`12168`
+    are maintained.
+
+    This includes a behavioral change for an attribute that is set to ``None``
+    explicitly, which the ORM treats as the default case for a column that has
+    a default, as described at :ref:`session_forcing_null`.  Such an attribute
+    now receives the dataclass default of the subclass, consistent with an
+    attribute that was never set, where previously the default of the
+    superclass column would take effect.
diff --git a/doc/build/core/defaults.rst b/doc/build/core/defaults.rst
index f1e9aa7..2ce42cb 100644
--- a/doc/build/core/defaults.rst
+++ b/doc/build/core/defaults.rst
@@ -812,6 +812,7 @@ Default Objects API
 
 
 .. autoclass:: ColumnDefault
+    :members: compare, compare_argument
 
 
 .. autoclass:: DefaultClause
diff --git a/doc/build/orm/inheritance.rst b/doc/build/orm/inheritance.rst
index 7a19de9..d2c78f6 100644
--- a/doc/build/orm/inheritance.rst
+++ b/doc/build/orm/inheritance.rst
@@ -425,6 +425,38 @@ present, :func:`_orm.mapped_column` will map the column normally, adding it
 as one of the columns in the :class:`.Table` referenced by the
 ``Employee`` superclass.
 
+.. note::
+
+   When :paramref:`_orm.mapped_column.use_existing_column` takes effect and
+   the column is already present, additional :class:`_schema.Column`-level
+   arguments given to :func:`_orm.mapped_column` are silently ignored (this
+   does not apply to dataclass arguments; see the next tip).  It is therefore
+   usually a good idea to keep :class:`_schema.Column`-level arguments such
+   as :paramref:`_orm.mapped_column.insert_default` and
+   :paramref:`_orm.mapped_column.nullable` in agreement across each
+   :func:`_orm.mapped_column`, which a mixin, as illustrated further below,
+   accomplishes automatically.
+
+.. tip:: When using :ref:`orm_declarative_native_dataclasses`, the dataclass
+   default set up by :paramref:`_orm.mapped_column.default` still takes
+   effect for INSERT when the existing :class:`_schema.Column` is used.  Each
+   subclass maintains its own dataclass default independently, so that
+   above, if ``Engineer`` and ``Manager`` each established a different
+   :paramref:`_orm.mapped_column.default` for ``start_date``, an
+   ``Engineer`` object would INSERT the ``Engineer`` default and a
+   ``Manager`` object would INSERT the ``Manager`` default, even though both
+   share the single ``start_date`` column.
+
+   .. versionchanged:: 2.1.7 The system by which dataclass defaults are
+      delivered to the INSERT statement when
+      :paramref:`_orm.mapped_column.use_existing_column` maps an existing
+      :class:`_schema.Column` has been hardened.  This fixes a regression in
+      earlier 2.1 releases where the dataclass default of the subclass would
+      not be persisted, as well as a long-standing issue in the 2.0 series
+      where an attribute explicitly set to ``None`` would receive the default
+      of the superclass column rather than the dataclass default of the
+      subclass.
+
 
 .. versionadded:: 2.0.0b4 - Added :paramref:`_orm.mapped_column.use_existing_column`,
    which provides a 2.0-compatible means of mapping a column on an inheriting
diff --git a/lib/sqlalchemy/orm/mapper.py b/lib/sqlalchemy/orm/mapper.py
index b1ee666..669f3e4 100644
--- a/lib/sqlalchemy/orm/mapper.py
+++ b/lib/sqlalchemy/orm/mapper.py
@@ -2754,6 +2754,39 @@ class Mapper(
             for table, columns in self._cols_by_table.items()
         }
 
+    @HasMemoized.memoized_attribute
+    def _insert_orm_defaults(
+        self,
+    ) -> Mapping[FromClause, Sequence[Tuple[str, ColumnElement[Any], Any]]]:
+        """per table, (propkey, column, value) for ORM-level defaults on
+        column properties, i.e. dataclass defaults, which the column's own
+        default would not deliver to an INSERT.
+
+        Normally the ORM-level default is the same as the column's default.
+        They differ when the column is shared with another mapper, as is the
+        case for use_existing_column on single inheritance subclasses, #13748
+
+        """
+        return {
+            table: [
+                (prop.key, col, prop._default_scalar_value)
+                for col in columns
+                # None indicates no ORM-level default; a None value would
+                # be omitted from the INSERT in any case
+                if (prop := self._columntoproperty[col])._default_scalar_value
+                is not None
+                # skip if the column's own default already delivers the
+                # same value
+                and not (
+                    col.default is not None
+                    and col.default.compare_argument(
+                        prop._default_scalar_value
+                    )
+                )
+            ]
+            for table, columns in self._cols_by_table.items()
+        }
+
     @HasMemoized.memoized_attribute
     def _propkey_to_col(self):
         return {
diff --git a/lib/sqlalchemy/orm/persistence.py b/lib/sqlalchemy/orm/persistence.py
index 7037a6b..eabb386 100644
--- a/lib/sqlalchemy/orm/persistence.py
+++ b/lib/sqlalchemy/orm/persistence.py
@@ -322,6 +322,19 @@ def _organize_states_for_delete(base_mapper, states, uowtransaction):
         yield (state, dict_, mapper, connection, update_version_id)
 
 
+def _set_insert_value(col, value, params, value_params):
+    """Place a value for an INSERT into either ``value_params``, if it is a
+    SQL expression, or ``params``, if it is a plain value.
+
+    """
+    if hasattr(value, "__clause_element__"):
+        value_params[col] = value.__clause_element__()
+    elif isinstance(value, sql.ClauseElement):
+        value_params[col] = value
+    else:
+        params[col.key] = value
+
+
 def _collect_insert_commands(
     table,
     states_to_insert,
@@ -351,19 +364,19 @@ def _collect_insert_commands(
             col = propkey_to_col[propkey]
             if value is None and col not in eval_none and not render_nulls:
                 continue
-            elif not bulk and (
-                hasattr(value, "__clause_element__")
-                or isinstance(value, sql.ClauseElement)
-            ):
-                value_params[col] = (
-                    value.__clause_element__()
-                    if hasattr(value, "__clause_element__")
-                    else value
-                )
-            else:
+            elif bulk:
                 params[col.key] = value
+            else:
+                _set_insert_value(col, value, params, value_params)
 
         if not bulk:
+            # ORM-level defaults, i.e. dataclass defaults, for columns that
+            # have no value, where the column's own default does not
+            # deliver the value, #13748
+            for propkey, col, value in mapper._insert_orm_defaults[table]:
+                if col.key not in params and col not in value_params:
+                    _set_insert_value(col, value, params, value_params)
+
             # for all the columns that have no default and we don't have
             # a value and where "None" is not a special value, add
             # explicit None to the INSERT.   This is a legacy behavior
@@ -1659,6 +1672,18 @@ def _postfetch(
     ):
         prefetch_cols = list(prefetch_cols) + [mapper.version_id_col]
 
+    if not isupdate:
+        # ORM-level defaults that _collect_insert_commands delivered to the
+        # INSERT for attributes with no value are handled in the same way as
+        # prefetched column defaults, #13748
+        orm_default_cols = [
+            col
+            for pkey, col, _ in mapper._insert_orm_defaults[table]
+            if dict_.get(pkey) is None and params.get(col.key) is not None
+        ]
+        if orm_default_cols:
+            prefetch_cols = list(prefetch_cols) + orm_default_cols
+
     refresh_flush = bool(mapper.class_manager.dispatch.refresh_flush)
     if refresh_flush:
         load_evt_attrs = []
diff --git a/lib/sqlalchemy/sql/schema.py b/lib/sqlalchemy/sql/schema.py
index d6dede7..e7f7d4b 100644
--- a/lib/sqlalchemy/sql/schema.py
+++ b/lib/sqlalchemy/sql/schema.py
@@ -4148,6 +4148,43 @@ class ColumnDefault(DefaultGenerator, ABC):
 
         return object.__new__(cls)
 
+    def compare(self, other: ColumnDefault) -> bool:
+        """Compare this :class:`.ColumnDefault` to another
+        :class:`.ColumnDefault`.
+
+        Returns True if both objects are of the same type, both apply to
+        INSERT or both apply to UPDATE, and both represent the same default
+        as determined by :meth:`.ColumnDefault.compare_argument`.
+
+        .. versionadded:: 2.1.7
+
+        """
+        return (
+            self.__class__ is other.__class__
+            and self.for_update == other.for_update
+            and self.compare_argument(other._given_arg)
+        )
+
+    def compare_argument(self, argument: Any) -> bool:
+        """Compare the default represented by this :class:`.ColumnDefault`
+        to the given argument, in the form that would be passed to
+        :class:`.ColumnDefault` or :paramref:`_schema.Column.default`.
+
+        Returns True for a plain Python value that is equal to this
+        default's value, a SQL expression that compares as equal to this
+        default's expression using :meth:`_expression.ClauseElement.compare`,
+        or the same Python callable as this default's callable.
+
+        .. versionadded:: 2.1.7
+
+        """
+        raise NotImplementedError()
+
+    @property
+    def _given_arg(self) -> Any:
+        """the argument as it was passed to the constructor"""
+        return self.arg
+
     def __repr__(self) -> str:
         return f"{self.__class__.__name__}({self.arg!r})"
 
@@ -4171,6 +4208,13 @@ class ScalarElementColumnDefault(ColumnDefault):
             arg=self.arg, for_update=self.for_update
         )
 
+    def compare_argument(self, argument: Any) -> bool:
+        return self.arg is argument or (
+            not callable(argument)
+            and not isinstance(argument, ClauseElement)
+            and bool(self.arg == argument)
+        )
+
 
 class _InsertSentinelColumnDefault(ColumnDefault):
     """Default generator that's specific to the use of a "sentinel" column
@@ -4209,6 +4253,9 @@ class _InsertSentinelColumnDefault(ColumnDefault):
     def _copy(self) -> _InsertSentinelColumnDefault:
         return _InsertSentinelColumnDefault()
 
+    def compare_argument(self, argument: Any) -> bool:
+        return argument is None
+
 
 _SQLExprDefault = Union["ColumnElement[Any]", "TextClause"]
 
@@ -4237,6 +4284,11 @@ class ColumnElementColumnDefault(ColumnDefault):
             arg=self.arg, for_update=self.for_update
         )
 
+    def compare_argument(self, argument: Any) -> bool:
+        return isinstance(argument, ClauseElement) and self.arg.compare(
+            argument
+        )
+
     @util.memoized_property
     @util.preload_module("sqlalchemy.sql.functions")
     def _is_monotonic_fn(self) -> bool:
@@ -4269,16 +4321,29 @@ class CallableColumnDefault(ColumnDefault):
     arg: _CallableColumnDefaultProtocol
     has_arg = True
 
+    _fn: Union[_CallableColumnDefaultProtocol, Callable[[], Any]]
+
     def __init__(
         self,
         arg: Union[_CallableColumnDefaultProtocol, Callable[[], Any]],
         for_update: bool = False,
     ) -> None:
         self.for_update = for_update
+
+        # the callable as given, before it's possibly wrapped to accept
+        # a context
+        self._fn = arg
         self.arg = self._maybe_wrap_callable(arg)
 
     def _copy(self) -> CallableColumnDefault:
-        return CallableColumnDefault(arg=self.arg, for_update=self.for_update)
+        return CallableColumnDefault(arg=self._fn, for_update=self.for_update)
+
+    def compare_argument(self, argument: Any) -> bool:
+        return argument is self._fn
+
+    @property
+    def _given_arg(self) -> Any:
+        return self._fn
 
     def _maybe_wrap_callable(
         self, fn: Union[_CallableColumnDefaultProtocol, Callable[[], Any]]
diff --git a/test/orm/declarative/test_dc_transforms.py b/test/orm/declarative/test_dc_transforms.py
index 61e2878..87ade6b 100644
--- a/test/orm/declarative/test_dc_transforms.py
+++ b/test/orm/declarative/test_dc_transforms.py
@@ -18,6 +18,7 @@ from unittest import mock
 
 from sqlalchemy import BigInteger
 from sqlalchemy import Column
+from sqlalchemy import event
 from sqlalchemy import exc
 from sqlalchemy import ForeignKey
 from sqlalchemy import func
@@ -3456,6 +3457,319 @@ class UseDescriptorDefaultsTest(fixtures.TestBase, testing.AssertsCompiledSQL):
         else:
             eq_(mc.__dict__["data"], "default_status")
 
+    @testing.variation("parent_default", [True, False])
+    @testing.variation("use_attr_init", [True, False])
+    def test_use_existing_column_default(
+        self, dc_decl_base, parent_default, use_attr_init
+    ):
+        """test #13748"""
+
+        if use_attr_init:
+            attr_init_kw = {}
+        else:
+            attr_init_kw = {"init": False}
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+
+            if parent_default:
+                data: Mapped[str] = mapped_column(default="parent_default")
+            else:
+                data: Mapped[str] = mapped_column()
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[str] = mapped_column(
+                default="child_default",
+                use_existing_column=True,
+                **attr_init_kw,
+            )
+
+        is_(Child.__table__.c.data, Parent.__table__.c.data)
+
+        c1 = Child()
+        eq_(c1.data, "child_default")
+
+        if Child.use_descriptor_defaults:
+            assert "data" not in c1.__dict__
+        else:
+            eq_(c1.__dict__["data"], "child_default")
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            if parent_default:
+                sess.add(Parent())
+            else:
+                sess.add(Parent(data="parent_data"))
+            sess.add(c1)
+            sess.flush()
+
+            # value delivered to the INSERT is present after the flush,
+            # as is the case for column defaults
+            eq_(c1.__dict__["data"], "child_default")
+
+            sess.commit()
+
+            eq_(
+                sess.execute(
+                    select(Parent.type, Parent.data).order_by(Parent.type)
+                ).all(),
+                [
+                    ("child", "child_default"),
+                    (
+                        "parent",
+                        "parent_default" if parent_default else "parent_data",
+                    ),
+                ],
+            )
+
+    def test_use_existing_column_default_siblings(self, dc_decl_base):
+        """test #13748"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+
+        class A(Parent):
+            __mapper_args__ = {"polymorphic_identity": "a"}
+
+            data: Mapped[str] = mapped_column(
+                default="a_default", use_existing_column=True
+            )
+
+        class B(Parent):
+            __mapper_args__ = {"polymorphic_identity": "b"}
+
+            data: Mapped[str] = mapped_column(
+                default="b_default", use_existing_column=True
+            )
+
+        is_(A.__table__.c.data, B.__table__.c.data)
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            sess.add_all([A(), B()])
+            sess.commit()
+
+            eq_(
+                sess.execute(
+                    select(Parent.type, Parent.__table__.c.data).order_by(
+                        Parent.type
+                    )
+                ).all(),
+                [("a", "a_default"), ("b", "b_default")],
+            )
+
+    def test_use_existing_column_default_explicit_none(self, dc_decl_base):
+        """test #13748; None given for a use_existing_column attribute
+        with a default is omitted from the INSERT and the default takes
+        effect, as is the case for a column default"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+            data: Mapped[Optional[str]] = mapped_column(
+                default="parent_default"
+            )
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[Optional[str]] = mapped_column(
+                default="child_default", use_existing_column=True
+            )
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            p1 = Parent(data=None)
+            c1 = Child(data=None)
+            sess.add_all([p1, c1])
+            sess.flush()
+
+            eq_(
+                (p1.__dict__["data"], c1.__dict__["data"]),
+                (
+                    "parent_default",
+                    (
+                        "child_default"
+                        if Child.use_descriptor_defaults
+                        else "parent_default"
+                    ),
+                ),
+            )
+            sess.commit()
+
+            eq_(
+                sess.execute(
+                    select(Parent.type, Parent.__table__.c.data).order_by(
+                        Parent.type
+                    )
+                ).all(),
+                [
+                    (
+                        "child",
+                        (
+                            "child_default"
+                            if Child.use_descriptor_defaults
+                            else "parent_default"
+                        ),
+                    ),
+                    ("parent", "parent_default"),
+                ],
+            )
+
+    def test_use_existing_column_default_refresh_flush(self, dc_decl_base):
+        """test #13748; a default delivered to the INSERT for a
+        use_existing_column attribute is reported by the refresh_flush
+        event, as is the case for a column default, and an attribute given
+        a value is not"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+            data: Mapped[str] = mapped_column(default="parent_default")
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[str] = mapped_column(
+                default="child_default", use_existing_column=True
+            )
+
+        refreshed = []
+
+        @event.listens_for(Child, "refresh_flush")
+        def refresh_flush(target, flush_context, attrs):
+            refreshed.append((target, attrs))
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            c1 = Child()
+            c2 = Child(data="custom_data")
+            sess.add_all([c1, c2])
+            sess.flush()
+
+            eq_(
+                (c1.__dict__["data"], c2.__dict__["data"]),
+                ("child_default", "custom_data"),
+            )
+
+        if Child.use_descriptor_defaults:
+            eq_(refreshed, [(c1, ["data"])])
+        else:
+            eq_(refreshed, [])
+
+    def test_use_existing_column_default_merge(self, dc_decl_base):
+        """test #13748; the default delivered to INSERT for a
+        use_existing_column attribute does not override a persisted
+        value on merge, as established by #12168"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(
+                primary_key=True, autoincrement=False
+            )
+            type: Mapped[str] = mapped_column(init=False)
+            data: Mapped[str] = mapped_column(default="parent_default")
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[str] = mapped_column(
+                default="child_default", use_existing_column=True
+            )
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            c1 = Child(id=1, data="custom_data")
+            sess.add(c1)
+            sess.flush()
+
+            c2 = sess.merge(Child(id=1))
+            is_(c2, c1)
+
+            if Child.use_descriptor_defaults:
+                eq_(c2.data, "custom_data")
+            else:
+                # was overridden by the default in __dict__
+                eq_(c2.data, "child_default")
+
+            sess.commit()
+
+            eq_(
+                sess.scalar(select(Parent.__table__.c.data)),
+                (
+                    "custom_data"
+                    if Child.use_descriptor_defaults
+                    else "child_default"
+                ),
+            )
+
+    def test_column_property_default_persisted(self, dc_decl_base):
+        """test #13748; a dataclass default on column_property() is not
+        part of the Column, and is delivered to the INSERT"""
+
+        with expect_deprecated(
+            "The column_property.default parameter is deprecated"
+        ):
+
+            class MyClass(dc_decl_base):
+                __tablename__ = "a"
+
+                id: Mapped[int] = mapped_column(primary_key=True, init=False)
+                data: Mapped[str] = column_property(
+                    Column(String(50)), default="some_default"
+                )
+
+        is_(MyClass.__table__.c.data.default, None)
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            sess.add(MyClass())
+            sess.commit()
+
+            eq_(
+                sess.scalar(select(MyClass.__table__.c.data)),
+                "some_default",
+            )
+
     @testing.variation("use_attr_init", [True, False])
     def test_fk_set_scenario(self, dc_decl_base, use_attr_init):
         if use_attr_init:
diff --git a/test/orm/declarative/test_dc_transforms_future_anno_sync.py b/test/orm/declarative/test_dc_transforms_future_anno_sync.py
index e923c97..a28f4ea 100644
--- a/test/orm/declarative/test_dc_transforms_future_anno_sync.py
+++ b/test/orm/declarative/test_dc_transforms_future_anno_sync.py
@@ -27,6 +27,7 @@ from unittest import mock
 
 from sqlalchemy import BigInteger
 from sqlalchemy import Column
+from sqlalchemy import event
 from sqlalchemy import exc
 from sqlalchemy import ForeignKey
 from sqlalchemy import func
@@ -3473,6 +3474,319 @@ class UseDescriptorDefaultsTest(fixtures.TestBase, testing.AssertsCompiledSQL):
         else:
             eq_(mc.__dict__["data"], "default_status")
 
+    @testing.variation("parent_default", [True, False])
+    @testing.variation("use_attr_init", [True, False])
+    def test_use_existing_column_default(
+        self, dc_decl_base, parent_default, use_attr_init
+    ):
+        """test #13748"""
+
+        if use_attr_init:
+            attr_init_kw = {}
+        else:
+            attr_init_kw = {"init": False}
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+
+            if parent_default:
+                data: Mapped[str] = mapped_column(default="parent_default")
+            else:
+                data: Mapped[str] = mapped_column()
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[str] = mapped_column(
+                default="child_default",
+                use_existing_column=True,
+                **attr_init_kw,
+            )
+
+        is_(Child.__table__.c.data, Parent.__table__.c.data)
+
+        c1 = Child()
+        eq_(c1.data, "child_default")
+
+        if Child.use_descriptor_defaults:
+            assert "data" not in c1.__dict__
+        else:
+            eq_(c1.__dict__["data"], "child_default")
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            if parent_default:
+                sess.add(Parent())
+            else:
+                sess.add(Parent(data="parent_data"))
+            sess.add(c1)
+            sess.flush()
+
+            # value delivered to the INSERT is present after the flush,
+            # as is the case for column defaults
+            eq_(c1.__dict__["data"], "child_default")
+
+            sess.commit()
+
+            eq_(
+                sess.execute(
+                    select(Parent.type, Parent.data).order_by(Parent.type)
+                ).all(),
+                [
+                    ("child", "child_default"),
+                    (
+                        "parent",
+                        "parent_default" if parent_default else "parent_data",
+                    ),
+                ],
+            )
+
+    def test_use_existing_column_default_siblings(self, dc_decl_base):
+        """test #13748"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+
+        class A(Parent):
+            __mapper_args__ = {"polymorphic_identity": "a"}
+
+            data: Mapped[str] = mapped_column(
+                default="a_default", use_existing_column=True
+            )
+
+        class B(Parent):
+            __mapper_args__ = {"polymorphic_identity": "b"}
+
+            data: Mapped[str] = mapped_column(
+                default="b_default", use_existing_column=True
+            )
+
+        is_(A.__table__.c.data, B.__table__.c.data)
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            sess.add_all([A(), B()])
+            sess.commit()
+
+            eq_(
+                sess.execute(
+                    select(Parent.type, Parent.__table__.c.data).order_by(
+                        Parent.type
+                    )
+                ).all(),
+                [("a", "a_default"), ("b", "b_default")],
+            )
+
+    def test_use_existing_column_default_explicit_none(self, dc_decl_base):
+        """test #13748; None given for a use_existing_column attribute
+        with a default is omitted from the INSERT and the default takes
+        effect, as is the case for a column default"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+            data: Mapped[Optional[str]] = mapped_column(
+                default="parent_default"
+            )
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[Optional[str]] = mapped_column(
+                default="child_default", use_existing_column=True
+            )
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            p1 = Parent(data=None)
+            c1 = Child(data=None)
+            sess.add_all([p1, c1])
+            sess.flush()
+
+            eq_(
+                (p1.__dict__["data"], c1.__dict__["data"]),
+                (
+                    "parent_default",
+                    (
+                        "child_default"
+                        if Child.use_descriptor_defaults
+                        else "parent_default"
+                    ),
+                ),
+            )
+            sess.commit()
+
+            eq_(
+                sess.execute(
+                    select(Parent.type, Parent.__table__.c.data).order_by(
+                        Parent.type
+                    )
+                ).all(),
+                [
+                    (
+                        "child",
+                        (
+                            "child_default"
+                            if Child.use_descriptor_defaults
+                            else "parent_default"
+                        ),
+                    ),
+                    ("parent", "parent_default"),
+                ],
+            )
+
+    def test_use_existing_column_default_refresh_flush(self, dc_decl_base):
+        """test #13748; a default delivered to the INSERT for a
+        use_existing_column attribute is reported by the refresh_flush
+        event, as is the case for a column default, and an attribute given
+        a value is not"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(primary_key=True, init=False)
+            type: Mapped[str] = mapped_column(init=False)
+            data: Mapped[str] = mapped_column(default="parent_default")
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[str] = mapped_column(
+                default="child_default", use_existing_column=True
+            )
+
+        refreshed = []
+
+        @event.listens_for(Child, "refresh_flush")
+        def refresh_flush(target, flush_context, attrs):
+            refreshed.append((target, attrs))
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            c1 = Child()
+            c2 = Child(data="custom_data")
+            sess.add_all([c1, c2])
+            sess.flush()
+
+            eq_(
+                (c1.__dict__["data"], c2.__dict__["data"]),
+                ("child_default", "custom_data"),
+            )
+
+        if Child.use_descriptor_defaults:
+            eq_(refreshed, [(c1, ["data"])])
+        else:
+            eq_(refreshed, [])
+
+    def test_use_existing_column_default_merge(self, dc_decl_base):
+        """test #13748; the default delivered to INSERT for a
+        use_existing_column attribute does not override a persisted
+        value on merge, as established by #12168"""
+
+        class Parent(dc_decl_base):
+            __tablename__ = "parent"
+            __mapper_args__ = {
+                "polymorphic_on": "type",
+                "polymorphic_identity": "parent",
+            }
+
+            id: Mapped[int] = mapped_column(
+                primary_key=True, autoincrement=False
+            )
+            type: Mapped[str] = mapped_column(init=False)
+            data: Mapped[str] = mapped_column(default="parent_default")
+
+        class Child(Parent):
+            __mapper_args__ = {"polymorphic_identity": "child"}
+
+            data: Mapped[str] = mapped_column(
+                default="child_default", use_existing_column=True
+            )
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            c1 = Child(id=1, data="custom_data")
+            sess.add(c1)
+            sess.flush()
+
+            c2 = sess.merge(Child(id=1))
+            is_(c2, c1)
+
+            if Child.use_descriptor_defaults:
+                eq_(c2.data, "custom_data")
+            else:
+                # was overridden by the default in __dict__
+                eq_(c2.data, "child_default")
+
+            sess.commit()
+
+            eq_(
+                sess.scalar(select(Parent.__table__.c.data)),
+                (
+                    "custom_data"
+                    if Child.use_descriptor_defaults
+                    else "child_default"
+                ),
+            )
+
+    def test_column_property_default_persisted(self, dc_decl_base):
+        """test #13748; a dataclass default on column_property() is not
+        part of the Column, and is delivered to the INSERT"""
+
+        with expect_deprecated(
+            "The column_property.default parameter is deprecated"
+        ):
+
+            class MyClass(dc_decl_base):
+                __tablename__ = "a"
+
+                id: Mapped[int] = mapped_column(primary_key=True, init=False)
+                data: Mapped[str] = column_property(
+                    Column(String(50)), default="some_default"
+                )
+
+        is_(MyClass.__table__.c.data.default, None)
+
+        dc_decl_base.metadata.create_all(testing.db)
+
+        with Session(testing.db) as sess:
+            sess.add(MyClass())
+            sess.commit()
+
+            eq_(
+                sess.scalar(select(MyClass.__table__.c.data)),
+                "some_default",
+            )
+
     @testing.variation("use_attr_init", [True, False])
     def test_fk_set_scenario(self, dc_decl_base, use_attr_init):
         if use_attr_init:
diff --git a/test/sql/test_metadata.py b/test/sql/test_metadata.py
index a25d522..461e57f 100644
--- a/test/sql/test_metadata.py
+++ b/test/sql/test_metadata.py
@@ -5379,6 +5379,90 @@ class ColumnDefaultsTest(fixtures.TestBase):
         ):
             self._fixture(insert_default="x", default="y")
 
+    def _compare_arguments(self):
+        """distinct arguments for ColumnDefault, as factories so that
+        each call produces a new, equivalent object"""
+
+        def no_ctx():
+            return 5
+
+        def other_no_ctx():
+            return 5
+
+        def with_ctx(context):
+            return 5
+
+        return [
+            lambda: 5,
+            lambda: 6,
+            lambda: "5",
+            lambda: func.now(),
+            lambda: func.current_timestamp(),
+            lambda: literal_column("5"),
+            lambda: text("now()"),
+            lambda: text("foo()"),
+            lambda: no_ctx,
+            lambda: other_no_ctx,
+            lambda: with_ctx,
+        ]
+
+    def _compare_fixtures(self):
+        return [
+            (
+                lambda arg=arg, for_update=for_update: ColumnDefault(
+                    arg(), for_update=for_update
+                )
+            )
+            for arg in self._compare_arguments()
+            for for_update in (False, True)
+        ] + [lambda: _InsertSentinelColumnDefault()]
+
+    def test_compare(self):
+        fixtures = self._compare_fixtures()
+
+        eq_(
+            [
+                [fixture_a().compare(fixture_b()) for fixture_b in fixtures]
+                for fixture_a in fixtures
+            ],
+            [
+                [idx_a == idx_b for idx_b in range(len(fixtures))]
+                for idx_a in range(len(fixtures))
+            ],
+        )
+
+    def test_compare_argument(self):
+        arguments = self._compare_arguments()
+
+        eq_(
+            [
+                [
+                    ColumnDefault(arg_a()).compare_argument(arg_b())
+                    for arg_b in arguments
+                ]
+                for arg_a in arguments
+            ],
+            [
+                [idx_a == idx_b for idx_b in range(len(arguments))]
+                for idx_a in range(len(arguments))
+            ],
+        )
+
+    def test_compare_argument_sentinel(self):
+        default = _InsertSentinelColumnDefault()
+        eq_(
+            [default.compare_argument(None), default.compare_argument(5)],
+            [True, False],
+        )
+
+    def test_compare_copy(self):
+        defaults = [fixture() for fixture in self._compare_fixtures()]
+
+        eq_(
+            [default._copy().compare(default) for default in defaults],
+            [True] * len(defaults),
+        )
+
 
 class ColumnOptionsTest(fixtures.TestBase):
     def test_default_generators(self):

```
