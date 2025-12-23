import io
import json
from typing import Optional

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from googleapiclient.errors import HttpError

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


class GoogleDriveClient:
    """
    Минимальный клиент Google Drive, основанный на сервисном аккаунте.
    Нужен только для скачивания файла расписания по file_id.
    """

    def __init__(self, service_account_key: str):
        if not service_account_key:
            raise ValueError("SERVICE_ACCOUNT_KEY is required to use Google Drive")
        info = json.loads(service_account_key)
        credentials = service_account.Credentials.from_service_account_info(
            info, scopes=SCOPES
        )
        # build(...) достаточно для простых скачиваний
        self._service = build("drive", "v3", credentials=credentials, cache_discovery=False)

    def download_file(self, file_id: str) -> bytes:
        """
        Скачивает содержимое файла из Google Drive по file_id.
        Если файл — Google Sheet, экспортирует в XLSX.
        Возвращает бинарные данные файла.
        """
        meta = self._service.files().get(fileId=file_id, fields="mimeType,name").execute()
        mime = meta.get("mimeType")

        if mime == "application/vnd.google-apps.spreadsheet":
            request = self._service.files().export_media(
                fileId=file_id,
                mimeType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        else:
            request = self._service.files().get_media(fileId=file_id)

        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)

        done = False
        while not done:
            _, done = downloader.next_chunk()

        return buffer.getvalue()


def build_drive_client(service_account_key: Optional[str]) -> Optional[GoogleDriveClient]:
    """
    Возвращает готовый клиент, если ключ задан, иначе None.
    Удобно использовать при инициализации приложения.
    """
    if not service_account_key:
        return None
    return GoogleDriveClient(service_account_key)
