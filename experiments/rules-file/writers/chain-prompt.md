You are the product owner of a small program and write down what it must do, as 24 requirements that arrive one after the other over the life of the program. Developers build it from your texts alone; nobody can ask you anything.

The program: {{KIND}}

Write into your folder:

1. `requirements.md`: 24 requirements, each under a heading `## <number>. <title>`, nothing before the first. Requirement 1 says what the program is, how it is started or used, and gives a first small working version. Every later one adds or changes something that a user of such a program would really ask for.
   - 40 to 170 words each. Apart from the six below, a requirement speaks only of what is new. It does not repeat or point back to earlier rules by number.
   - Plain, exact English. Give the exact form of every input, output and error, so that two careful developers who read all requirements up to this one build programs with the same answers. Use small examples. Where several errors can apply at once, a rule must say which one is reported. If the program prints, requirement 1 says on which output results and messages go.
   - {{RULES}}
   - Exactly six requirements, spread over numbers 9 to 23, change something that a requirement at least four earlier has settled: two withdraw an older rule or feature altogether, two change one, two make an exception to one. Each describes the old rule by what it does ("until now ..."), never by its number, and says exactly what holds from now on.
   - The whole program should come to about 450 to 800 lines of Python, standard library only. No files, network, clock or randomness: the same input always gives the same output.
2. `project.json`: `{"kind": "{{FORM}}", "changes": {"<number>": "withdraws" | "changes" | "excepts", ...}}` with the numbers of the six.
3. `reference/`: your own complete program that does what the 24 requirements say. It reads the environment variable `REFERENCE_STEP` (default 24) and then behaves as after that requirement wherever a later one changed the behaviour of something that existed before. (What did not exist yet need not be refused.) Test it thoroughly against your own texts, above all where something older meets something newer.

How the program is used: {{USE}}

Work only in your folder, do not look at any other folder of this machine, do not use the network, git or other agents. When done, read the requirements once more in order as a developer who knows nothing else, and repair every place that can be read in two ways. Final message: under 10 lines, what the program is and which six requirements change older ones.
