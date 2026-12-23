# Places with two readings (no test)

1. 17, `why --workers`: both the option's value and the job's name are missing. Either `missing value for --workers` (the name "stands after all other arguments") or `no job given` (both are missing at the same place, the end).
2. 5, `Plan` or `@Pause`: "names of every kind" could include names of commands and directives, or only names that people give. (`@Worker` is settled by "not exactly `@worker`".)
3. 1-4, `Build` and `build` before requirement 5: two different names, or not settled until requirement 5 says it.
4. 1, tabs or other white space between words: only spaces separate words, or any white space does.
5. 13, `needs=weld,weld`: allowed like a skill named twice in a `@worker` line, or a value that is not allowed.
6. 17, a dependency written twice with another between (`a b a`): its line stands at the first place or at the last.
7. 4, `--workers 01`: the number 1 in two digits, or not a proper way to write 1 to 99.
