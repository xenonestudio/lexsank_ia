# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Configuración tipada de Lexai Ultimate cargada desde variables de entorno."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

TtsMode = Literal["auto", "local", "colab"]


class Settings(BaseSettings):
    """Parámetros de ejecución validados con Pydantic v2."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    LEXAI_ENV: str = "development"
    LEXAI_VERSION: str = "0.1.0"
    LEXAI_HOST: str = "127.0.0.1"
    LEXAI_PORT: int = Field(default=8080, ge=1, le=65535)
    LEXAI_DB_PATH: str = "./data/lexai.sqlite3"

    LOCAL_PUBLIC_BASE_URL: str = "https://localpc.lexsank.xyz"
    CPANEL_DDNS_UPDATE_URL: str = ""
    DDNS_UPDATE_INTERVAL_S: int = Field(default=300, ge=60, le=86400)
    DDNS_REQUEST_TIMEOUT_S: float = Field(default=10.0, gt=0.5, le=60.0)

    TTS_MODE: TtsMode = "colab"
    LOCAL_TTS_HOST: str = "http://127.0.0.1:8000"
    LOCAL_TTS_MODEL: str = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
    TTS_LOCAL_PROBE_TIMEOUT_S: float = Field(default=2.0, gt=0.2, le=10.0)

    COLAB_API_BASE_URL: str = ""
    COLAB_API_TOKEN: str = ""
    COLAB_REQUEST_TIMEOUT_S: float = Field(default=60.0, gt=1.0, le=300.0)

    CPANEL_MIRROR_URL: str = "https://ia.lexsank.xyz"
    CPANEL_DOC_ROOT: str = "/public_html/ia"
    CPANEL_API_TOKEN: str = ""
    CPANEL_REQUEST_TIMEOUT_S: float = Field(default=10.0, gt=0.5, le=60.0)

    MOBILE_SYNC_TOKEN: str = ""
    TELEMETRY_ADMIN_TOKEN: str = ""

    GOOGLE_DRIVE_FOLDER_ID: str = "1OwCTlX2i-1u0LruhilXifP7jHdnfACtp"
    GOOGLE_APPLICATION_CREDENTIALS: str = "./secrets/credentials.json"

    MASTER_ADMIN_USERNAME: str = ""
    MASTER_ADMIN_EMAIL: str = ""
    MASTER_ADMIN_PASSWORD: str = ""

    CORS_ALLOWED_ORIGINS: str = "https://ia.lexsank.xyz,https://localpc.lexsank.xyz"

    @property
    def cors_origins_list(self) -> list[str]:
        """Devuelve la lista limpia de orígenes permitidos para CORS."""
        return [o.strip() for o in self.CORS_ALLOWED_ORIGINS.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Singleton cacheado de configuración."""
    return Settings()
