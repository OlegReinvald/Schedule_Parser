from functools import lru_cache
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

# Загрузим .env при старте, чтобы не тянуть это в каждом модуле
load_dotenv()


class Settings(BaseSettings):
    telegram_bot_token: str = Field("", env="TELEGRAM_BOT_TOKEN")
    service_account_key: Optional[str] = Field(None, env="SERVICE_ACCOUNT_KEY")
    use_drive: bool = Field(False, env="USE_DRIVE")
    schedule_drive_file_id: Optional[str] = Field(None, env="SCHEDULE_DRIVE_FILE_ID")
    schedule_local_path: Path = Field(
        Path("data/samples/schedule.xlsx"), env="SCHEDULE_LOCAL_PATH"
    )

    model_config = {
        "case_sensitive": False,
    }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Простой синглтон-конфиг.
    """
    return Settings()
