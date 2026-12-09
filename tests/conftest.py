import os

import pytest


@pytest.fixture(autouse=True)
def no_inherited_step(monkeypatch):
    """A jungle run that gates jungle-code's own tests runs them with its step's JUNGLE_* variables. The tests make
    runs of their own, so they start without them."""
    for k in [k for k in os.environ if k.startswith("JUNGLE_")]:
        monkeypatch.delenv(k)
