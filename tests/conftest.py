import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from fixture_m5 import make_m5_zip  # noqa: E402


@pytest.fixture(scope="session")
def m5_zip(tmp_path_factory) -> Path:
    """Small synthetic archive in the M5 layout (two stores, 60 items, 230 weeks + 2 days)."""
    return make_m5_zip(tmp_path_factory.mktemp("m5"), n_items=60, n_weeks=230)
