You review one change to the Python project django. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
django.core.serializers.xml_serializer.Deserializer._handle_object
  1. newly, here: reads field ELEMENT_NODE [maybe]
  2. newly calls: django.core.serializers.xml_serializer.getChildrenByTagName
django.core.serializers.xml_serializer.Deserializer._handle_fk_field_node
  3. newly, here: reads field ELEMENT_NODE [maybe]
  4. newly calls: django.core.serializers.xml_serializer.getChildrenByTagName
django.core.serializers.xml_serializer.Deserializer._handle_m2m_field_node
  5. newly, here: reads field ELEMENT_NODE [maybe]
  6. newly calls: django.core.serializers.xml_serializer.getChildrenByTagName
django.core.serializers.xml_serializer.Deserializer._handle_m2m_field_node.<locals>.m2m_convert
  7. newly, here: reads field ELEMENT_NODE [maybe]
  8. newly calls: django.core.serializers.xml_serializer.getChildrenByTagName
django.core.serializers.xml_serializer.getChildrenByTagName (new function)
  9. newly, here: reads field ELEMENT_NODE [maybe]; reads field childNodes [maybe]; reads field nodeType [maybe]; reads field tagName [maybe]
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

Added support for nested fields to XML deserializer.

Needed by Django MongoDB Backend's EmbeddedModelField.

## Change

```diff
diff --git a/django/core/serializers/xml_serializer.py b/django/core/serializers/xml_serializer.py
index 5dfbb76a..6d3005ac 100644
--- a/django/core/serializers/xml_serializer.py
+++ b/django/core/serializers/xml_serializer.py
@@ -292,7 +292,7 @@ class Deserializer(base.Deserializer):
 
         field_names = {f.name for f in Model._meta.get_fields()}
         # Deserialize each field.
-        for field_node in node.getElementsByTagName("field"):
+        for field_node in getChildrenByTagName(node, "field"):
             # If the field is missing the name attribute, bail (are you
             # sensing a pattern here?)
             field_name = field_node.getAttribute("name")
@@ -319,12 +319,12 @@ class Deserializer(base.Deserializer):
                         [
                             (
                                 None
-                                if nat_node.getElementsByTagName("None")
+                                if getChildrenByTagName(nat_node, "None")
                                 else getInnerText(nat_node).strip()
                             )
-                            for nat_node in obj_node.getElementsByTagName("natural")
+                            for nat_node in getChildrenByTagName(obj_node, "natural")
                         ]
-                        for obj_node in field_node.getElementsByTagName("object")
+                        for obj_node in getChildrenByTagName(field_node, "object")
                     ]
                 else:
                     m2m_data[field.name] = value
@@ -336,15 +336,15 @@ class Deserializer(base.Deserializer):
                     deferred_fields[field] = [
                         (
                             None
-                            if k.getElementsByTagName("None")
+                            if getChildrenByTagName(k, "None")
                             else getInnerText(k).strip()
                         )
-                        for k in field_node.getElementsByTagName("natural")
+                        for k in getChildrenByTagName(field_node, "natural")
                     ]
                 else:
                     data[field.attname] = value
             else:
-                if field_node.getElementsByTagName("None"):
+                if getChildrenByTagName(field_node, "None"):
                     value = None
                 else:
                     value = field.to_python(getInnerText(field_node).strip())
@@ -363,8 +363,8 @@ class Deserializer(base.Deserializer):
         Handle a <field> node for a ForeignKey
         """
         # Check if there is a child node named 'None', returning None if so.
-        natural_keys = node.getElementsByTagName("natural")
-        if node.getElementsByTagName("None") and not natural_keys:
+        natural_keys = getChildrenByTagName(node, "natural")
+        if getChildrenByTagName(node, "None") and not natural_keys:
             return None
         else:
             model = field.remote_field.model
@@ -374,7 +374,7 @@ class Deserializer(base.Deserializer):
                     # key
                     field_value = []
                     for k in natural_keys:
-                        if k.getElementsByTagName("None"):
+                        if getChildrenByTagName(k, "None"):
                             field_value.append(None)
                         else:
                             field_value.append(getInnerText(k).strip())
@@ -414,13 +414,13 @@ class Deserializer(base.Deserializer):
         if hasattr(default_manager, "get_by_natural_key"):
 
             def m2m_convert(n):
-                keys = n.getElementsByTagName("natural")
+                keys = getChildrenByTagName(n, "natural")
                 if keys:
                     # If there are 'natural' subelements, it must be a natural
                     # key
                     field_value = []
                     for k in keys:
-                        if k.getElementsByTagName("None"):
+                        if getChildrenByTagName(k, "None"):
                             field_value.append(None)
                         else:
                             field_value.append(getInnerText(k).strip())
@@ -441,7 +441,7 @@ class Deserializer(base.Deserializer):
 
         values = []
         try:
-            for c in node.getElementsByTagName("object"):
+            for c in getChildrenByTagName(node, "object"):
                 values.append(m2m_convert(c))
         except SuspiciousOperation:
             raise
@@ -479,6 +479,25 @@ def check_element_type(element):
     return element.nodeType in (element.TEXT_NODE, element.CDATA_SECTION_NODE)
 
 
+def getChildrenByTagName(node, tag_name):
+    """
+    Like Element.getElementsByTagName() but return only direct children.
+
+    Element.getElementsByTagName() searches all descendants (direct children,
+    children's children, etc.). This prevents correct deserialization of
+    third-party nested fields. For example:
+
+      <field name="author" type="EmbeddedModelField">
+        <object model="app.Model">
+          <field name="id" type="..."><None></None></field>
+    """
+    return [
+        n
+        for n in node.childNodes
+        if n.nodeType == node.ELEMENT_NODE and n.tagName == tag_name
+    ]
+
+
 def getInnerText(node):
     return "".join(
         [child.data for child in node.childNodes if check_element_type(child)]

```
