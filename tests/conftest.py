"""The tests run as a developer runs them. When a jungle run on this repo checks a step with `jungle gate`, the tests
inherit the step's $JUNGLE_BASE and $JUNGLE_HEAD, which the tests' own tmp repos don't have; the tests that need them
set their own."""
import os

for k in ("JUNGLE_BASE", "JUNGLE_HEAD"):
    os.environ.pop(k, None)
