You review one change to the Python project agents. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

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

fix(memory): handle malformed encrypted session records (#6329)

## Change

```diff
diff --git a/src/agents/extensions/memory/encrypt_session.py b/src/agents/extensions/memory/encrypt_session.py
index 1df8f7e5..a33fd9d2 100644
--- a/src/agents/extensions/memory/encrypt_session.py
+++ b/src/agents/extensions/memory/encrypt_session.py
@@ -107,7 +107,8 @@ def _is_encrypted_envelope(item: object) -> TypeGuard[EncryptedEnvelope]:
     return (
         isinstance(item, dict)
         and item.get("__enc__") == 1
-        and "payload" in item
+        and isinstance(item.get("payload"), str)
+        and item["payload"].isascii()
         and "kid" in item
         and "v" in item
     )
@@ -330,7 +331,7 @@ class EncryptedSession(SessionABC):
             token = item["payload"].encode("utf-8")
             plaintext = self.cipher.decrypt(token, ttl=self.ttl)
             return cast(TResponseInputItem, _from_json_bytes(plaintext))
-        except (InvalidToken, KeyError):
+        except (InvalidToken, KeyError, UnicodeDecodeError, json.JSONDecodeError):
             return None
 
     def _unwrap_valid_items(
diff --git a/tests/extensions/memory/test_encrypt_session.py b/tests/extensions/memory/test_encrypt_session.py
index 192f0d66..6c413936 100644
--- a/tests/extensions/memory/test_encrypt_session.py
+++ b/tests/extensions/memory/test_encrypt_session.py
@@ -108,6 +108,66 @@ async def test_encrypted_session_basic_functionality(
     underlying_session.close()
 
 
+@pytest.mark.parametrize(
+    "payload",
+    [None, 42, [], {}, "non-ASCII \u00e9", "\ud800"],
+    ids=["null", "number", "list", "object", "non-ascii", "surrogate"],
+)
+async def test_encrypted_session_skips_malformed_envelope_payload(
+    payload: Any, encryption_key: str, tmp_path: Path
+) -> None:
+    backend = SQLiteSession("malformed", tmp_path / "history.db")
+    session = EncryptedSession(backend.session_id, backend, encryption_key)
+    saved: TResponseInputItem = {"role": "user", "content": "valid encrypted history"}
+    malformed = cast(
+        TResponseInputItem,
+        {"__enc__": 1, "v": 1, "kid": "hkdf-v1", "payload": payload},
+    )
+    try:
+        await session.add_items([saved])
+        await backend.add_items([malformed])
+        stored = await backend.get_items()
+
+        assert await session.get_items() == [saved]
+        assert await session.get_items(limit=1) == [saved]
+        assert await backend.get_items() == stored
+        assert await session.pop_item() == saved
+        assert await session.pop_item() is None
+    finally:
+        backend.close()
+
+
+@pytest.mark.parametrize("plaintext", [b"not JSON", b"\xff"], ids=["json", "utf8"])
+async def test_encrypted_session_skips_undecodable_record(
+    plaintext: bytes, encryption_key: str, tmp_path: Path
+) -> None:
+    backend = SQLiteSession("undecodable", tmp_path / "history.db")
+    session = EncryptedSession(backend.session_id, backend, encryption_key)
+    saved: TResponseInputItem = {"role": "user", "content": "valid encrypted history"}
+    # Use the session cipher to construct synthetic damaged stored plaintext.
+    damaged = cast(
+        TResponseInputItem,
+        {
+            "__enc__": 1,
+            "v": 1,
+            "kid": "hkdf-v1",
+            "payload": session.cipher.encrypt(plaintext).decode("ascii"),
+        },
+    )
+    try:
+        await session.add_items([saved])
+        await backend.add_items([damaged])
+        stored = await backend.get_items()
+
+        assert await session.get_items() == [saved]
+        assert await session.get_items(limit=1) == [saved]
+        assert await backend.get_items() == stored
+        assert await session.pop_item() == saved
+        assert await session.pop_item() is None
+    finally:
+        backend.close()
+
+
 async def test_encrypted_session_with_runner(
     agent: Agent, encryption_key: str, underlying_session: SQLiteSession
 ):

```
