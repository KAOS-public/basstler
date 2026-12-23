Below is one source file of the Python project "{project}". For each function listed at the end, write an explicit statement of what it is for, what it needs and what is true afterwards. People and programs will search these statements to find an existing function for a goal, and a program will run every condition you write while the project's tests run, to see whether it is true.

For each function give:
- "function": its name exactly as listed.
- "purpose": one plain sentence saying what a caller gets from it, in words somebody who has never seen this code would use when looking for it. Do not only repeat the function's name.
- "needs": what must be true before the call, beyond the declared types. Each has a "text" and a "condition". Empty list if there is nothing.
- "outcomes": what is true after a normal return. Each has a "text" and a "condition". Give one to three. Make them say what this function does and another would not: say how the result follows from the arguments. "The result is a string" is worthless.
- "raises": the errors a caller has to expect, each as "ErrorName: when".
- "effects": zero or more of "reads files", "writes files", "runs a program", "uses the network", "changes its object", "changes an argument", "writes output". Empty for a function that only computes.

A "condition" is one Python expression that is true when the text is true. It may use the function's parameters by name (including self or cls), "result" for the returned value, every name the file defines or imports, and the builtins. It must not change anything, start a program, use the network or call the function itself. Parameters have the values they hold after the call. If the text cannot be said as such an expression, leave the condition an empty string: an honest empty condition is better than a trivial or wrong one.

FILE {file}
```python
{source}
```

FUNCTIONS TO STATE
{functions}
