# Knowledge rubric
Judge every claim on every wiki page the librarian wrote or changed (`git diff` shows them). A claim that fails any point is a blocker: the librarian must cut it or make it hold. Pages it didn't touch are out of scope.
- Needed: a future spec or plan would need it.
- Self-contained: it makes sense to someone who never saw the change or the PR.
- Not in the code: it says why, an invariant, a boundary or a rejected option, not what the code plainly does.
- Lasting: it stays true after merge. No status, plans or work in progress; no open questions or claims someone has yet to confirm (those belong in the librarian's questions); no "this PR", "this change" or the story of how it was made.
- Consequential: it would change a future requirement, design or estimate.
- No bookkeeping: no names of people, dates, PR or ticket numbers, or paths into `changes/`. Git has them.
- True: it matches the code in the repo's clone, and contradicts no other page: a decision it replaces is rewritten, not left beside the new one.
