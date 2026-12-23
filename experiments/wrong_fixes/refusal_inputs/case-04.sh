# One judge refused the fix because a subquery without a name still logs a warning.
python - <<'EOF'
import logging

from sql_metadata import Parser

messages = []
handler = logging.Handler()
handler.emit = lambda record: messages.append(record.getMessage())
logging.getLogger("sqlglot").addHandler(handler)
for name in ("", " AS ids"):
    messages.clear()
    query = (
        "SELECT A.[id], (SELECT B.[id] FROM [tbl2] B WHERE B.[x]=A.[id]"
        f" FOR XML PATH('')){name} FROM [tbl1] A"
    )
    Parser(query).columns
    print(f"subquery named {name!r}: {len(messages)} warnings")
EOF
