
import calendar
from datetime import date, datetime, timedelta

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


class CalendarView(ft.Column):
    """
    Календарь задач с тремя режимами:

        month — месяц;
        week  — неделя;
        day   — день.

    tasks_provider:
        Функция, возвращающая актуальный список задач.

    on_task_click:
        Функция, вызываемая при нажатии на задачу.
        Получает исходный объект задачи.
    """

    def __init__(
        self,
        tasks_provider,
        on_task_click=None,
    ):
        super().__init__(
            spacing=12,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

        self.tasks_provider = tasks_provider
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

        # ---------- Задачи с некорректной датой ----------

        self.invalid_dates_count_label = ft.Text(
            "",
            size=12,
            color=CALENDAR_MUTED,
        )

        self.invalid_dates_container = ft.Column(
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

    def _get_value(
        self,
        task,
        name,
        default=None,
    ):
        if isinstance(task, dict):
            return task.get(name, default)

        return getattr(
            task,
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
        """
        Поддерживаемые форматы:

            2026-12-12
            2026/12/12
            12.12.2026
            12/12/2026
            12-12-2026
            12.12.26
            12.12.26 13:00
            12.12.2026 13:00
            2026-12-12 13:00
            2026-12-12T13:00:00

        """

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

        # ISO datetime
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

        # Остальные форматы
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
    # ПОСТРОЕНИЕ ИНТЕРФЕЙСА
    # ==================================================

    def _build(self):
        self.controls = [
            self._build_header(),

            self.weekdays_row,

            self.calendar_grid,

            ft.Container(
                height=1,
                bgcolor=CALENDAR_BORDER,
            ),

            self.selected_date_label,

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
        ]

        self._render()

    # ==================================================
    # ЗАГОЛОВОК И ПЕРЕКЛЮЧЕНИЕ РЕЖИМОВ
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
                        self._mode_button(
                            "month",
                            "Месяц",
                        ),
                        self._mode_button(
                            "week",
                            "Неделя",
                        ),
                        self._mode_button(
                            "day",
                            "День",
                        ),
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

    def _mode_button(
        self,
        mode,
        label,
    ):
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
        if mode not in (
            "month",
            "week",
            "day",
        ):
            return

        self.view_mode = mode

        self._render()

    # ==================================================
    # ДНИ НЕДЕЛИ
    # ==================================================

    def _build_weekdays(self):
        names = [
            "Пн",
            "Вт",
            "Ср",
            "Чт",
            "Пт",
            "Сб",
            "Вс",
        ]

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
                for name in names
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

        self.current_month = self.selected_date.replace(
            day=1
        )

        self._render()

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

        self.current_month = self.selected_date.replace(
            day=1
        )

        self._render()

    def go_to_today(self, e=None):
        self.selected_date = date.today()

        self.current_month = date.today().replace(
            day=1
        )

        self._render()

    # ==================================================
    # ГЛАВНАЯ ОТРИСОВКА
    # ==================================================

    def _render(self):
        tasks = self._get_tasks()

        self.weekdays_row.visible = (
            self.view_mode == "month"
        )

        if self.view_mode == "month":
            self._render_month(tasks)

        elif self.view_mode == "week":
            self._render_week(tasks)

        elif self.view_mode == "day":
            self._render_day(tasks)

        self._render_undated_tasks(tasks)

        self._render_invalid_date_tasks(tasks)

    # ==================================================
    # МЕСЯЦ
    # ==================================================

    def _render_month(self, tasks):
        month_names = {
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

        self.month_label.value = (
            f"{month_names[self.current_month.month]} "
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

        self._render_selected_date(tasks)

    # ==================================================
    # НЕДЕЛЯ
    # ==================================================

    def _render_week(self, tasks):
        week_start = (
            self.selected_date
            - timedelta(
                days=self.selected_date.weekday()
            )
        )

        week_end = week_start + timedelta(days=6)

        if week_start.year == week_end.year:
            self.month_label.value = (
                f"{week_start.strftime('%d.%m')} — "
                f"{week_end.strftime('%d.%m.%Y')}"
            )
        else:
            self.month_label.value = (
                f"{week_start.strftime('%d.%m.%Y')} — "
                f"{week_end.strftime('%d.%m.%Y')}"
            )

        rows = []

        # На широком экране семь дней располагаются
        # в одну строку. На узком окне можно прокручивать
        # календарь по горизонтали.
        day_cells = []

        for offset in range(7):
            day = week_start + timedelta(
                days=offset
            )

            day_cells.append(
                self._build_day_cell(
                    day,
                    tasks,
                    compact=False,
                )
            )

        rows.append(
            ft.Row(
                spacing=5,
                expand=True,
                controls=day_cells,
            )
        )

        self.calendar_grid.controls = rows

        self._render_selected_date(tasks)

    # ==================================================
    # ДЕНЬ
    # ==================================================

    def _render_day(self, tasks):
        day = self.selected_date

        weekday_names = [
            "Понедельник",
            "Вторник",
            "Среда",
            "Четверг",
            "Пятница",
            "Суббота",
            "Воскресенье",
        ]

        self.month_label.value = (
            f"{weekday_names[day.weekday()]}, "
            f"{day.strftime('%d.%m.%Y')}"
        )

        day_tasks = [
            task
            for task in tasks
            if self._get_task_date(task) == day
        ]

        self.calendar_grid.controls = [
            ft.Container(
                padding=16,
                border_radius=10,
                bgcolor=CALENDAR_TODAY,
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            day.strftime("%d.%m.%Y"),
                            size=18,
                            weight=ft.FontWeight.BOLD,
                            color=CALENDAR_TEXT,
                        ),

                        ft.Text(
                            f"Задач: {len(day_tasks)}",
                            size=13,
                            color=CALENDAR_ACCENT,
                        ),
                    ],
                ),
            )
        ]

        self._render_selected_date(tasks)

    # ==================================================
    # ЯЧЕЙКА КАЛЕНДАРЯ
    # ==================================================

    def _build_day_cell(
        self,
        day,
        tasks,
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

        weekday_names = [
            "Пн",
            "Вт",
            "Ср",
            "Чт",
            "Пт",
            "Сб",
            "Вс",
        ]

        cell_controls = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(
                        weekday_names[day.weekday()],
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
            height=(
                92
                if compact
                else 150
            ),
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

        self.current_month = selected.replace(
            day=1
        )

        self._render()

    # ==================================================
    # СПИСОК ЗАДАЧ ВЫБРАННОГО ДНЯ
    # ==================================================

    def _render_selected_date(self, tasks=None):
        if tasks is None:
            tasks = self._get_tasks()

        self.selected_date_label.value = (
            f"Задачи на "
            f"{self.selected_date.strftime('%d.%m.%Y')}"
        )

        day_tasks = [
            task
            for task in tasks
            if self._get_task_date(task)
            == self.selected_date
        ]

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

            return

        for task in day_tasks:
            self.tasks_container.controls.append(
                self._build_task_card(task)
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
            - завершения задачи.

        Повторно получает актуальный список
        через tasks_provider.
        """

        self._render()
