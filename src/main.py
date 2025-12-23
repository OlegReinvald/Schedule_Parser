import logging
from pathlib import Path

from .config import get_settings
from .services.drive_client import build_drive_client
from .schedule.repository import ScheduleRepository
from .services.schedule_service import ScheduleService
from .telegram_bot.bot import build_application


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    settings = get_settings()
    drive_client = None
    if settings.use_drive:
        drive_client = build_drive_client(settings.service_account_key)

    repo = ScheduleRepository(
        local_path=Path(settings.schedule_local_path),
        drive_client=drive_client,
        drive_file_id=settings.schedule_drive_file_id,
    )
    schedule_service = ScheduleService(repo)

    app = build_application(schedule_service)
    app.run_polling()


if __name__ == "__main__":
    main()
