# tdd

One piece of work, red → green → review. `jungle run "<task>"` runs it on a task.

<!-- Generated from workflow.yaml by `jungle check <workflow.yaml> --mermaid`; `jungle check` fails when it doesn't match. -->

```mermaid
flowchart TD
    s_red["red<br>dev_red · check"]
    s_green["green<br>dev_green · check"]
    s_review["review<br>reviewer"]
    s_red --> s_green
    s_red --> s_review
    s_green --> s_review
    s_review -.->|back to| s_green
```
