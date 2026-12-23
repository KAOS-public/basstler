You are the product owner of a small program and write down what it must do, as 20 requirements that arrive one after the other over the life of the program. Developers build it from your texts alone; nobody can ask you anything.

The program: {{KIND}}

Write into your folder:

1. `requirements.md`: 20 requirements, each under a heading `## <number>. <title>`, nothing before the first. Requirement 1 says what the program is, how it is started or used, and gives a first small working version. Every later one adds or changes something that a user of such a program would really ask for.
   - 40 to 170 words each. A requirement speaks only of what is new. It does not repeat or point back to earlier rules.
   - Plain, exact English. Give the exact form of every input, output and error, so that two careful developers who read all requirements up to this one build programs with the same answers. Use small examples. Where several errors can apply at once, a rule must say which one is reported.
   - As in real projects, four to six of the requirements, spread over the first two thirds, contain a rule for everything of a kind, also for what is added later (for example a rule about names, about ordering, about what an error leaves behind). Later requirements do not mention that it applies to them.
   - One or two requirements after the twelfth change an earlier rule and say so.
   - The whole program should come to about 400 to 700 lines of Python, standard library only. No files, network, clock or randomness: the same input always gives the same output.
2. `project.json`: `{"kind": "{{FORM}}"}`.
3. `reference/`: your own complete program that does what the 20 requirements say. It reads the environment variable `REFERENCE_STEP` (default 20) and then behaves as after that requirement wherever a later one changed the behaviour of something that existed before. (What did not exist yet need not be refused.) Test it thoroughly against your own texts, above all where a rule for everything meets something later.

How the program is used: {{USE}}

Work only in your folder, do not look at any other folder of this machine, do not use the network, git or other agents. When done, read the requirements once more in order as a developer who knows nothing else, and repair every place that can be read in two ways. Final message: under 10 lines, what the program is and which requirements hold rules for everything.
