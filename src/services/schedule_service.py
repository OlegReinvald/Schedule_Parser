from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional
import re

from ..schedule.models import DaySchedule
from ..schedule.repository import ScheduleRepository


class ScheduleService:
    """
    Сервисный слой для выдачи расписания. Группирует дни и даёт удобные методы.
    """

    def __init__(self, repository: ScheduleRepository):
        self.repository = repository

    def get_day(self, target_date: date, group: Optional[str] = None) -> Optional[DaySchedule]:
        schedules = self.repository.load()
        for day in schedules:
            if day.day == target_date:
                if not group:
                    return day
                filtered_lessons = [l for l in day.lessons if _group_matches(l.group, group)]
                if filtered_lessons:
                    return DaySchedule(day=day.day, lessons=filtered_lessons)
        return None

    def get_today(self, group: Optional[str] = None) -> Optional[DaySchedule]:
        return self.get_day(date.today(), group)

    def get_tomorrow(self, group: Optional[str] = None) -> Optional[DaySchedule]:
        return self.get_day(date.today() + timedelta(days=1), group)

    def list_days(self) -> List[DaySchedule]:
        return self.repository.load()


def _group_matches(lesson_group: Optional[str], query: str) -> bool:
    """
    Сопоставляем группу гибко:
    - точное совпадение (без регистра)
    - номер группы (например, '4' против '4 группа')
    """
    if not lesson_group:
        return False
    lg = lesson_group.strip().lower()
    q = query.strip().lower()
    if lg == q:
        return True

    # Если в запросе только цифры — ищем эти цифры в названии группы
    q_digits = "".join(re.findall(r"\d+", q))
    lg_digits = "".join(re.findall(r"\d+", lg))
    if q_digits and lg_digits:
        return q_digits == lg_digits

    # Если цифр нет, проверяем подстроку
    return q in lg
