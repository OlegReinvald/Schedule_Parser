from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd

from .models import DaySchedule, Lesson


class ScheduleParser:
    """
    Адаптированный парсер под «матрицу» расписания с колонками:
    - A: день недели
    - B: время занятий (формат “8.15 - 9.35” или “8:15–9:35”)
    - C..: группы/потоки (названия в строках заголовка)

    Логика:
    1) Находит строку с «день недели» + «время занятий».
    2) Берёт названия групп из этой строки и следующих двух (поддержка merged-ячееек).
    3) Идёт вниз по строкам, отслеживая текущий день и интервал времени.
    4) Для каждой непустой ячейки группы создаёт запись пары (день, время, группа):
       - первый текст — title, остальное — notes/teacher/room по эвристике.
    5) День превращается в конкретную дату текущей недели (понедельник — сегодня - weekday()).
    """

    WEEKDAY_MAP = {
        "понедельник": 0,
        "вторник": 1,
        "среда": 2,
        "четверг": 3,
        "пятница": 4,
        "суббота": 5,
        "воскресенье": 6,
    }

    TIME_RE = re.compile(r"(\d{1,2}[.:]\d{2})\s*[-–]\s*(\d{1,2}[.:]\d{2})")

    def parse(self, file_path: Path) -> List[DaySchedule]:
        sheets = pd.read_excel(file_path, sheet_name=None, header=None)
        lessons: List[Lesson] = []
        for _, sheet in sheets.items():
            lessons.extend(self._parse_sheet_matrix(sheet))

        # Группируем по дате
        grouped: Dict[date, List[Lesson]] = {}
        for lesson in lessons:
            grouped.setdefault(lesson_day(lesson), []).append(lesson)

        day_schedules: List[DaySchedule] = []
        for day_dt, lessons_for_day in grouped.items():
            lessons_for_day.sort(key=lambda l: l.start)
            day_schedules.append(DaySchedule(day=day_dt, lessons=lessons_for_day))

        day_schedules.sort(key=lambda d: d.day)
        return day_schedules

    # ---- sheet parsing ----

    def _parse_sheet_matrix(self, df: pd.DataFrame) -> List[Lesson]:
        header_row = self._find_header_row(df)
        if header_row is None:
            return []

        group_columns = self._extract_group_columns(df, header_row)
        if not group_columns:
            return []

        current_day: Optional[str] = None
        current_time: Optional[Tuple[time, time]] = None

        # Находим понедельник текущей недели, чтобы привязать даты
        base_monday = date.today() - timedelta(days=date.today().weekday())

        lessons: Dict[Tuple[str, str], Lesson] = {}

        blocks = _build_blocks(group_columns)
        col_to_block = {}
        for idx, block in enumerate(blocks):
            for c in block:
                col_to_block[c] = idx

        for _, row in df.iloc[header_row + 1 :].iterrows():
            day_candidate = _norm(row.iloc[0])
            if day_candidate in self.WEEKDAY_MAP:
                current_day = day_candidate

            time_candidate = _parse_time(row.iloc[1])
            if time_candidate:
                current_time = time_candidate

            if not current_day or not current_time:
                continue

            # Берём значения строки
            row_vals = {
                col_idx: row.iloc[col_idx]
                for col_idx in group_columns.keys()
                if not _is_empty(row.iloc[col_idx])
            }
            shared_count = len(row_vals)
            # Подсчёт по блокам (потокам)
            block_counts: Dict[int, int] = {}
            for c in row_vals:
                b = col_to_block.get(c)
                if b is None:
                    continue
                block_counts[b] = block_counts.get(b, 0) + 1
            blocks_with_vals = {b for b, cnt in block_counts.items() if cnt > 0}

            # Если в строке есть значения в нескольких потоках, а внутри потока только одна ячейка,
            # считаем, что это общее занятие на поток и размножаем на все группы потока.
            active_blocks = []
            for block in blocks:
                vals = {c: row_vals.get(c) for c in block if c in row_vals}
                vals = {k: v for k, v in vals.items() if v is not None}
                if vals:
                    active_blocks.append((block, vals))
            if len(active_blocks) >= 2:
                for block, vals in active_blocks:
                    if len(vals) == 1:
                        val = next(iter(vals.values()))
                        for c in block:
                            row_vals.setdefault(c, val)

            for col_idx, group_name in group_columns.items():
                val = row_vals.get(col_idx)
                if _is_empty(val):
                    continue
                text = str(val).strip()
                key = (current_day, f"{current_time[0]}-{current_time[1]}-{group_name}")
                b_id = col_to_block.get(col_idx)
                lesson_type = _detect_lesson_type(
                    text=text,
                    shared_count=shared_count,
                    block_count=block_counts.get(b_id, 0),
                    blocks_with_vals=len(blocks_with_vals),
                )

                if key not in lessons:
                    # При инициализации пытаемся распознать тип значения.
                    initial_title = "" if _looks_room(text) or _looks_teacher(text) else text
                    lessons[key] = Lesson(
                        title=initial_title,
                        group=group_name,
                        start=current_time[0],
                        end=current_time[1],
                        lesson_type=lesson_type,
                        teacher=text if _looks_teacher(text) else None,
                        room=text if _looks_room(text) else None,
                        notes=None if initial_title or _looks_room(text) or _looks_teacher(text) else text,
                    )
                else:
                    lesson = lessons[key]
                    # если одна из записей лекция, оставляем лекцию
                    if lesson.lesson_type != "lecture" and lesson_type == "lecture":
                        lesson.lesson_type = "lecture"
                    if lesson.title == "" and not _looks_room(text) and not _looks_teacher(text):
                        lesson.title = text
                    elif lesson.room is None and _looks_room(text):
                        lesson.room = text
                    elif lesson.teacher is None and _looks_teacher(text):
                        lesson.teacher = text
                    else:
                        lesson.notes = f"{lesson.notes}; {text}" if lesson.notes else text

        # Присваиваем реальную дату текущей недели
        result: List[Lesson] = []
        for key, lesson in lessons.items():
            day_name = key[0]
            weekday_idx = self.WEEKDAY_MAP.get(day_name, 0)
            lesson_date = base_monday + timedelta(days=weekday_idx)
            # Поднимаем дату в notes? нет, но сохраним через helper
            lesson._day = lesson_date  # type: ignore[attr-defined]
            if lesson.title == "" and lesson.room:
                lesson.title = lesson.room
            _normalize_lesson_fields(lesson)
            result.append(lesson)
        return result

    def _find_header_row(self, df: pd.DataFrame) -> Optional[int]:
        for idx, row in df.iterrows():
            left = _norm(row.iloc[0])
            right = _norm(row.iloc[1]) if len(row) > 1 else ""
            if left == "день недели" and "время" in right:
                return idx
        return None

    def _extract_group_columns(self, df: pd.DataFrame, header_row: int) -> Dict[int, str]:
        """
        Собираем названия групп из нескольких строк (обычно: кафедра в одной строке,
        номер группы в следующей). Берём до 4 строк после заголовка, отбрасываем
        служебные строки (даты, кураторские часы) и формируем что-то вроде
        "КТС 4 группа".
        """
        group_columns: Dict[int, str] = {}
        max_rows = 4  # сколько строк после заголовка смотрим

        for col_idx in range(2, df.shape[1]):
            parts: List[str] = []
            for offset in range(max_rows):
                r_idx = header_row + offset
                if r_idx >= len(df):
                    break
                val = df.iat[r_idx, col_idx]
                if _is_empty(val):
                    continue
                txt = str(val).strip()
                if _looks_noise(txt):
                    continue
                if txt not in parts:  # не добавляем дубликаты
                    parts.append(txt)
            if parts:
                group_columns[col_idx] = _compose_group_label(parts)

        # Если внутри одного блока (потока) у каких-то колонок нет номера группы,
        # но у соседей он есть, копируем цифры, чтобы получить, например,
        # "БМИ 3 группа" рядом с "ДМА 3 группа".
        blocks = _build_blocks(group_columns)
        for block in blocks:
            # Собираем цифры по колонкам блока
            digits_map: Dict[int, Optional[str]] = {}
            for col in block:
                label = group_columns[col]
                m = re.search(r"(\d+)", label)
                digits_map[col] = m.group(1) if m else None

            # Заполняем пропуски цифр вперёд и назад
            last_digit: Optional[str] = None
            for col in block:
                if digits_map[col]:
                    last_digit = digits_map[col]
                elif last_digit:
                    digits_map[col] = last_digit
            last_digit = None
            for col in reversed(block):
                if digits_map[col]:
                    last_digit = digits_map[col]
                elif last_digit:
                    digits_map[col] = last_digit

            # Если так и не нашли ни одной цифры — присвоим по порядку внутри блока
            if all(v is None for v in digits_map.values()):
                for idx, col in enumerate(block, start=1):
                    label = group_columns[col]
                    if not re.search(r"\d", label):
                        group_columns[col] = f"{label} {idx} группа"
                continue

            # Проставляем найденные цифры в подписи
            for col in block:
                label = group_columns[col]
                if re.search(r"\d", label):
                    continue
                digit = digits_map[col]
                if not digit:
                    continue
                suffix = " группа" if "группа" not in label.lower() else ""
                group_columns[col] = f"{label} {digit}{suffix}".strip()
        return group_columns


# ---- helpers ----

def _parse_time(value) -> Optional[Tuple[time, time]]:
    if _is_empty(value):
        return None
    text = str(value).strip()
    match = ScheduleParser.TIME_RE.search(text)
    if not match:
        return None
    start_raw, end_raw = match.groups()
    start_t = datetime.strptime(start_raw.replace(".", ":"), "%H:%M").time()
    end_t = datetime.strptime(end_raw.replace(".", ":"), "%H:%M").time()
    return start_t, end_t


def _looks_room(text: str) -> bool:
    # Простая эвристика: короткие числа или числа с буквами
    return bool(re.fullmatch(r"[0-9]{2,4}[A-Za-zА-Яа-я]*", text))


def _looks_teacher(text: str) -> bool:
    """
    Эвристика для преподавателя: ищем инициалы или должность.
    """
    low = text.lower()
    if re.search(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]?\.", text):
        return True
    if any(k in low for k in ["доцент", "профессор", "преподаватель", "лектор", "ассистент"]):
        return True
    return False


def _is_empty(val) -> bool:
    return val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == ""


def _norm(val) -> str:
    return str(val).strip().lower() if not _is_empty(val) else ""


def lesson_day(lesson: Lesson) -> date:
    """
    Возвращает сохранённую дату (устанавливается в _parse_sheet_matrix).
    """
    stored = getattr(lesson, "_day", None)
    if isinstance(stored, date):
        return stored
    return date.today()


def _looks_noise(text: str) -> bool:
    """Отфильтровываем даты/служебные строки из шапки."""
    low = text.lower()
    if re.search(r"\d{2}\.\d{2}\.\d{4}", text):
        return True
    if "куратор" in low or "эстафета" in low:
        return True
    if low.startswith("день") or low.startswith("время"):
        return True
    return False


def _compose_group_label(parts: List[str]) -> str:
    """
    Строим человекочитаемое имя группы: пытаемся достать кафедру + номер группы.
    Пример: ["КТС", "4 группа", "01.09.2025 г."] -> "КТС 4 группа"
    """
    if not parts:
        return ""

    # первый элемент считаем кафедрой/кодом, если он буквенный
    code = None
    if re.fullmatch(r"[A-Za-zА-Яа-я]+", parts[0]):
        code = parts[0]

    # ищем номер группы в любых частях
    digits = None
    for p in parts:
        m = re.search(r"(\d+)\s*группа", p.lower())
        if m:
            digits = m.group(1)
            break
        m2 = re.search(r"(\d+)", p)
        if m2:
            digits = m2.group(1)
            break

    if digits and code:
        return f"{code} {digits} группа"
    if digits:
        return f"{digits} группа"
    if code:
        return code
    # иначе просто склеиваем
    return " ".join(parts)


def _build_blocks(group_columns: Dict[int, str]) -> List[List[int]]:
    """
    Потоки идут блоками колонок, разделёнными пустыми столбцами.
    Группируем соседние индексы колонок (разрыв >1 => новый блок).
    """
    blocks: List[List[int]] = []
    current: List[int] = []
    prev = None
    for col in sorted(group_columns.keys()):
        if prev is not None and col - prev > 1:
            if current:
                blocks.append(current)
            current = []
        current.append(col)
        prev = col
    if current:
        blocks.append(current)
    return blocks


def _detect_lesson_type(
    text: str,
    shared_count: int,
    block_count: int,
    blocks_with_vals: int,
) -> str:
    """
    Эвристика типа занятия:
    - Если в блоке (потоке) более 1 ячейки в строке -> практика.
    - Если в строке значения есть в нескольких блоках (по одной ячейке) -> лекция.
    - Д/С: если в блоке более 1 ячейки -> практика, иначе лекция.
    - В остальных случаях: если всего одна ячейка в строке -> практика.
    """
    low = text.lower()
    is_ds = "д/с" in low or "д\\с" in low

    if is_ds:
        return "practice" if block_count > 1 else "lecture"

    # Несколько ячеек в блоке => практика
    if block_count > 1:
        return "practice"

    # Значения в нескольких блоках, но по одной ячейке => лекция
    if blocks_with_vals > 1:
        return "lecture"

    # Одна ячейка в строке => практика
    return "practice"


def _normalize_lesson_fields(lesson: Lesson) -> None:
    """
    Дополнительная нормализация после сборки ячеек:
    - переносим номер аудитории в room;
    - если учитель на самом деле предмет, а преподаватель в notes — переставляем;
    - если title пуст, вытягиваем тему из teacher/notes.
    """
    # Если title похож на аудиторию — отправляем в room и очищаем title
    if lesson.title and _looks_room(lesson.title):
        if not lesson.room:
            lesson.room = lesson.title
        lesson.title = ""

    # Если notes содержит преподавателя, а teacher пуст — переносим
    if lesson.notes and _looks_teacher(lesson.notes) and not lesson.teacher:
        lesson.teacher, lesson.notes = lesson.notes, None

    # Если teacher не похож на преподавателя, но notes похож — меняем
    if lesson.teacher and not _looks_teacher(lesson.teacher):
        if lesson.notes and _looks_teacher(lesson.notes):
            lesson.teacher, lesson.notes = lesson.notes, lesson.teacher

    # Если title пуст, а teacher выглядит как предмет — переносим в title
    if not lesson.title and lesson.teacher and not _looks_teacher(lesson.teacher):
        lesson.title, lesson.teacher = lesson.teacher, None

    # Если title пуст, а в notes предмет — переносим в title
    if not lesson.title and lesson.notes and not _looks_teacher(lesson.notes):
        lesson.title, lesson.notes = lesson.notes, None

    # Разбираем notes на части: преподаватель / аудитория / прочее
    if lesson.notes:
        parts = re.split(r"[;]", lesson.notes)
        leftovers: List[str] = []
        for part in parts:
            p = part.strip()
            if not p:
                continue
            if not lesson.teacher and _looks_teacher(p):
                lesson.teacher = p
                continue
            if not lesson.room and _looks_room(p):
                lesson.room = p
                continue
            leftovers.append(p)
        lesson.notes = "; ".join(leftovers) if leftovers else None
