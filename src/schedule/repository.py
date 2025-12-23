from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Iterable, List, Optional
import logging

from .models import DaySchedule
from .parser import ScheduleParser
from ..services.drive_client import GoogleDriveClient
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)


class ScheduleRepository:
    """
    Хранилище расписания. Может читать файл локально или качать его из Google Drive.
    """

    def __init__(
        self,
        local_path: Path,
        drive_client: Optional[GoogleDriveClient] = None,
        drive_file_id: Optional[str] = None,
    ) -> None:
        self.local_path = local_path
        self.drive_client = drive_client
        self.drive_file_id = drive_file_id
        self._parser = ScheduleParser()

    def load(self) -> List[DaySchedule]:
        file_path = self._ensure_file()
        return self._parser.parse(file_path)

    def _ensure_file(self) -> Path:
        if self.drive_client and self.drive_file_id:
            # Скачиваем во временный файл, чтобы не трогать исходные данные
            logger.info("Loading schedule from Google Drive, file_id=%s", self.drive_file_id)
            try:
                data = self.drive_client.download_file(self.drive_file_id)
                tmp_dir = Path(tempfile.mkdtemp(prefix="schedule_cache_"))
                target = tmp_dir / "schedule.xlsx"
                target.write_bytes(data)
                return target
            except HttpError as e:
                # При работе только с Drive — падаем, чтобы было видно, что не удалось скачать.
                logger.error("Failed to load from Drive: %s", e)
                raise
            except Exception as e:
                logger.error("Drive download failed: %s", e)
                raise

        # Фоллбек: локальный файл
        if not self.local_path.exists():
            raise FileNotFoundError(
                f"Schedule file not found. Provide DRIVE file id or place XLSX at {self.local_path}"
            )
        logger.info("Loading schedule from local file %s", self.local_path)
        return self.local_path
