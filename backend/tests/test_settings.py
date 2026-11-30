import pytest
from pydantic import ValidationError

from errata.settings import Settings


@pytest.mark.parametrize("field,value", [
    ("database_url", ""), ("database_url", "sqlite:///tmp/test.db"),
    ("database_url", "postgresql://localhost"),
    ("database_url", "postgresql://u:p@localhost:99999/db"),
    ("queue_url", "http://localhost:6379"), ("queue_url", "redis://"),
    ("queue_url", "redis://localhost/nope"),
    ("probe_timeout_seconds", 0), ("probe_timeout_seconds", -1),
    ("probe_timeout_seconds", 11), ("probe_timeout_seconds", float("nan")),
])
def test_invalid_configuration_fails_before_startup(field, value):
    with pytest.raises(ValidationError):
        Settings(**{field: value})


def test_environment_configuration_and_secret_repr(monkeypatch):
    monkeypatch.setenv("ERRATA_DATABASE_URL", "postgresql://owner:secret@localhost/errata")
    monkeypatch.setenv("ERRATA_QUEUE_URL", "redis://:queue-secret@localhost:6379/0")
    monkeypatch.setenv("ERRATA_PROBE_TIMEOUT_SECONDS", "0.5")
    settings = Settings()
    assert settings.probe_timeout_seconds == 0.5
    assert settings.database_url.get_secret_value().endswith("/errata")
    assert "secret" not in repr(settings)
