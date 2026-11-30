from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ERRATA_", hide_input_in_errors=True)

    database_url: SecretStr | None = None
    queue_url: SecretStr | None = None
    probe_timeout_seconds: float = Field(default=2, gt=0, le=10, allow_inf_nan=False)

    @field_validator("database_url", "queue_url")
    @classmethod
    def validate_service_url(cls, value, info):
        if value is None:
            return value
        try:
            url = urlsplit(value.get_secret_value())
            port = url.port
            if not url.hostname or port == 0 or url.fragment:
                raise ValueError
            if info.field_name == "database_url":
                if url.scheme not in {"postgresql", "postgres"} or not url.username or not url.path.strip("/"):
                    raise ValueError
            elif url.scheme not in {"redis", "rediss"} or (
                url.path not in {"", "/"} and not url.path.removeprefix("/").isdigit()
            ):
                raise ValueError
        except ValueError:
            raise ValueError("invalid service URL") from None
        return value
