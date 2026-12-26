from __future__ import annotations

import os
import sys

from loguru import logger
from pydantic_settings import BaseSettings, SettingsConfigDict

LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)

logger.remove()
logger.add(sys.stderr, format=LOG_FORMAT, level="INFO")

try:
    os.makedirs("/data", exist_ok=True)
    logger.add("/data/app.log", format=LOG_FORMAT, level="DEBUG", rotation="10 MB", retention="5 days")
except Exception:
    logger.warning("Could not create /data/app.log — logging to stderr only")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)

    pageindex_url: str = "http://pageindex:8000"
    pageindex_timeout: int = 2400

    sec_api_key: str = ""
    openai_api_key: str = ""

    data_dir: str = "/data"
    trees_dir: str = "/data/trees"
    pdfs_dir: str = "/data/pdfs"
    registry_path: str = "/data/registry/registry.json"


logger.info("Loading application configuration")
settings = Settings()
logger.info(
    f"Config loaded: pageindex_url={settings.pageindex_url}, "
    f"sec_api_key={'***' if settings.sec_api_key else '(not set)'}"
)
