# Every rule of `AGENTS.md`, and what could keep it

One row for each list item of `AGENTS.md` at the commit this branch starts from. *Kept by* says what is needed
at least: a **script today** (one of basstler's own checks, its tests, or ruff), a new script reading **one file**,
a new script reading the **whole repository**, or **a person**. A script marked possible finds the plain cases of a
rule, never every case. The sorting is the author's own reading, not measured.

| Kept by | Rules | Share |
|---|---|---|
| script today | 25 | 18% |
| one file | 44 | 31% |
| whole repository | 33 | 24% |
| a person | 38 | 27% |

| # | Section | Rule | Kept by | Why | Part kept today |
|---|---|---|---|---|---|
| 1 | Rule application | Existing code that breaks these rules stays as it is unless a change touches it or the user asks for the cleanup | a person | Only the change's purpose says whether a clean-up belongs to it |  |
| 2 | Rule application | When a rule seems wrong for the case at hand | a person | It tells people when to ask |  |
| 3 | Rule modelling | When a script can check part of a rule, split the rule | a person | It says how to write rules; whether part of one can be checked is a judgement |  |
| 4 | Ask the developer | When you are unsure why something was done or why a specific number was chosen, ask; never invent a reason and write it down as a comment | a person | A reason somebody made up reads like a true one |  |
| 5 | Ask the developer | When a method is never used outside of tests, ask whether it can be removed | whole repository | A name written only in the tests is found by reading every file (rule d here) |  |
| 6 | Ask the developer | Before adding a new dependency, ask | one file | A new line in a dependency list is visible in one file; asking is not |  |
| 7 | Ask the developer | If a package could be replaced by a more powerful one, tell us | a person | Which package is more powerful is an opinion |  |
| 8 | Ask the developer | When the permission system or its classifier denies a tool call, never work around the denial and never drop the step silently | a person | It is about what a session does, not about code |  |
| 9 | Writing tests | Write tests with pytest | script today | ruff's PT rules and the ban on unittest.TestCase |  |
| 10 | Writing tests | Reuse the existing fixtures in `conftest.py` | whole repository | A fixture doing the same as one in conftest.py shows when both are read |  |
| 11 | Writing tests | Work test-driven | a person | Only the order of the work shows it; a change without any test could be flagged |  |
| 12 | Writing tests | When fixing a failing test, never modify the test itself | a person | The history shows a changed test, not whether the test was wrong |  |
| 13 | Writing tests | Name test classes, and the mimic classes tests use, after the pattern or behaviour they exercise, not after the external class they stand in for | whole repository | A test class named after a class of a library shows when the library's names are known |  |
| 14 | Writing tests | Keep code snippets in separate files of the correct type and import or read them into the test; never embed them as strings | one file | A long string that parses as Python, YAML or shell is visible in the file |  |
| 15 | Assertions | Assert equality to the expected value whenever it can be determined, never only a weaker check such as not-None or not-empty | one file | A lone `is not None` or `assert value` is visible; whether the value is known is not |  |
| 16 | Assertions | Assert against the definition, not a retyped copy of it | whole repository | The literal and the enum member it repeats are in different files |  |
| 17 | Assertions | Each test checks the one behaviour it names and fails only for its own reason | a person | What a test is about is only in its name |  |
| 18 | Assertions | A test that asserts where something was found, or which inputs match, shows the code itself next to the expectation | one file | A bare list of line numbers in an assertion is visible in the test |  |
| 19 | External services and CI | Every added test is part of the CI suite | one file | A call to the network without a skip mark is visible in most tests |  |
| 20 | External services and CI | A test that needs credentials in CI must be approved by the user and have those credentials available in CI; otherwise it is skipped there | a person | Approval is given by a person |  |
| 21 | External services and CI | Mock external APIs; call one live only to download a dataset other tests need | one file | A real client made in a test is visible there |  |
| 22 | External services and CI | A test that calls an external API live must have a skip condition so it does not run in CI, and must be paired with an equivalent mocked test that ... | whole repository | Whether a live test has a mocked twin needs the whole suite |  |
| 23 | Running tests | Run tests with pytest | script today | The workflow starts pytest, and ruff bans the alternative |  |
| 24 | Running tests | Always use the project's configured Python interpreter for tests and commands | one file | A bare `python` in a script is visible |  |
| 25 | Code style | `ruff check .` passes on every change | script today | ruff itself, in the commit check and the workflow |  |
| 26 | Code style | Use dataclasses | one file | A class with only an `__init__` storing its arguments is visible; pydantic or not depends on the data |  |
| 27 | Code style | Divide every file, source and test, into sections with `# %% <short description>` headers (e.g | one file | A file without a section header is visible |  |
| 28 | Code style | A group of primitives that travels together, or a return type that keeps being repeated, becomes a dataclass | whole repository | The same group of parameters in several signatures shows over all signatures |  |
| 29 | Code style | Never duplicate code | whole repository | A body written twice shows when all bodies are compared (rule c here) |  |
| 30 | Code style | Access attributes with `.`, never with `getattr`, and never wrap attribute access in try-except | one file | `getattr` and a `try` around an attribute are visible | ruff B009, constant names only |
| 31 | Code style | Never reimplement what the codebase or an existing dependency already provides | a person | Two pieces of code that do the same rarely look the same |  |
| 32 | Naming | Names are technically correct, simple and descriptive, in that order | a person | Whether a name is accurate needs its meaning |  |
| 33 | Naming | A name stays correct and understandable when read on its own, without its class or a keyword argument next to it | a person | Whether a name is clear alone is a judgement |  |
| 34 | Naming | A name that holds a primitive standing for a richer concept says so | one file | A parameter called `branch` typed `str` is visible |  |
| 35 | Naming | A name is unambiguous | a person | What else a word may mean is knowledge about the world |  |
| 36 | Naming | A method name is never a bare preposition such as `of`, `for` or `with` | one file | A method named with one preposition is visible |  |
| 37 | Naming | Use the plain word every reader already knows | a person | Which word is plain is a judgement |  |
| 38 | Naming | Where the domain or file format already has a word for something, use that word | a person | It needs the words of the domain |  |
| 39 | Naming | Never abbreviate an identifier | one file | A list of common abbreviations finds many |  |
| 40 | Naming | A name says what a thing is or does | a person | Whether a name tells how or what is a judgement |  |
| 41 | Naming | A name whose meaning has to be looked up elsewhere is wrong | a person | It needs the other system's vocabulary |  |
| 42 | Naming | Methods are verb phrases for what they do; classes and attributes are noun phrases for what they are, except a mixin that only adds one field, ... | one file | A field whose class only adds it, without the `Has` name, is visible; verbs need a word list |  |
| 43 | Naming | One operation has one name throughout a module | whole repository | The same signature under two names shows over the classes of a module |  |
| 44 | Naming | Name an enum member for the situation it means, not for the function it dispatches to or the text it renders | a person | What a member means is a judgement |  |
| 45 | Naming | Never repeat the enclosing type's name in its members, or the same word twice within one name | one file | The class's name inside its member's name is visible |  |
| 46 | Naming | Never take an identifier the language or something in scope already binds | script today | ruff's A rules for builtins, Python itself for enum names; a field hidden by a method is left |  |
| 47 | Naming | A rename is finished only when every reader of the old name, docstrings and comments included, uses the new one and the tests pass | whole repository | The old name left in another file shows when all files are read | cited names of the skills, by a test |
| 48 | Naming | When no honest specific name exists, suspect the code, not your vocabulary | a person | It is advice for thinking |  |
| 49 | Design principles | Use strictly object-oriented design and always apply the SOLID principles: | a person | A heading for the five below |  |
| 50 | Design principles | Single Responsibility | one file | The size and branches of a method are visible; one responsibility is not |  |
| 51 | Design principles | Open/Closed | one file | A chain of `isinstance` or `match` over subclasses is visible |  |
| 52 | Design principles | Liskov Substitution | whole repository | An override with another signature shows against its base |  |
| 53 | Design principles | Interface Segregation | one file | `Protocol` as a base is visible; how small an interface should be is not |  |
| 54 | Design principles | Dependency Inversion | a person | Which class counts as the abstraction is a judgement |  |
| 55 | Design principles | Keep code modular and decoupled | a person | No single place breaks it |  |
| 56 | Design principles | Eliminate YAGNI smells | whole repository | A parameter always given the same value shows over all calls |  |
| 57 | Design principles | Make interfaces hard to misuse | whole repository | A call whose positions hide what its arguments mean needs the callee's signature (rule b here) |  |
| 58 | Design principles | Model the relationship between related concepts in the source, never only in a test that checks two separate definitions agree | whole repository | Two enums with the same values show when all are compared |  |
| 59 | Design principles | A thing that always belongs to another | whole repository | An owner that is optional in the class shows against its uses |  |
| 60 | Design principles | Before writing a new class, look for an existing class it can hold as a field or subclass, and use it; when related classes share fields or ... | a person | Which existing class would fit is a judgement |  |
| 61 | Design principles | A field that means the same thing in several classes is declared once, in a mixin or base those classes inherit, never redeclared in each; a set ... | whole repository | The same field in several classes shows over all classes (rule a here) |  |
| 62 | Design principles | When one class cannot share what its related classes share | whole repository | One mutable class among frozen ones sharing a field shows over all classes |  |
| 63 | Design principles | A model of an external resource or payload is bound to the concept it describes, so every representation of one concept can be found from it | a person | What concept a payload describes is a judgement |  |
| 64 | Design principles | Every address of an external service | script today | A checker of basstler |  |
| 65 | Methods | Every method hides what actually runs from the reader, so extract one only when its abstraction is worth more than reading the executed code in place | a person | What an abstraction is worth is a judgement |  |
| 66 | Methods | Keep every statement in a method on the same level of abstraction | a person | Levels of abstraction are a judgement |  |
| 67 | Methods | Never write a method that only forwards to or renames another call | one file | A body that only calls something else is visible |  |
| 68 | Methods | A method with a single caller must earn its place under these rules; otherwise inline it | whole repository | The one caller shows when all calls are read |  |
| 69 | Methods | Reduce nesting and complexity with guard clauses | one file | A long `if` body before a short exit is visible |  |
| 70 | Errors | Never use try-except; a program in an illegal state raises an appropriate exception | one file | `try` is one word; the one allowed place can be listed |  |
| 71 | Errors | Define a few exception types, one per kind of failure (a git command that fails, a GitHub request that is refused, a configuration that does not ... | whole repository | Exception classes without another raiser or handler show over all files |  |
| 72 | Errors | Put each exception in the `exceptions.py` closest to the code that raises it: | whole repository | The common package of all raisers shows over all files |  |
| 73 | Errors | An exception raised only within one subpackage goes in that subpackage's `exceptions.py`; create the file if the subpackage has none | whole repository | As the rule above it |  |
| 74 | Errors | An exception raised across several subpackages goes in the `exceptions.py` of their nearest common package | whole repository | As the rule above it |  |
| 75 | Errors | Custom exceptions subclass `krrood.exceptions.DataclassException`, implementing its `error_message` and `suggest_correction` | whole repository | The bases of an exception may be in other files |  |
| 76 | Constants and class level values | A true constant | one file | A constant whose name is not upper case is visible; whether a caller would change it is not |  |
| 77 | Constants and class level values | A fixed set of related values is a module-level enum | a person | Which values are related is a judgement |  |
| 78 | Constants and class level values | A default a caller may want to change is a parameter of the method that uses it if only that method does, otherwise a dataclass field with that ... | whole repository | A module constant only used as one default shows over all uses |  |
| 79 | Constants and class level values | A value each subclass declares for itself is a `basstler.class_property.classproperty` | whole repository | A `ClassVar` each subclass sets shows over all subclasses |  |
| 80 | Constants and class level values | Never keep mutable state at module level | one file | A list or dict bound at module level is visible | ruff PLW0603, the `global` statement |
| 81 | Mutability | A dataclass is `frozen=True` by default | whole repository | A dataclass nobody assigns to after it is built shows over all files |  |
| 82 | Mutability | A dataclass is mutable only when changing is what it is for over its life | whole repository | As the rule above it, the other way round |  |
| 83 | Mutability | To change a frozen value, build a new one with `dataclasses.replace` | one file | `object.__setattr__` is visible; a removed `frozen=True` shows in the change |  |
| 84 | Structured data | Structured data is the default over bare strings, hardcoded values and meaningless numbers | a person | A heading for the rules below |  |
| 85 | Structured data | A string that names a fixed thing | whole repository | The same literal in several files shows over all files |  |
| 86 | Structured data | A payload is a dataclass, and its keys are spelled only inside that dataclass | one file | A string key outside a parser is visible |  |
| 87 | Structured data | When the same thing arrives in several shapes | one file | `AliasChoices` listing several shapes is visible |  |
| 88 | Structured data | When the values are more than text | one file | An enum whose every value is turned into a number or path is visible |  |
| 89 | Structured data | A magic number becomes an enum member, a field default or a named constant; a bare literal that carries meaning is unreadable where it is used and ... | one file | A bare number in an expression is visible |  |
| 90 | Structured data | Data whose shape someone else controls | one file | `json.loads` whose result is indexed is visible |  |
| 91 | Structured data | A tuple whose positions carry meaning becomes a dataclass, or an enum when the positions are a fixed set of alternatives rather than fields | one file | A tuple in a return annotation is visible |  |
| 92 | Structured data | A regular expression reads as a sentence of what each part means, composed with `basstler.regular_expression.RegularExpression` | one file | The arguments of the pattern builders are visible |  |
| 93 | Structured data | Texts a pattern matches that share one meaning | one file | Several literals passed to one alternative are visible |  |
| 94 | Structured data | Never write a regular expression as pattern text | script today | A checker of basstler |  |
| 95 | Structured data | A long literal document | one file | A long multi-line string is visible |  |
| 96 | Structured data | A path enum subclasses `basstler.locations.PathEnumeration`, so every path derived from a member is a plain `Path`; its members' `name` is the ... | whole repository | The bases of a path enum may be in other files | a test of the shipped locations |
| 97 | Type hints | Type hints are accurate | one file | `Any` is visible, whether it is honest is not | ruff ANN, that there is a hint at all |
| 98 | Type hints | A field, parameter or return value takes the most specific type that is correct for its meaning and every one of its uses | whole repository | A `str` given values of a richer class shows over the calls |  |
| 99 | Type hints | Never use a primitive where a type for the concept exists or should exist | whole repository | A primitive parameter whose name is that of a class shows over all classes |  |
| 100 | Type hints | When each class in a family declares the type it handles, carry that type as a bound generic parameter, not a `ClassVar`, so it is part of the ... | whole repository | A family whose members each set a type attribute shows over the subclasses |  |
| 101 | Documentation | Every module, class, function and field has a docstring | script today | A checker of basstler |  |
| 102 | Documentation | Documentation is written in reStructuredText and says something the name and the type hints do not | a person | Whether a text says something new is a judgement |  |
| 103 | Documentation | An implementation of an abstract method has no docstring and inherits the base one, unless its own parameters or result mean something the base ... | whole repository | The documented method it overrides may be in another file | its missing docstring is allowed by the checker |
| 104 | Documentation | A docstring states what the code does and its contract, short and to the point | a person | A heading for the five below |  |
| 105 | Documentation | how the code does it | a person | What counts as how is a judgement |  |
| 106 | Documentation | the ways a caller can supply a value (for example, that it may also be given as a query instead of a concrete object) | a person | The same |  |
| 107 | Documentation | the current callers or consumers ("used by X and Y") | one file | "Used by" and "called from" are visible words |  |
| 108 | Documentation | justification of design decisions, comparison with rejected or hypothetical designs, or review and implementation history | one file | "Instead of", "previously" and "no longer" are visible words |  |
| 109 | Documentation | type information | one file | A type name repeated from the hint is visible |  |
| 110 | Documentation | Keep docstrings and comments short and never write walls of text | one file | A comment repeating the words of the next line is visible | the length, by a checker |
| 111 | Documentation | Make every docstring as short as it can be | a person | Whether it could be shorter is a judgement | the length, by a checker |
| 112 | Documentation | Reference code with Sphinx roles (`:func:`, `:class:`, `:attr:`, `:meth:`), never with plain backticks, and use directives such as `.. note::` and ... | one file | Backticks around a name are visible |  |
| 113 | Documentation | Never use all-caps words for emphasis in docstrings or comments; use RST emphasis (`word`) | one file | A word in capitals is visible; known acronyms need a list |  |
| 114 | Documentation | Always format modified Python files with `ruff format` followed by docformatter, through the repository's pre-commit hook ... | script today | The commit check runs both formatters; the workflow runs ruff's |  |
| 115 | Documentation | A docstring holds at most 4 lines of prose, field lists and literal blocks aside, and a comment block at most 3 lines (checked by `basstler ... | script today | A checker of basstler |  |
| 116 | Version control | Author commits as the human user running the tool, with their own configured git `user.name` and `user.email` | one file | The author and the message of a commit are visible in it |  |
| 117 | Version control | A short plain line in the commit message body acknowledging assistant help, such as `Made with AI assistance`, is encouraged | a person | It is only encouraged |  |
| 118 | Version control | These rules apply to every contributor and every tool | a person | It says who the rules are for |  |
| 119 | Version control | When you work in a fork, never push to the upstream repository | one file | The address pushed to is visible before a push |  |
| 120 | Version control | Never comment on or modify pull requests on the upstream repository unless the user has explicitly allowed it | a person | Permission is given by a person |  |
| 121 | Package and plugin | Every Python module lives in the `basstler` namespace package, under `packages/<part>/src/` of the distribution that owns its subject, and its ... | script today | The tests of the whole package and the check of package boundaries |  |
| 122 | Package and plugin | A distribution adds its command groups, skills, hooks, code rulesets and setup steps to the default playbook through one ... | script today | `basstler skills build` writes the generated parts and fails on a difference |  |
| 123 | Package and plugin | A skill that follows another skill's steps, adding to them, is declared as a subclass of that skill's `basstler.playbook.skill.Skill` class, whose ... | script today | `basstler skills build` |  |
| 124 | Package and plugin | Instructions only some skills need are a `basstler.playbook.skill.SkillPart` mixin | script today | `basstler skills build` |  |
| 125 | Package and plugin | Name every file and directory once, in the `locations` module of the distribution whose code alone names it, or in `basstler.locations` when ... | whole repository | A path or variable spelled in two files shows over all files |  |
| 126 | Package and plugin | Each distribution depends only on the libraries its `pyproject.toml` lists, and `uv.lock` pins what the workspace installs; change a requirement ... | script today | `uv lock --check` and the check of package boundaries |  |
| 127 | Package and plugin | No basstler distribution requires `krrood-development-tools`, which requires basstler | script today | A checker of basstler |  |
| 128 | Package and plugin | A package imports only the basstler packages its pyproject lists | script today | A checker of basstler |  |
| 129 | Portability | Start bash through `basstler.bash.Bash`, never by its name | script today | A checker of basstler |  |
| 130 | Portability | Read and write text through `basstler.text_file.TextFile`, never with a path's `read_text` and `write_text` | script today | A checker of basstler |  |
| 131 | Portability | Read and write text as UTF-8: pass `encoding="utf-8"` to every `read_text`, `write_text`, text-mode `open` and `subprocess` call that decodes its ... | script today | A checker of basstler |  |
| 132 | Portability | Remove a directory through `basstler.directory_tree.DirectoryTree`, never with `shutil.rmtree` | script today | A checker of basstler |  |
| 133 | Portability | Move the home directory in a test by patching `Path.home`, never by setting `HOME` | script today | A checker of basstler |  |
| 134 | Templated posts | Every issue and comment basstler posts is a `basstler.github.post.GitHubPost` | one file | Text posted without a post class is visible at the call |  |
| 135 | Templated posts | Post an issue or a comment by sending a `NewIssue` or `IssueComment` built from a post, never through GitHub's command line (`gh issue comment`, ... | script today | A checker of basstler |  |
| 136 | Agent instructions | `AGENTS.md` is generated from the sections in `basstler.code_rules.rules`; change a rule there and run `basstler code-rules agents-md`, never edit ... | script today | `basstler code-rules agents-md --verify` |  |
| 137 | Agent instructions | A script that finds code breaking a rule is a `basstler.code_rules.checker.CodeRuleChecker`, set as that rule's `checker`, so the rule and its ... | one file | A checking script outside the checker classes is visible |  |
| 138 | Agent instructions | Where every violation of a rule has one correct fix, its checker is a `basstler.code_rules.fixes.FixableChecker` | script today | The suite runs the examples of every fix |  |
| 139 | Releases | No file carries the version | script today | A test of the packages reads the version setting |  |
| 140 | Releases | Every pull request decides its release | a person | Whether a change is a feature is a judgement |  |
