import gzip
import json
import os
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def pune_archive():
    fixture = Path(__file__).parent / "fixtures/fictional_pune_f6.json.gz"
    with gzip.open(fixture, "rt", encoding="utf-8") as stream:
        return json.load(stream)


@pytest.fixture(scope="session")
def private_reference():
    if os.environ.get("ASTAI_PRIVATE_REFERENCE") != "1":
        pytest.skip("Set ASTAI_PRIVATE_REFERENCE=1 for the local Saswad reference replay")
