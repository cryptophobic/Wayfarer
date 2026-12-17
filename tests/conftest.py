import pytest

from worldgen import generate

SEEDS = range(300)


@pytest.fixture(scope="session")
def worlds():
    return [generate(s) for s in SEEDS]


# a few big worlds (generate(fat=True)), seed 3 among them: it is the one the game ships
FAT_SEEDS = (3, 5, 6, 9, 11)


@pytest.fixture(scope="session")
def fat_worlds():
    return [generate(s, 180, 132, fat=True) for s in FAT_SEEDS]
