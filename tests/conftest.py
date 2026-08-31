"""
Pytest global fixtures configuration
"""
import os
import pytest

@pytest.fixture(autouse=True)
def set_testing_env():
    os.environ["OPENSTUDIO_TESTING"] = "1"
    yield
    os.environ["OPENSTUDIO_TESTING"] = "0"
