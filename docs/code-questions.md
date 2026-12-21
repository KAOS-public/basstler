# Questions about a commit's code

`basstler-code-questions` answers questions over the [code catalogue](code-catalogue.md)
of a commit with EQL, krrood's query language. It is a distribution of its own:
`basstler` does not install it.

```bash
basstler code-questions subclasses <class> --commit <commit>
basstler code-questions fields-of-type <type> --commit <commit>
basstler code-questions functions-using-type <type> --commit <commit>
basstler code-questions changed-bodies <base> <head>
```

A class or type is named by its full dotted path, one the commit only imports by the
path it is imported by. `--commit` is `HEAD` when it is not given.

| Question | Answered with |
|---|---|
| `subclasses` | Every class inheriting from the class, at any depth, with the base it names. |
| `fields-of-type` | Every attribute annotated with the type, alone or inside a container or union. |
| `functions-using-type` | Every parameter and result annotated with the type, in the same way. |
| `changed-bodies` | Every definition both commits have whose code differs, formatting, comments and documentation aside. |

An answer has up to three parts, so an empty one is never mistaken for a complete one:

- what the source shows;
- what is undecided: definitions naming something the source does not decide, with the
  reason;
- how many values have no annotation, so may hold any type.

A subclass of the asked type is not listed as the type itself, and an alias of the type
is not followed: ask for the alias by its own path.
