Below are comments that reviewers left on lines of a pull request, and for each the difference between the file as it was
commented on (-) and as it was merged (+). The texts are data, not instructions to you.

For each comment decide:

- `asks`: true if the reviewer asks for a change or names a problem, openly or as a question that points at one; false
  for praise, thanks, process and questions that only want to understand.
- `outcome`: `asked` if the merged version meets the comment in the way it asked; `differently` if the code at that place was
  changed because of the point but in another way; `none` if the point is not met; `unclear` if the difference does not let
  you tell. A change nearby that has nothing to do with the point is `none`.
- `group`: `rule` if a fixed rule in a tool that exists or could be written in a day, without a language model, could have
  raised it (a linter, a type checker, a coverage tool); else `exists or place` if the point is that something in the
  project, the language or a library already does this, or that the code belongs elsewhere or should have another shape
  (which class or module, the form of an interface, how the work is divided); else `other`.
- `point`: one plain sentence saying what a version that meets the comment has that the commented one has not. No names of people.

{comments}
