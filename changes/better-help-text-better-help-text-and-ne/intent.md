# Better help text

better help text and next steps: workflows and terminal shows the next step to the user at many places. like when a workflow stop for human feedback, or on the github comment, etc. I want to improve the readability of that help text to make the next steps very apparent to the user.

Example of how the current text is shown when a workflow stops for human feedback

```
stopped: answer is waiting for the developer. Answer its open questions in the documents, in /Users/rahulnayak/.jungle/worktrees/jungle-code/i-want-to-enable-agents-to-be-able-to-co or on the PR's branch, then run `jungle run i-want-to-enable-agents-to-be-able-to-co`: that approves it, and the run carries on. Orrun `jungle run i-want-to-enable-agents-to-be-able-to-co --chat` to go through them with the writer in your terminal.
worktree: /Users/rahulnayak/.jungle/worktrees/jungle-code/i-want-to-enable-agents-to-be-able-to-co
spent: $1.26
still open:
- Q1: What goes wrong today when an agent doesn't use the wiki, and why does it matter now?
- Q2: How will we know it worked?
```

Notice how the next steps are burried in the text. They should be clearly shown as bullet points with concise text.

# Jungle wizard

When someone types just `jungle` on the terminal, we should give them a TUI to choose and run what they want to run. For example, the first prompt that we can show on the terminal is the options `run a workflow`, `resume a previour run`, etc. When the user selects one, we can show them the available options.
