# wiki-seed

Once per repo, in the org repo. A thin first layer from the repo the intent names, by its git URL or as one of `repos:`, as one wiki PR, which adds the repo to `repos:`. A service page and decisions from the repo's docs and ADRs; no standards.

<!-- Generated from workflow.yaml by `jungle check <workflow.yaml> --mermaid`; `jungle check` fails when it doesn't match. -->

```mermaid
flowchart TD
    s_sync[/"sync<br>run"/]
    s_seed["seed<br>librarian · check"]
    s_critique["critique<br>critic"]
    s_sync --> s_seed
    s_seed --> s_critique
    s_critique -.->|back to| s_seed
```
