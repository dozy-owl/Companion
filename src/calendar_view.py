
import calendar
import json
from datetime import date, datetime, timedelta, time

import flet as ft


# ---------- Цвета календаря ----------

CALENDAR_TEXT = "#0B3558"
CALENDAR_MUTED = "#7896AA"
CALENDAR_ACCENT = "#0E8AA8"
CALENDAR_TODAY = "#DDF5FF"

CALENDAR_ACTIVE = "#0E8AA8"
CALENDAR_DONE = "#39A875"
CALENDAR_OVERDUE = "#D9536F"

CALENDAR_CARD = "#FFFFFF"
CALENDAR_BORDER = "#DCECF4"
CALENDAR_BACKGROUND = "#F5FAFC"

# ---------- Настройки временной шкалы ----------

HOUR_HEIGHT = 60
DAY_HEIGHT = 24 * HOUR_HEIGHT
TIME_LABEL_WIDTH = 48
WEEK_DAY_MIN_WIDTH = 135

# Дополнительное пространство после последней секции.
SCROLL_BOTTOM_SPACE = 100

MONTH_NAMES = {
    1: "Январь",
    2: "Февраль",
    3: "Март",
    4: "Апрель",
    5: "Май",
    6: "Июнь",
    7: "Июль",
    8: "Август",
    9: "Сентябрь",
    10: "Октябрь",
    11: "Ноябрь",
    12: "Декабрь",
}

WEEKDAY_NAMES = [
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
]

WEEKDAY_SHORT = [
    "Пн",
    "Вт",
    "Ср",
    "Чт",
    "Пт",
    "Сб",
    "Вс",
]


class CalendarView(ft.Column):
    """
    Календарь задач и фактической работы.

    Режимы:
        month — месяц;
        week  — неделя с временной шкалой;
        day   — день с временной шкалой.

    tasks_provider:
        Возвращает актуальные задачи.

    sessions_provider:
        Возвращает записи из таблицы sessions.

    on_task_click:
        Вызывается при нажатии на задачу.
    """

    def __init__(
        self,
        tasks_provider,
        on_task_click=None,
        sessions_provider=None,
    ):
        super().__init__(
            spacing=12,
            expand=True,
        )

        self.tasks_provider = tasks_provider
        self.sessions_provider = sessions_provider
        self.on_task_click = on_task_click

        self.current_month = date.today().replace(day=1)
        self.selected_date = date.today()
        self.view_mode = "month"

        self.calendar = calendar.Calendar(
            firstweekday=0
        )

        # ---------- Заголовок ----------

        self.month_label = ft.Text(
            "",
            size=20,
            weight=ft.FontWeight.BOLD,
            color=CALENDAR_TEXT,
            text_align=ft.TextAlign.CENTER,
        )

        # ---------- Сетка календаря ----------

        self.calendar_grid = ft.Column(
            spacing=5,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        self.weekdays_row = self._build_weekdays()

        # ---------- Выбранный день ----------

        self.selected_date_label = ft.Text(
            "",
            size=16,
            weight=ft.FontWeight.BOLD,
            color=CALENDAR_TEXT,
        )

        self.tasks_container = ft.Column(
            spacing=8,
        )

        # ---------- Задачи без даты ----------

        self.undated_count_label = ft.Text(
            "",
            size=12,
            color=CALENDAR_MUTED,
        )

        self.undated_container = ft.Column(
            spacing=8,
        )

        # ---------- Некорректные даты ----------

        self.invalid_dates_count_label = ft.Text(
            "",
            size=12,
            color=CALENDAR_MUTED,
        )

        self.invalid_dates_container = ft.Column(
            spacing=8,
        )

        # ---------- Сессии выбранного дня ----------

        self.sessions_summary = ft.Text(
            "",
            size=12,
            color=CALENDAR_MUTED,
        )

        self.sessions_container = ft.Column(
            spacing=8,
        )

        self._build()

    # ==================================================
    # ПОЛУЧЕНИЕ ДАННЫХ
    # ==================================================

    def _get_tasks(self):
        try:
            tasks = self.tasks_provider()
            return list(tasks or [])

        except Exception as error:
            print(
                "Ошибка получения задач календаря:",
                error,
            )
            return []

    def _get_sessions(self):
        if self.sessions_provider is None:
            return []

        try:
            sessions = self.sessions_provider()
            return list(sessions or [])

        except Exception as error:
            print(
                "Ошибка получения сессий календаря:",
                error,
            )
            return []

    def _get_value(
        self,
        obj,
        name,
        default=None,
    ):
        if isinstance(obj, dict):
            return obj.get(name, default)

        try:
            return obj[name]
        except (KeyError, TypeError, IndexError):
            pass

        return getattr(
            obj,
            name,
            default,
        )

    def _get_task_title(self, task):
        title = self._get_value(
            task,
            "task_name",
        )

        if title is None:
            title = self._get_value(
                task,
                "title",
            )

        if title is None:
            title = self._get_value(
                task,
                "name",
            )

        if title is None:
            display = self._get_value(
                task,
                "display_task",
            )

            if display is not None:
                title = getattr(
                    display,
                    "value",
                    display,
                )

        return str(title or "Без названия")

    def _get_raw_task_date(self, task):
        value = self._get_value(
            task,
            "deadline",
        )

        if value is None:
            value = self._get_value(
                task,
                "date",
            )

        if value is None:
            value = self._get_value(
                task,
                "scheduled_date",
            )

        return value

    def _parse_date(self, value):
        if value is None:
            return None

        if isinstance(value, datetime):
            return value.date()

        if isinstance(value, date):
            return value

        if not isinstance(value, str):
            return None

        value = value.strip()

        if not value:
            return None

        try:
            normalized = value.replace(
                "Z",
                "+00:00",
            )

            parsed = datetime.fromisoformat(
                normalized
            )

            return parsed.date()

        except ValueError:
            pass

        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%d.%m.%Y",
            "%d/%m/%Y",
            "%d-%m-%Y",
            "%d.%m.%y",
            "%d/%m/%y",
            "%d-%m-%y",
            "%d.%m.%y %H:%M",
            "%d/%m/%y %H:%M",
            "%d-%m-%y %H:%M",
            "%d.%m.%Y %H:%M",
            "%d/%m/%Y %H:%M",
            "%d-%m-%Y %H:%M",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
        ]

        for fmt in formats:
            try:
                return datetime.strptime(
                    value,
                    fmt,
                ).date()

            except ValueError:
                continue

        return None

    def _get_task_date(self, task):
        return self._parse_date(
            self._get_raw_task_date(task)
        )

    def _is_completed(self, task):
        value = self._get_value(
            task,
            "completed",
            False,
        )

        if isinstance(value, str):
            return value.lower() in (
                "1",
                "true",
                "yes",
                "done",
                "completed",
            )

        return bool(value)

    def _is_overdue(self, task):
        if self._is_completed(task):
            return False

        task_date = self._get_task_date(task)

        return (
            task_date is not None
            and task_date < date.today()
        )

    def _get_task_color(self, task):
        if self._is_completed(task):
            return CALENDAR_DONE

        if self._is_overdue(task):
            return CALENDAR_OVERDUE

        return CALENDAR_ACTIVE

    def _get_date_status(self, task):
        raw_date = self._get_raw_task_date(task)

        if raw_date is None:
            return "undated"

        if isinstance(raw_date, str) and not raw_date.strip():
            return "undated"

        if self._get_task_date(task) is None:
            return "invalid"

        return "valid"

    # ==================================================
    # РАЗБОР ВРЕМЕНИ СЕССИЙ
    # ==================================================

    def _parse_datetime(self, value):
        if value is None:
            return None

        if isinstance(value, datetime):
            return value

        if isinstance(value, date):
            return datetime.combine(
                value,
                time.min,
            )

        if not isinstance(value, str):
            return None

        value = value.strip()

        if not value:
            return None

        try:
            return datetime.fromisoformat(
                value.replace(
                    "Z",
                    "+00:00",
                )
            )
        except ValueError:
            return None

    def _get_session_intervals(self, session):
        raw = self._get_value(
            session,
            "active_intervals_json",
            "[]",
        )

        try:
            intervals = (
                json.loads(raw)
                if isinstance(raw, str)
                else raw
            )

        except (
            json.JSONDecodeError,
            TypeError,
        ):
            intervals = []

        if not isinstance(intervals, list):
            return []

        now = datetime.now().astimezone()
        result = []

        for interval in intervals:
            if not isinstance(interval, dict):
                continue

            started = self._parse_datetime(
                interval.get("started_at")
            )

            ended = self._parse_datetime(
                interval.get("ended_at")
            )

            if started is None:
                continue

            if ended is None:
                ended = now

            if started.tzinfo is not None:
                if ended.tzinfo is None:
                    ended = ended.replace(
                        tzinfo=started.tzinfo
                    )
                else:
                    ended = ended.astimezone(
                        started.tzinfo
                    )

            elif ended.tzinfo is not None:
                ended = ended.replace(
                    tzinfo=None
                )

            if ended <= started:
                continue

            result.append({
                "started_at": started,
                "ended_at": ended,
            })

        return result

    def _get_session_title(self, session):
        return str(
            self._get_value(
                session,
                "task_name",
                "Без названия",
            )
            or "Без названия"
        )

    def _get_session_completed(self, session):
        value = self._get_value(
            session,
            "completed",
            False,
        )

        if isinstance(value, str):
            return value.lower() in (
                "1",
                "true",
                "yes",
            )

        return bool(value)

    def _get_session_color(self, session):
        return (
            CALENDAR_DONE
            if self._get_session_completed(session)
            else CALENDAR_ACTIVE
        )

    def _get_session_active_seconds(self, session):
        try:
            return max(
                0,
                int(
                    self._get_value(
                        session,
                        "active_seconds",
                        0,
                    )
                    or 0
                ),
            )
        except (TypeError, ValueError):
            return 0

    def _get_day_intervals(self, sessions, selected_day):
        result = []

        day_start = datetime.combine(
            selected_day,
            time.min,
        )

        day_end = day_start + timedelta(days=1)

        for session in sessions:
            intervals = self._get_session_intervals(
                session
            )

            for interval in intervals:
                started = interval["started_at"]
                ended = interval["ended_at"]

                local_day_start = day_start
                local_day_end = day_end

                if started.tzinfo is not None:
                    local_day_start = local_day_start.replace(
                        tzinfo=started.tzinfo
                    )

                    local_day_end = local_day_end.replace(
                        tzinfo=started.tzinfo
                    )

                overlap_start = max(
                    started,
                    local_day_start,
                )

                overlap_end = min(
                    ended,
                    local_day_end,
                )

                if overlap_end <= overlap_start:
                    continue

                start_seconds = (
                    overlap_start.hour * 3600
                    + overlap_start.minute * 60
                    + overlap_start.second
                )

                end_seconds = (
                    overlap_end.hour * 3600
                    + overlap_end.minute * 60
                    + overlap_end.second
                )

                duration = max(
                    0,
                    end_seconds - start_seconds,
                )

                if duration <= 0:
                    continue

                result.append({
                    "session": session,
                    "title": self._get_session_title(session),
                    "started_at": overlap_start,
                    "ended_at": overlap_end,
                    "start_seconds": start_seconds,
                    "end_seconds": end_seconds,
                    "duration_seconds": duration,
                    "color": self._get_session_color(session),
                })

        result.sort(
            key=lambda item: item["start_seconds"]
        )

        return result

    @staticmethod
    def _format_duration(seconds):
        seconds = max(
            0,
            int(seconds),
        )

        hours, remainder = divmod(
            seconds,
            3600,
        )

        minutes = remainder // 60

        if hours:
            return f"{hours} ч {minutes} мин"

        return f"{minutes} мин"

    @staticmethod
    def _format_day_percentage(seconds):
        percentage = seconds / 86400 * 100
        return f"{percentage:.2f}% суток"

    # ==================================================
    # ПОСТРОЕНИЕ ИНТЕРФЕЙСА
    # ==================================================

    def _build(self):
        self.header = self._build_header()

        self.content_area = ft.ListView(
            spacing=12,
            padding=ft.Padding(
                left=0,
                top=0,
                right=8,
                bottom=24,
            ),
            height=520,
            scroll=ft.ScrollMode.AUTO,
            auto_scroll=False,
            controls=[
                self.weekdays_row,
                self.calendar_grid,

                ft.Container(
                    height=1,
                    bgcolor=CALENDAR_BORDER,
                ),

                self.selected_date_label,
                self.sessions_summary,
                self.sessions_container,

                ft.Container(
                    height=1,
                    bgcolor=CALENDAR_BORDER,
                ),

                self.tasks_container,

                ft.Container(
                    height=1,
                    bgcolor=CALENDAR_BORDER,
                ),

                ft.Text(
                    "Без даты",
                    size=16,
                    weight=ft.FontWeight.BOLD,
                    color=CALENDAR_TEXT,
                ),

                self.undated_count_label,
                self.undated_container,

                ft.Container(
                    height=1,
                    bgcolor=CALENDAR_BORDER,
                ),

                ft.Text(
                    "Не удалось распознать дату",
                    size=16,
                    weight=ft.FontWeight.BOLD,
                    color=CALENDAR_TEXT,
                ),

                self.invalid_dates_count_label,
                self.invalid_dates_container,

                # Реальный дополнительный элемент в конце списка.
                # Он позволяет прокрутить последнюю секцию выше нижнего края.
                ft.Container(
                    height=SCROLL_BOTTOM_SPACE,
                ),
            ],
        )

        self.controls = [
            self.header,
            self.content_area,
        ]

        self._render()

    # ==================================================
    # ЗАГОЛОВОК
    # ==================================================

    def _build_header(self):
        return ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            spacing=5,
            controls=[
                ft.IconButton(
                    icon=ft.Icons.CHEVRON_LEFT,
                    icon_color=CALENDAR_TEXT,
                    tooltip="Назад",
                    on_click=self._previous,
                ),

                self.month_label,

                ft.Row(
                    spacing=2,
                    controls=[
                        self._mode_button("month", "Месяц"),
                        self._mode_button("week", "Неделя"),
                        self._mode_button("day", "День"),
                    ],
                ),

                ft.IconButton(
                    icon=ft.Icons.CALENDAR_TODAY,
                    icon_color=CALENDAR_ACCENT,
                    tooltip="Сегодня",
                    on_click=self.go_to_today,
                ),

                ft.IconButton(
                    icon=ft.Icons.CHEVRON_RIGHT,
                    icon_color=CALENDAR_TEXT,
                    tooltip="Вперёд",
                    on_click=self._next,
                ),
            ],
        )

    def _mode_button(self, mode, label):
        selected = self.view_mode == mode

        return ft.Container(
            padding=8,
            border_radius=7,
            bgcolor=(
                CALENDAR_ACCENT
                if selected
                else "#EDF5F8"
            ),
            on_click=lambda e, m=mode: self._set_view_mode(m),
            content=ft.Text(
                label,
                size=11,
                weight=ft.FontWeight.BOLD,
                color=(
                    "#FFFFFF"
                    if selected
                    else CALENDAR_TEXT
                ),
            ),
        )

    def _set_view_mode(self, mode):
        if mode not in ("month", "week", "day"):
            return

        if self.view_mode == mode:
            return

        self.view_mode = mode

        # Перестраиваем заголовок, чтобы обновить цвет кнопок.
        self.header = self._build_header()
        self.controls[0] = self.header

        # Обновляем содержимое календаря.
        self._render()

        self.update()

    # ==================================================
    # ДНИ НЕДЕЛИ
    # ==================================================

    def _build_weekdays(self):
        return ft.Row(
            spacing=3,
            controls=[
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        name,
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color=CALENDAR_MUTED,
                    ),
                )
                for name in WEEKDAY_SHORT
            ],
        )

    # ==================================================
    # ПЕРЕКЛЮЧЕНИЕ ДАТ
    # ==================================================

    def _previous(self, e=None):
        if self.view_mode == "day":
            self.selected_date -= timedelta(days=1)

        elif self.view_mode == "week":
            self.selected_date -= timedelta(days=7)

        else:
            year = self.current_month.year
            month = self.current_month.month - 1

            if month == 0:
                year -= 1
                month = 12

            self.current_month = date(
                year,
                month,
                1,
            )

            self.selected_date = self.current_month

        self.current_month = self.selected_date.replace(day=1)
        self._render()
        self.update()

    def _next(self, e=None):
        if self.view_mode == "day":
            self.selected_date += timedelta(days=1)

        elif self.view_mode == "week":
            self.selected_date += timedelta(days=7)

        else:
            year = self.current_month.year
            month = self.current_month.month + 1

            if month == 13:
                year += 1
                month = 1

            self.current_month = date(
                year,
                month,
                1,
            )

            self.selected_date = self.current_month

        self.current_month = self.selected_date.replace(day=1)
        self._render()
        self.update()

    def go_to_today(self, e=None):
        self.selected_date = date.today()
        self.current_month = date.today().replace(day=1)

        self._render()
        self.update()

    # ==================================================
    # ГЛАВНАЯ ОТРИСОВКА
    # ==================================================

    def _render(self):
        tasks = self._get_tasks()
        sessions = self._get_sessions()

        self.weekdays_row.visible = (
            self.view_mode == "month"
        )

        if self.view_mode == "month":
            self._render_month(tasks, sessions)

        elif self.view_mode == "week":
            self._render_week(tasks, sessions)

        elif self.view_mode == "day":
            self._render_day(tasks, sessions)

        self._render_undated_tasks(tasks)
        self._render_invalid_date_tasks(tasks)

    # ==================================================
    # МЕСЯЦ
    # ==================================================

    def _render_month(self, tasks, sessions):
        self.month_label.value = (
            f"{MONTH_NAMES[self.current_month.month]} "
            f"{self.current_month.year}"
        )

        weeks = self.calendar.monthdatescalendar(
            self.current_month.year,
            self.current_month.month,
        )

        rows = []

        for week in weeks:
            cells = []

            for day in week:
                cells.append(
                    self._build_day_cell(
                        day,
                        tasks,
                        sessions,
                    )
                )

            rows.append(
                ft.Row(
                    spacing=3,
                    expand=True,
                    controls=cells,
                )
            )

        self.calendar_grid.controls = rows

        self._render_selected_date(tasks, sessions)

    # ==================================================
    # НЕДЕЛЯ
    # ==================================================

    def _render_week(self, tasks, sessions):
        week_start = (
            self.selected_date
            - timedelta(days=self.selected_date.weekday())
        )

        week_end = week_start + timedelta(days=6)

        self.month_label.value = (
            f"{week_start.strftime('%d.%m.%Y')} — "
            f"{week_end.strftime('%d.%m.%Y')}"
        )

        day_columns = []

        for offset in range(7):
            day = week_start + timedelta(days=offset)

            day_columns.append(
                self._build_timeline_day(
                    day,
                    sessions,
                    tasks,
                    week_mode=True,
                )
            )

        timeline = ft.Row(
            spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=day_columns,
        )

        self.calendar_grid.controls = [
            ft.Row(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    ft.Container(
                        width=7 * (
                            WEEK_DAY_MIN_WIDTH + TIME_LABEL_WIDTH
                        ) + 6 * 4,
                        content=timeline,
                    )
                ],
            )
        ]

        self._render_selected_date(tasks, sessions)

    # ==================================================
    # ДЕНЬ
    # ==================================================

    def _render_day(self, tasks, sessions):
        day = self.selected_date

        self.month_label.value = (
            f"{WEEKDAY_NAMES[day.weekday()]}, "
            f"{day.strftime('%d.%m.%Y')}"
        )

        timeline = self._build_timeline_day(
            day,
            sessions,
            tasks,
            week_mode=False,
        )

        self.calendar_grid.controls = [
            ft.Row(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    timeline,
                ],
            )
        ]

        self._render_selected_date(tasks, sessions)

    # ==================================================
    # ВРЕМЕННАЯ ШКАЛА
    # ==================================================

    def _build_timeline_day(
        self,
        day,
        sessions,
        tasks,
        week_mode=False,
    ):
        intervals = self._get_day_intervals(
            sessions,
            day,
        )

        day_tasks = [
            task
            for task in tasks
            if self._get_task_date(task) == day
        ]

        total_active = sum(
            item["duration_seconds"]
            for item in intervals
        )

        day_title = (
            f"{WEEKDAY_SHORT[day.weekday()]} "
            f"{day.day}"
        )

        if week_mode:
            header = ft.Container(
                height=42,
                alignment=ft.Alignment.CENTER,
                bgcolor=(
                    CALENDAR_TODAY
                    if day == date.today()
                    else CALENDAR_BACKGROUND
                ),
                border_radius=7,
                content=ft.Column(
                    spacing=0,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            day_title,
                            size=12,
                            weight=ft.FontWeight.BOLD,
                            color=CALENDAR_TEXT,
                        ),
                        ft.Text(
                            self._format_duration(total_active),
                            size=9,
                            color=CALENDAR_MUTED,
                        ),
                    ],
                ),
            )

            day_width = WEEK_DAY_MIN_WIDTH

        else:
            header = ft.Container(
                padding=10,
                bgcolor=CALENDAR_TODAY,
                border_radius=8,
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            day.strftime("%d.%m.%Y"),
                            size=15,
                            weight=ft.FontWeight.BOLD,
                            color=CALENDAR_TEXT,
                        ),
                        ft.Text(
                            (
                                f"Фактически: "
                                f"{self._format_duration(total_active)}"
                                f" · "
                                f"{self._format_day_percentage(total_active)}"
                            ),
                            size=11,
                            color=CALENDAR_ACCENT,
                        ),
                    ],
                ),
            )

            day_width = 560

        # ---------- Подписи часов ----------

        hour_labels = []

        for hour in range(24):
            hour_labels.append(
                ft.Container(
                    width=TIME_LABEL_WIDTH - 5,
                    height=HOUR_HEIGHT,
                    alignment=ft.Alignment.TOP_RIGHT,
                    padding=ft.Padding(
                        right=5,
                        top=0,
                        left=0,
                        bottom=0,
                    ),
                    content=ft.Text(
                        f"{hour:02d}:00",
                        size=9,
                        color=CALENDAR_MUTED,
                    ),
                )
            )

        time_column = ft.Column(
            spacing=0,
            controls=hour_labels,
        )

        # ---------- Фон временной шкалы ----------

        grid_lines = []

        for hour in range(25):
            grid_lines.append(
                ft.Container(
                    left=0,
                    right=0,
                    top=hour * HOUR_HEIGHT,
                    height=1,
                    bgcolor=CALENDAR_BORDER,
                )
            )

        for hour in range(24):
            grid_lines.append(
                ft.Container(
                    left=0,
                    right=0,
                    top=hour * HOUR_HEIGHT + HOUR_HEIGHT / 2,
                    height=1,
                    bgcolor="#EDF3F6",
                )
            )

        # ---------- Рабочие интервалы ----------

        interval_controls = []

        for item in intervals:
            start = item["start_seconds"]
            end = item["end_seconds"]

            top = start / 60
            height = max(5, (end - start) / 60)

            top *= HOUR_HEIGHT / 60
            height *= HOUR_HEIGHT / 60

            duration = item["duration_seconds"]
            percent = duration / 86400 * 100

            start_text = item["started_at"].strftime("%H:%M")
            end_text = item["ended_at"].strftime("%H:%M")

            interval_controls.append(
                ft.Container(
                    left=3,
                    right=3,
                    top=top,
                    height=height,
                    padding=4,
                    border_radius=6,
                    bgcolor=ft.Colors.with_opacity(
                        0.9,
                        item["color"],
                    ),
                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    content=ft.Column(
                        spacing=1,
                        controls=[
                            ft.Text(
                                item["title"],
                                size=10 if week_mode else 12,
                                weight=ft.FontWeight.BOLD,
                                color="#FFFFFF",
                                max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(
                                f"{start_text}–{end_text}",
                                size=9,
                                color="#FFFFFF",
                            ),
                            ft.Text(
                                (
                                    f"{self._format_duration(duration)}"
                                    f" · {percent:.2f}% суток"
                                ),
                                size=8 if week_mode else 10,
                                color="#FFFFFF",
                            ),
                        ],
                    ),
                )
            )

        timeline_stack = ft.Stack(
            width=day_width,
            height=DAY_HEIGHT,
            controls=[
                *grid_lines,
                *interval_controls,
            ],
        )

        timeline_row = ft.Row(
            spacing=2,
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=[
                time_column,
                timeline_stack,
            ],
        )

        # ---------- Задачи дня ----------

        task_labels = [
            self._build_task_card(task)
            for task in day_tasks
        ]

        task_section = ft.Column(
            spacing=5,
            controls=[
                ft.Text(
                    "Задачи дня",
                    size=12,
                    weight=ft.FontWeight.BOLD,
                    color=CALENDAR_TEXT,
                ),
                *task_labels,
            ],
        )

        return ft.Container(
            width=day_width + TIME_LABEL_WIDTH,
            expand=False,
            padding=5,
            border_radius=8,
            bgcolor=CALENDAR_CARD,
            border=ft.Border.all(
                0.7,
                CALENDAR_BORDER,
            ),
            content=ft.Column(
                spacing=6,
                controls=[
                    header,
                    timeline_row,
                    task_section,
                ],
            ),
        )

    # ==================================================
    # ЯЧЕЙКА МЕСЯЦА
    # ==================================================

    def _build_day_cell(
        self,
        day,
        tasks,
        sessions=None,
        compact=True,
    ):
        is_current_month = (
            day.month == self.current_month.month
            and day.year == self.current_month.year
        )

        is_today = day == date.today()
        is_selected = day == self.selected_date

        day_tasks = [
            task
            for task in tasks
            if self._get_task_date(task) == day
        ]

        day_sessions = []

        if sessions:
            day_sessions = self._get_day_intervals(
                sessions,
                day,
            )

        if is_selected:
            background = CALENDAR_TODAY
            border = ft.Border.all(
                width=1.5,
                color=CALENDAR_ACCENT,
            )

        elif is_today:
            background = "#EFFAFF"
            border = ft.Border.all(
                width=1,
                color=CALENDAR_ACCENT,
            )

        else:
            background = CALENDAR_CARD
            border = ft.Border.all(
                width=0.7,
                color=CALENDAR_BORDER,
            )

        if not is_current_month and compact:
            day_color = "#B9C8D1"
        else:
            day_color = CALENDAR_TEXT

        task_labels = []
        limit = 2 if compact else 5

        for task in day_tasks[:limit]:
            title = self._get_task_title(task)
            color = self._get_task_color(task)

            task_labels.append(
                ft.Container(
                    padding=ft.Padding(
                        left=4,
                        top=3,
                        right=4,
                        bottom=3,
                    ),
                    border_radius=4,
                    bgcolor=color,
                    content=ft.Text(
                        title,
                        size=9,
                        color="#FFFFFF",
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                )
            )

        if len(day_tasks) > limit:
            task_labels.append(
                ft.Text(
                    f"+{len(day_tasks) - limit} ещё",
                    size=9,
                    color=CALENDAR_MUTED,
                )
            )

        total_active = sum(
            item["duration_seconds"]
            for item in day_sessions
        )

        if total_active:
            task_labels.append(
                ft.Container(
                    padding=4,
                    border_radius=4,
                    bgcolor="#E4F7F2",
                    content=ft.Text(
                        (
                            f"● {self._format_duration(total_active)} "
                            f"работы"
                        ),
                        size=9,
                        color=CALENDAR_DONE,
                        weight=ft.FontWeight.BOLD,
                    ),
                )
            )

        cell_controls = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(
                        WEEKDAY_SHORT[day.weekday()],
                        size=9,
                        color=CALENDAR_MUTED,
                    ),
                    ft.Text(
                        str(day.day),
                        size=12,
                        weight=(
                            ft.FontWeight.BOLD
                            if is_today or is_selected
                            else ft.FontWeight.NORMAL
                        ),
                        color=day_color,
                    ),
                ],
            ),
            *task_labels,
        ]

        return ft.Container(
            expand=True,
            height=92 if compact else 150,
            padding=4,
            border_radius=8,
            bgcolor=background,
            border=border,
            on_click=lambda e, d=day: self._select_date(d),
            content=ft.Column(
                spacing=3,
                controls=cell_controls,
            ),
        )

    # ==================================================
    # ВЫБОР ДАТЫ
    # ==================================================

    def _select_date(self, selected):
        self.selected_date = selected
        self.current_month = selected.replace(day=1)

        self._render()
        self.update()

    # ==================================================
    # СПИСОК ЗАДАЧ И СЕССИЙ ВЫБРАННОГО ДНЯ
    # ==================================================

    def _render_selected_date(
        self,
        tasks=None,
        sessions=None,
    ):
        if tasks is None:
            tasks = self._get_tasks()

        if sessions is None:
            sessions = self._get_sessions()

        self.selected_date_label.value = (
            f"Задачи и работа за "
            f"{self.selected_date.strftime('%d.%m.%Y')}"
        )

        day_tasks = [
            task
            for task in tasks
            if self._get_task_date(task) == self.selected_date
        ]

        day_intervals = self._get_day_intervals(
            sessions,
            self.selected_date,
        )

        total_active = sum(
            item["duration_seconds"]
            for item in day_intervals
        )

        self.sessions_summary.value = (
            f"Рабочих интервалов: {len(day_intervals)}"
            f" · Фактически: {self._format_duration(total_active)}"
            f" · {self._format_day_percentage(total_active)}"
        )

        self.sessions_container.controls = []

        if not day_intervals:
            self.sessions_container.controls.append(
                ft.Container(
                    padding=12,
                    border_radius=10,
                    bgcolor=CALENDAR_BACKGROUND,
                    content=ft.Text(
                        "За этот день нет записанных рабочих интервалов.",
                        size=12,
                        color=CALENDAR_MUTED,
                    ),
                )
            )

        else:
            for item in day_intervals:
                self.sessions_container.controls.append(
                    self._build_interval_card(item)
                )

        self.tasks_container.controls = []

        if not day_tasks:
            self.tasks_container.controls.append(
                ft.Container(
                    padding=15,
                    border_radius=10,
                    bgcolor=CALENDAR_BACKGROUND,
                    content=ft.Text(
                        "На этот день задач нет",
                        size=13,
                        color=CALENDAR_MUTED,
                    ),
                )
            )

        else:
            for task in day_tasks:
                self.tasks_container.controls.append(
                    self._build_task_card(task)
                )

    def _build_interval_card(self, item):
        duration = item["duration_seconds"]
        percent = duration / 86400 * 100

        started = item["started_at"].strftime("%H:%M")
        ended = item["ended_at"].strftime("%H:%M")

        return ft.Container(
            padding=12,
            border_radius=10,
            bgcolor=CALENDAR_CARD,
            border=ft.Border.only(
                left=ft.BorderSide(
                    width=4,
                    color=item["color"],
                )
            ),
            content=ft.Column(
                spacing=4,
                controls=[
                    ft.Text(
                        item["title"],
                        size=13,
                        weight=ft.FontWeight.BOLD,
                        color=CALENDAR_TEXT,
                    ),
                    ft.Text(
                        f"{started} — {ended}",
                        size=12,
                        color=CALENDAR_ACCENT,
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(
                                self._format_duration(duration),
                                size=11,
                                color=CALENDAR_MUTED,
                            ),
                            ft.Text(
                                f"{percent:.2f}% суток",
                                size=11,
                                color=CALENDAR_ACCENT,
                                weight=ft.FontWeight.BOLD,
                            ),
                        ],
                    ),
                ],
            ),
        )

    # ==================================================
    # КАРТОЧКА ЗАДАЧИ
    # ==================================================

    def _build_task_card(self, task):
        completed = self._is_completed(task)
        color = self._get_task_color(task)
        title = self._get_task_title(task)

        if completed:
            status = "Выполнена"

        elif self._is_overdue(task):
            status = "Просрочена"

        else:
            status = "Запланирована"

        task_date = self._get_task_date(task)

        date_text = (
            task_date.strftime("%d.%m.%Y")
            if task_date
            else "Дата не указана"
        )

        return ft.Container(
            padding=12,
            border_radius=10,
            bgcolor=CALENDAR_CARD,
            border=ft.Border.only(
                left=ft.BorderSide(
                    width=4,
                    color=color,
                )
            ),
            on_click=(
                lambda e, t=task:
                self.on_task_click(t)
                if self.on_task_click
                else None
            ),
            content=ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=9,
                        height=9,
                        border_radius=20,
                        bgcolor=color,
                    ),
                    ft.Column(
                        expand=True,
                        spacing=3,
                        controls=[
                            ft.Text(
                                title,
                                size=13,
                                weight=ft.FontWeight.W_500,
                                color=CALENDAR_TEXT,
                            ),
                            ft.Text(
                                f"{status} · {date_text}",
                                size=11,
                                color=CALENDAR_MUTED,
                            ),
                        ],
                    ),
                    ft.Icon(
                        ft.Icons.CHEVRON_RIGHT,
                        color=CALENDAR_MUTED,
                        size=18,
                    ),
                ],
            ),
        )

    # ==================================================
    # ЗАДАЧИ БЕЗ ДАТЫ
    # ==================================================

    def _render_undated_tasks(self, tasks=None):
        if tasks is None:
            tasks = self._get_tasks()

        undated_tasks = [
            task
            for task in tasks
            if self._get_date_status(task) == "undated"
        ]

        self.undated_container.controls = []

        count = len(undated_tasks)

        self.undated_count_label.value = (
            f"{count} задач"
            if count
            else "Нет задач без даты"
        )

        if not undated_tasks:
            self.undated_container.controls.append(
                ft.Text(
                    "Все задачи имеют дату.",
                    size=12,
                    color=CALENDAR_MUTED,
                )
            )
            return

        for task in undated_tasks:
            self.undated_container.controls.append(
                self._build_task_card(task)
            )

    # ==================================================
    # ЗАДАЧИ С НЕКОРРЕКТНОЙ ДАТОЙ
    # ==================================================

    def _render_invalid_date_tasks(self, tasks=None):
        if tasks is None:
            tasks = self._get_tasks()

        invalid_tasks = [
            task
            for task in tasks
            if self._get_date_status(task) == "invalid"
        ]

        self.invalid_dates_container.controls = []

        count = len(invalid_tasks)

        self.invalid_dates_count_label.value = (
            f"{count} задач"
            if count
            else "Нет задач с некорректной датой"
        )

        if not invalid_tasks:
            self.invalid_dates_container.controls.append(
                ft.Text(
                    "Все указанные даты распознаны.",
                    size=12,
                    color=CALENDAR_MUTED,
                )
            )
            return

        for task in invalid_tasks:
            raw_date = self._get_raw_task_date(task)
            title = self._get_task_title(task)

            self.invalid_dates_container.controls.append(
                ft.Container(
                    padding=12,
                    border_radius=10,
                    bgcolor="#FFF8F0",
                    border=ft.Border.only(
                        left=ft.BorderSide(
                            width=4,
                            color=CALENDAR_OVERDUE,
                        )
                    ),
                    on_click=(
                        lambda e, t=task:
                        self.on_task_click(t)
                        if self.on_task_click
                        else None
                    ),
                    content=ft.Column(
                        spacing=4,
                        controls=[
                            ft.Text(
                                title,
                                size=13,
                                weight=ft.FontWeight.W_500,
                                color=CALENDAR_TEXT,
                            ),
                            ft.Text(
                                f"Не распознана дата: {raw_date}",
                                size=11,
                                color=CALENDAR_OVERDUE,
                            ),
                        ],
                    ),
                )
            )

    # ==================================================
    # ОБНОВЛЕНИЕ
    # ==================================================

    def refresh(self):
        """
        Вызывать после:
            - создания задачи;
            - редактирования задачи;
            - удаления задачи;
            - завершения задачи;
            - изменения состояния рабочей сессии.
        """

        self._render()
        self.update()
