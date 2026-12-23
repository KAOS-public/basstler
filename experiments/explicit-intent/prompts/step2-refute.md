The current folder holds the source of a Python project exactly as it was BEFORE a pull request was merged. A reviewer claims that a function the pull request added rebuilds something the project already had. Try to refute the claim. Read the existing function in full, and the code around it.

The claim holds only if a careful maintainer would agree that the new code should have called the existing function, directly or after a small change to it, and that doing so would keep the behaviour the pull request wanted. It fails if they do different jobs, if only a generic idiom is shared, if the existing function is private to an unrelated layer that must not be imported from there, if the new code is a deliberate replacement of the old one, or if the new code already calls it.

Pull request: {title}
Added function: {new}
Existing function: {existing}
Rating given: {rating}
Reviewer's reason: {reason}

SOURCE OF THE ADDED FUNCTION
{source}
