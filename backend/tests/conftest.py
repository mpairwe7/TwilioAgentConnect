import os
from typing import Any

import pytest

from voice_agent.config import Settings, isolated_mock_settings

_ISOLATED_ENV_VARS: tuple[str, ...] = tuple(name.upper() for name in Settings.model_fields)


def _clear_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    target_names = set(_ISOLATED_ENV_VARS)
    for key in list(os.environ):
        if key.upper() in target_names:
            monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _isolate_tests_from_local_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    _clear_settings_env(monkeypatch)


@pytest.fixture
def mock_settings(monkeypatch: pytest.MonkeyPatch) -> Any:
    _clear_settings_env(monkeypatch)

    def _build(**overrides: Any) -> Settings:
        return isolated_mock_settings(**overrides)

    return _build
