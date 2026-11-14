import pytest

from worldgen import generate

SEEDS = range(300)


@pytest.fixture(scope="session")
def worlds():
    return [generate(s) for s in SEEDS]
