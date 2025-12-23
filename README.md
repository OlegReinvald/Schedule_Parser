# Telegram Schedule Bot (skeleton)

Проект для Telegram-бота, который отдает расписание из предопределенного файла (локальный XLSX или копия с Google Drive). Уже есть парсер под «матричное» расписание (колонки: день недели / время / группы по столбцам), как в примерах `Расписание занятий ...xlsx`.

## Стек и зависимости
- Python 3.11+
- `python-telegram-bot` — взаимодействие с Telegram.
- `google-api-python-client`, `google-auth` — скачивание файлов из Google Drive сервисным аккаунтом.
- `pydantic` + `python-dotenv` — конфигурация из `.env`.
- `pandas` + `openpyxl` — парсинг XLSX расписания.

## Структура
```
├── README.md
├── .env.example           # Образец переменных окружения
├── requirements.txt
├── data/
│   └── samples/           # Примеры расписаний (xlsx)
└── src/
    ├── config.py          # Настройки/окружение
    ├── main.py            # Точка входа Telegram-бота
    ├── services/
    │   ├── drive_client.py      # Клиент Google Drive (берём идею из code.txt)
    │   └── schedule_service.py  # Координация парсера + источников
    ├── schedule/
    │   ├── models.py      # Типы расписания (день, пара, аудитория)
    │   ├── parser.py      # Парсинг XLSX в модели
    │   └── repository.py  # Источник данных: локально или с Drive
    └── telegram_bot/
        ├── bot.py         # Регистрация хэндлеров, команды
        └── __init__.py
```

## Как запустить локально
1) Создать `.env` на основе `.env.example` (токен бота и опционально ключ сервисного аккаунта).
2) Установить зависимости:
```bash
pip install -r requirements.txt
```
3) Положить расписание в `data/samples/` или указать `SCHEDULE_DRIVE_FILE_ID` для скачивания. Если хотите выбрать конкретный файл, пропишите `SCHEDULE_LOCAL_PATH=Расписание занятий 1 курс 1 семестр 2025-2026.xlsx` (или иной путь).
4) Запуск:
```bash
python -m src.main
```

## Конфигурация (`.env`)
- `TELEGRAM_BOT_TOKEN` — токен бота от BotFather.
- `USE_DRIVE` — временно держите `false`, чтобы брать только локальный файл. Поставьте `true`, если хотите скачивать с Google Drive.
- `SERVICE_ACCOUNT_KEY` — JSON сервисного аккаунта в одну строку (как в примере из code.txt). Нужен, только если `USE_DRIVE=true`.
- `SCHEDULE_DRIVE_FILE_ID` — ID файла расписания в Google Drive (опционально, только при `USE_DRIVE=true`).
- `SCHEDULE_LOCAL_PATH` — путь к локальному XLSX по умолчанию (`data/samples/schedule.xlsx`).

## Следующие шаги
- Дописать реальные хэндлеры в `src/telegram_bot/bot.py`: команды `/start`, `/today`, `/tomorrow`, выбор группы/потока.
- Допилить `ScheduleParser` под конкретный формат файла (названия листов, колонки, временные слоты).
- Добавить кеширование расписания и автообновление по расписанию.
