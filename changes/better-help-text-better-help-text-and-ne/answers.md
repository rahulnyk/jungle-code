# Answers from the PR

Answers to questions.md posted as comments on https://github.com/rahulnyk/jungle-code/pull/56, copied by pr_answers.py, oldest first, each once. The interviewer folds them into questions.md.

## rahulnyk, 2026-12-10, on the PR <!-- pr-answer c7587249973 -->

Q1: What goes wrong today when someone reads the stop message? They get confused. I want them to have a better user experience. Clearer next steps. Easier adoption. 
Q2: How will we know the new help text worked, and why does it matter now? The new help text works when it is clearer to the user. The first user who tested the it, comes back and says that this is better. 
Q3: Is the wizard part of this change, or a separate one? Same change.. this is a change about improving usability in general. This should be a part of jungle-code rather than the pack. 
Q4: Which messages get the bullet style? This was only a suggestion. Bullets make things easier to read, but there are other ways. Basically we want the information to be easy to read and follow. 
Q5: Should "Next steps" be the last block of the terminal output, below the open questions? yes
Q6: What should the wizard's first menu offer? (Skip if Q3 is no.) Basic commands and their descriptions like run and workflow. anything that the developers will be using often. and a more option that will reveal all the other commands. 
Q7: Which runs does "resume a previous run" list, and what happens on choosing one? (Skip if Q3 is no.) it lists all the incomplete runs present locally. It also gives an option to type an id of a run that is on the github. This will help developers resume others work.
