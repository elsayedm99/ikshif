from pathlib import Path

import pytest

from ikshif.config import Settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(backend="mock", data_dir=tmp_path / "data", mock_delay_s=0.0)
