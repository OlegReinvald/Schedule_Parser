from dataclasses import dataclass
from datetime import date, time
from typing import List, Optional


@dataclass
class Lesson:
    title: str
    group: str
    start: time
    end: time
    lesson_type: Optional[str] = None  # lecture | practice
    teacher: Optional[str] = None
    room: Optional[str] = None
    notes: Optional[str] = None


@dataclass
class DaySchedule:
    day: date
    lessons: List[Lesson]
