import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

from traumasim.io.datastore import load_data


@pytest.fixture(scope="session")
def data():
    return load_data()
