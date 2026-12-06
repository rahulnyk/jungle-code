# knowledge

In the org repo, weekly, started by an architect or CI. The librarian turns what merged across `repos:` since the last run into wiki pages, as one PR an architect merges.

<!-- Generated from workflow.yaml by `jungle check <workflow.yaml> --mermaid`; `jungle check` fails when it doesn't match. -->

```mermaid
flowchart TD
    s_merged[/"merged<br>run"/]
    s_pages["pages<br>librarian · check"]
    s_critique["critique<br>critic"]
    s_merged --> s_pages
    s_pages --> s_critique
    s_critique -.->|back to| s_pages
```
