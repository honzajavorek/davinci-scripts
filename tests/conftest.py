import pytest

from davinci_scripts.beats.detect import Detector


@pytest.fixture(scope="session")
def detector():
    return Detector()
