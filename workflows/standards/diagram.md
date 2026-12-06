# standards

An architect's change to standards/, in the org repo. The intent says what to do - seed from the sources it names, add, change or delete - and architects review and merge, as CODEOWNERS of standards/.

<!-- Generated from workflow.yaml by `jungle check <workflow.yaml> --mermaid`; `jungle check` fails when it doesn't match. -->

```mermaid
flowchart TD
    s_draft["draft<br>librarian · check"]
    s_critique["critique<br>critic"]
    s_review(["review<br>human"])
    s_draft --> s_critique
    s_critique --> s_review
    s_critique -.->|back to| s_draft
    s_review -.->|back to| s_draft
```
