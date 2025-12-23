from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Optional

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    Defaults,
)

from ..config import get_settings
from ..services.schedule_service import ScheduleService
from ..schedule.models import DaySchedule

logger = logging.getLogger(__name__)


def build_application(schedule_service: ScheduleService) -> Application:
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")

    defaults = Defaults(parse_mode=ParseMode.HTML)

    app = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .defaults(defaults)
        .build()
    )

    app.bot_data["schedule_service"] = schedule_service

    app.add_handler(CommandHandler("start", _start))
    app.add_handler(CommandHandler("today", _today))
    app.add_handler(CommandHandler("tomorrow", _tomorrow))
    app.add_handler(CommandHandler("date", _date))
    return app


async def _start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Привет! Я покажу расписание.\n"
        "Команды:\n"
        "/today [группа] — расписание на сегодня\n"
        "/tomorrow [группа] — расписание на завтра\n"
        "/date YYYY-MM-DD [группа] — расписание на дату"
    )


async def _today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    group = _first_arg(context)
    await _send_schedule(update, context, target_date=date.today(), group=group)


async def _tomorrow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    group = _first_arg(context)
    await _send_schedule(update, context, target_date=date.today(), group=group, delta_days=1)


async def _date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Укажите дату в формате YYYY-MM-DD, например: /date 2025-02-01 [группа]")
        return
    try:
        target = datetime.strptime(context.args[0], "%Y-%m-%d").date()
    except ValueError:
        await update.message.reply_text("Неверный формат. Используйте YYYY-MM-DD.")
        return

    group = context.args[1] if len(context.args) > 1 else None
    await _send_schedule(update, context, target_date=target, group=group)


async def _send_schedule(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    target_date: date,
    group: Optional[str],
    delta_days: int = 0,
) -> None:
    if delta_days:
        target_date = target_date + timedelta(days=delta_days)
    schedule_service: ScheduleService = context.bot_data["schedule_service"]
    schedule = schedule_service.get_day(target_date, group)

    if not schedule:
        msg = f"Нет расписания на {target_date}"
        if group:
            msg += f" для группы {group}"
        await update.message.reply_text(msg)
        return

    await update.message.reply_text(_format_schedule(schedule, group))


def _format_schedule(day: DaySchedule, group: Optional[str]) -> str:
    weekday = day.day.strftime("%A")
    header = f"<b>Расписание на {day.day} ({weekday})</b>"
    lines = [header]

    for lesson in day.lessons:
        type_label = ""
        if getattr(lesson, "lesson_type", None) == "lecture":
            type_label = "[Лекция] "
        elif getattr(lesson, "lesson_type", None) == "practice":
            type_label = "[Практика] "

        line_parts = [
            f"{lesson.start.strftime('%H:%M')}–{lesson.end.strftime('%H:%M')}",
            f"{type_label}{lesson.title}".strip(),
        ]
        if lesson.group:
            line_parts.append(f"[{lesson.group}]")
        if lesson.room:
            line_parts.append(f"ауд. {lesson.room}")
        if lesson.teacher:
            line_parts.append(lesson.teacher)
        if lesson.notes:
            line_parts.append(f"({lesson.notes})")
        lines.append(" — ".join(line_parts))

    if not day.lessons:
        lines.append("Пар нет.")

    return "\n".join(lines)


def _first_arg(context: ContextTypes.DEFAULT_TYPE) -> Optional[str]:
    return context.args[0] if context.args else None
