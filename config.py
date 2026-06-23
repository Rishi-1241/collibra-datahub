from dataclasses import dataclass
import os
from dotenv import load_dotenv


def _as_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y"}


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


@dataclass(frozen=True)
class Settings:
    collibra_base_url: str
    collibra_username: str
    collibra_password: str
    collibra_page_size: int
    collibra_verify_ssl: bool

    datahub_gms_url: str
    datahub_token: str | None
    datahub_env: str
    default_data_platform: str


def get_settings() -> Settings:
    load_dotenv()

    return Settings(
        collibra_base_url=_required("COLLIBRA_BASE_URL").rstrip("/"),
        collibra_username=_required("COLLIBRA_USERNAME"),
        collibra_password=_required("COLLIBRA_PASSWORD"),
        collibra_page_size=int(os.getenv("COLLIBRA_PAGE_SIZE", "100")),
        collibra_verify_ssl=_as_bool(os.getenv("COLLIBRA_VERIFY_SSL"), True),

        datahub_gms_url=os.getenv("DATAHUB_GMS_URL", "http://localhost:8080").rstrip("/"),
        datahub_token=os.getenv("DATAHUB_TOKEN") or None,
        datahub_env=os.getenv("DATAHUB_ENV", "PROD"),
        default_data_platform=os.getenv("DEFAULT_DATA_PLATFORM", "collibra"),
    )