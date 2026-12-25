One change to the Python project {project} was read several times, each time on its own. Each reading could name behaviours that worked before and that the change breaks, or alters without saying so. Below are the commit message and all the remarks, in no special order. You do not see the code.

Make one list of at most 3 remarks from them, the most certain first.

How to do it:
- Join remarks that mean the same: the same behaviour broken by the same cause, even if the words, the example or the named function differ. Keep the clearest and most exact wording, and add a detail from the others only if it fits. Do not join remarks that only touch the same place but name different behaviours.
- Then put them in order. A remark is more certain if several of the remarks given to you mean the same, if its situation, before and after are exact and fit together, and if no other remark speaks against it. A remark that stands alone can still be right: do not drop it for that reason.
- Leave out a remark if the commit message clearly announces that very behaviour as intended, if it names only style, missing tests or missing documentation, or if it contradicts itself. Otherwise leave one out only when there are more than 3.
- Add nothing of your own: no new remark, and no fact that is not in the remarks. Do not make a remark wider or surer than it was.
- If there are no remarks, or none is left, give back an empty list.

Each remark you give back has four parts:
- `where`: the file and the function.
- `situation`: the input or situation.
- `before`: what happened before the change.
- `after`: what happens after the change.

State only the behaviour. Do not say how it was found, how often it was named, or that remarks were joined.

## Commit message

{message}

## Remarks

{remarks}
