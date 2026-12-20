import asyncio
import inspect
import math
import os
import random
import struct
import subprocess
import sys
import tempfile
import wave
import json
import sqlite3
import time
import uuid
from pathlib import Path
from datetime import date, timedelta
from dataclasses import field
from datetime import datetime
from typing import Callable

import flet as ft

from calendar_view import CalendarView
from statistics_view import StatisticsView

# ---------- палитра (светлая, воздушная) ----------
OCEAN_TOP = "#E6F8FF"
OCEAN_MID = "#BFE9FB"
OCEAN_BOTTOM = "#86CDEE"
DEEP = "#FFFFFF"
CARD = ft.Colors.with_opacity(0.62, "#FFFFFF")
TRACK = ft.Colors.with_opacity(0.7, "#FFFFFF")
DIALOG_BG = "#F2FBFF"
FOAM = "#0B3558"
MUTED = "#3F6F92"
CYAN = "#0E8AA8"
JELLY = "#D946EF"

# Данные хранятся отдельно от исходников проекта.
DATA_DIR = Path.home() / ".companion"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "companion.sqlite3"


def db_connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_database():
    with db_connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                deadline TEXT NOT NULL DEFAULT '',
                steps_json TEXT NOT NULL DEFAULT '[]',
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                task_name TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT NOT NULL,
                active_seconds INTEGER NOT NULL,
                planned_seconds INTEGER NOT NULL DEFAULT 0,
                completed INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                step_times_json TEXT NOT NULL DEFAULT '[]'
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_started
            ON sessions(started_at);
        """)

        # Миграция старой базы: добавляем статистику микрошагов
        # и фактические интервалы работы.
        columns = {
            row["name"]
            for row in con.execute(
                "PRAGMA table_info(sessions)"
            ).fetchall()
        }

        if "step_times_json" not in columns:
            con.execute("""
                ALTER TABLE sessions
                ADD COLUMN step_times_json TEXT NOT NULL DEFAULT '[]'
            """)

        if "active_intervals_json" not in columns:
            con.execute("""
                ALTER TABLE sessions
                ADD COLUMN active_intervals_json TEXT NOT NULL DEFAULT '[]'
            """)


# ---------- обои: мягкие оттенки и лёгкие пузырьки ----------
def build_wallpaper():
    random.seed(11)
    W, H = 800, 900

    p = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice">'
    ]

    p.append(
        '<defs>'
        '<radialGradient id="b1"><stop offset="0" stop-color="#FFFFFF" stop-opacity="0.75"/>'
        '<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></radialGradient>'
        '<radialGradient id="b2"><stop offset="0" stop-color="#7FE3F0" stop-opacity="0.55"/>'
        '<stop offset="1" stop-color="#7FE3F0" stop-opacity="0"/></radialGradient>'
        '<radialGradient id="b3"><stop offset="0" stop-color="#4FA8E8" stop-opacity="0.45"/>'
        '<stop offset="1" stop-color="#4FA8E8" stop-opacity="0"/></radialGradient>'
        '<radialGradient id="bub" cx="35%" cy="30%"><stop offset="0" stop-color="#FFFFFF" stop-opacity="0.55"/>'
        '<stop offset="1" stop-color="#FFFFFF" stop-opacity="0.06"/></radialGradient>'
        '</defs>'
    )

    for cx, cy, r, g in (
        (140, 120, 460, "b1"),
        (720, 330, 420, "b2"),
        (80, 560, 400, "b2"),
        (680, 780, 480, "b3"),
        (260, 880, 420, "b3")
    ):
        p.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#{g})"/>'
        )

    for _ in range(24):
        r = random.choice((5, 7, 9, 12, 16, 22))
        x = random.randint(20, W - 20)
        y = random.randint(20, H - 20)

        p.append(
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#bub)" '
            f'stroke="#FFFFFF" stroke-opacity="0.45" stroke-width="1.2"/>'
        )

    p.append('</svg>')
    return "".join(p)


def write_assets() -> str:
    d = tempfile.mkdtemp(prefix="companion_assets_")

    with open(
        os.path.join(d, "ocean.svg"),
        "w",
        encoding="utf-8"
    ) as f:
        f.write(build_wallpaper())

    return d


ASSETS_DIR = write_assets()


# ---------- звуки ----------
SR = 22050


def _synth(path, parts, harmonics=(1.0,), decay=3.0):
    samples = []

    for f0, f1, dur, vol in parts:
        n = int(SR * dur)
        phase = [0.0] * len(harmonics)

        for i in range(n):
            t = i / n
            f = f0 + (f1 - f0) * t
            env = min(1.0, i / (SR * 0.03)) * math.exp(-decay * t)
            s = 0.0

            for k, h in enumerate(harmonics):
                phase[k] += 2 * math.pi * f * (k + 1) / SR
                s += math.sin(phase[k]) * h

            samples.append(
                s / sum(harmonics) * env * vol
            )

    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)

        w.writeframes(
            b"".join(
                struct.pack(
                    "<h",
                    int(max(-1, min(1, x)) * 32767)
                )
                for x in samples
            )
        )


def _build_sounds():
    d = tempfile.mkdtemp(prefix="companion_")

    p = {
        k: os.path.join(d, k + ".wav")
        for k in ("bubble", "bell", "whale")
    }

    _synth(
        p["bubble"],
        [(380, 900, 0.18, 0.7)],
        decay=4.0
    )

    _synth(
        p["bell"],
        [(784, 784, 0.9, 0.8), (1046, 1046, 1.2, 0.8)],
        harmonics=(1.0, 0.4, 0.15),
        decay=3.5
    )

    _synth(
        p["whale"],
        [
            (110, 220, 1.2, 0.9),
            (220, 150, 1.2, 0.9),
            (150, 90, 1.6, 0.9)
        ],
        harmonics=(1.0, 0.5, 0.2),
        decay=1.2
    )

    return p


SOUNDS = _build_sounds()
SOUND_ON = {"value": True}


def play(name: str):
    if not SOUND_ON["value"]:
        return

    path = SOUNDS[name]

    try:
        if sys.platform == "darwin":
            subprocess.Popen(["afplay", path])

        elif sys.platform.startswith("win"):
            import winsound

            winsound.PlaySound(
                path,
                winsound.SND_FILENAME | winsound.SND_ASYNC
            )

        else:
            for cmd in ("paplay", "aplay"):
                try:
                    subprocess.Popen([cmd, path])
                    break
                except FileNotFoundError:
                    continue

    except Exception:
        pass


async def _safe_focus(ctrl):
    await asyncio.sleep(0.1)

    try:
        result = ctrl.focus()

        if inspect.isawaitable(result):
            await result

    except Exception:
        pass


def focus_control(page, ctrl):
    page.run_task(_safe_focus, ctrl)


def glass(content, padding=14):
    return ft.Container(
        content=content,
        padding=padding,
        border_radius=18,
        bgcolor=CARD
    )


@ft.control
class Task(ft.Container):
    task_id: str = ""
    task_name: str = ""
    deadline: str = ""
    steps: list[dict] = field(default_factory=list)

    on_status_change: Callable[[], None] = field(
        default=lambda: None
    )
    on_delete: Callable[["Task"], None] = field(
        default=lambda task: None
    )
    on_view: Callable[["Task"], None] = field(
        default=lambda task: None
    )
    on_edit: Callable[[ft.Event, "Task"], None] = field(
        default=lambda e, task: None
    )
    on_start: Callable[["Task"], None] = field(
        default=lambda task: None
    )

    def init(self):
        self.completed = False

        if not self.task_id:
            self.task_id = str(uuid.uuid4())

        self.padding = 15
        self.border_radius = 16
        self.bgcolor = CARD
        self.margin = ft.Margin(bottom=5)
        self.on_click = self.card_clicked

        self.display_task = ft.Checkbox(
            value=False,
            label=self.task_name,
            active_color=CYAN,
            on_change=self.status_changed
        )

        self.deadline_text = ft.Text(
            f"⏰ {self.deadline}",
            size=12,
            color=ft.Colors.ORANGE_800,
            visible=bool(self.deadline)
        )

        self.content = ft.Column(
            spacing=5,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        self.display_task,
                        ft.Row(
                            spacing=0,
                            controls=[
                                ft.IconButton(
                                    ft.Icons.PLAY_CIRCLE_FILL,
                                    icon_color=CYAN,
                                    tooltip="Запустить сессию",
                                    on_click=self.start_clicked,
                                ),
                                ft.IconButton(
                                    ft.Icons.EDIT,
                                    icon_color=ft.Colors.LIGHT_BLUE_700,
                                    tooltip="Редактировать",
                                    on_click=self.edit_clicked,
                                ),
                                ft.IconButton(
                                    ft.Icons.DELETE_OUTLINE,
                                    icon_color=ft.Colors.PINK_400,
                                    tooltip="Удалить",
                                    on_click=self.delete_clicked,
                                ),
                            ]
                        )
                    ],
                ),
                self.deadline_text,
            ]
        )

    def card_clicked(self, e):
        self.on_view(self)

    def start_clicked(self, e):
        self.on_start(self)

    def edit_clicked(self, e):
        self.on_edit(e, self)

    def status_changed(self, e):
        self.completed = self.display_task.value
        self.on_status_change()

    def delete_clicked(self, e):
        self.on_delete(self)


@ft.control
class CompanionApp(ft.Column):

    def init(self):
        self.expand = True
        self.spacing = 8
        self._saved_size = None

        # ---------- СПИСОК ЗАДАЧ ----------
        self.tasks_list = ft.ListView(
            spacing=10,
            padding=10,
            height=420,
            scroll=ft.ScrollMode.AUTO,
            auto_scroll=False,
        )
        self.tasks_view = self.tasks_list

        self._view_name = "tasks"
        self._search_query = ""

        self._session_started_at = None
        self._session_started_mono = None
        self._session_active_since = None
        self._session_active_seconds = 0.0

        # Фактические интервалы работы для календаря.
        self._session_active_intervals = []
        self._session_interval_started_at = None

        self._session_task_name = ""
        self._session_planned_seconds = 0
        self._session_notes = ""

        self._session_id = None
        self._session_task = None

        # Статистика по микрошагам.
        self._session_step_times = []
        self._session_current_step_index = 0
        self._session_step_active_since = None

        self.search_field = ft.TextField(
            hint_text="Поиск задач...",
            prefix_icon=ft.Icons.SEARCH,
            dense=True,
            border_radius=14,
            on_change=self._on_search,
        )

        self.nav_bar = ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=8,
            controls=[
                ft.TextButton(
                    "Задачи",
                    icon=ft.Icons.CHECKLIST,
                    on_click=lambda e: self.show_view("tasks"),
                ),
                ft.TextButton(
                    "История",
                    icon=ft.Icons.HISTORY,
                    on_click=lambda e: self.show_view("history"),
                ),
                ft.TextButton(
                    "Календарь",
                    icon=ft.Icons.CALENDAR_MONTH,
                    on_click=lambda e: self.show_view("calendar"),
                ),
                ft.TextButton(
                    "Статистика",
                    icon=ft.Icons.QUERY_STATS,
                    on_click=lambda e: self.show_view("statistics"),
                ),
            ],
        )

        # ---------- ИСТОРИЯ ----------
        self.history_list = ft.ListView(
            spacing=8,
            padding=10,
            height=520,
            scroll=ft.ScrollMode.AUTO,
            auto_scroll=False,
        )
        self.history_view = self.history_list

        # ---------- КАЛЕНДАРЬ ----------
        self.calendar_view = CalendarView(
            tasks_provider=lambda: self.tasks_list.controls,
            on_task_click=self.show_task_details,
            sessions_provider=self._load_sessions_for_calendar,
        )

        self.empty_hint = ft.Container(
            expand=False,
            alignment=ft.Alignment.CENTER,
            content=glass(
                ft.Column(
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    tight=True,
                    controls=[
                        ft.Text("🌊", size=60),
                        ft.Text(
                            "Задач пока нет",
                            size=18,
                            color=FOAM,
                        ),
                        ft.Text(
                            "Нажмите «+», чтобы добавить первую",
                            size=13,
                            color=MUTED,
                        ),
                    ],
                ),
                padding=28,
            ),
        )

        self.filter = ft.TabBar(
            scrollable=False,
            tabs=[
                ft.Tab(label="Все"),
                ft.Tab(label="Активные"),
                ft.Tab(label="Завершённые"),
            ],
        )

        self.filter_tabs = ft.Tabs(
            length=3,
            selected_index=0,
            on_change=lambda e: self.update(),
            content=self.filter,
        )

        self.session_view = ft.Container(
            expand=True,
            visible=False,
        )

        self.header = ft.Container(
            padding=14,
            border_radius=18,
            bgcolor=CARD,
            margin=ft.Margin(bottom=4),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text(
                                greeting(),
                                size=16,
                                color=MUTED,
                            ),
                            ft.Text(
                                "Компаньон",
                                size=40,
                                weight=ft.FontWeight.BOLD,
                                color=FOAM,
                            ),
                            ft.Text(
                                "Сопроводитель задач для нейроотличных",
                                size=14,
                                color=CYAN,
                            ),
                        ],
                    ),
                    ft.Text("🐋", size=64),
                ],
            ),
        )

        self.statistics_view = StatisticsView()

        self.controls = [
            self.header,
            self.nav_bar,
            self.search_field,
            self.filter_tabs,
            self.empty_hint,
            self.tasks_view,
            self.history_view,
            self.calendar_view,
            self.statistics_view,
            self.session_view,
        ]

        init_database()
        self._load_saved_tasks()
        self._apply_visibility()

    def _load_sessions_for_calendar(self):
        with db_connect() as con:
            rows = con.execute(
                """
                SELECT
                    id,
                    task_name,
                    started_at,
                    ended_at,
                    active_seconds,
                    completed,
                    active_intervals_json
                FROM sessions
                ORDER BY started_at
                """
            ).fetchall()

        return [dict(row) for row in rows]

    def _load_saved_tasks(self):
        with db_connect() as con:
            rows = con.execute(
                "SELECT * FROM tasks ORDER BY created_at"
            ).fetchall()

        for row in rows:
            task = Task(
                task_name=row["name"],
                deadline=row["deadline"],
                steps=json.loads(row["steps_json"]),
                on_status_change=self.task_status_change,
                on_delete=self.task_delete,
                on_view=self.show_task_details,
                on_edit=self.open_task_dialog,
                on_start=self.start_session,
            )

            task.task_id = row["id"]
            task.completed = bool(row["completed"])
            task.display_task.value = task.completed

            self.tasks_list.controls.append(task)

    def _save_task(self, task):
        with db_connect() as con:
            con.execute(
                """
                INSERT INTO tasks(
                    id, name, deadline, steps_json, completed, created_at
                )
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    deadline=excluded.deadline,
                    steps_json=excluded.steps_json,
                    completed=excluded.completed
                """,
                (
                    task.task_id,
                    task.task_name,
                    task.deadline,
                    json.dumps(
                        task.steps,
                        ensure_ascii=False
                    ),
                    int(task.completed),
                    datetime.now().isoformat(timespec="seconds")
                )
            )

    def _on_search(self, e):
        self._search_query = (
            self.search_field.value or ""
        ).strip().casefold()

        self._apply_visibility()

    def _apply_visibility(self):
        if not hasattr(self, "session_view"):
            return

        in_session = self.session_view.visible
        tasks_mode = (
            self._view_name == "tasks"
            and not in_session
        )

        self.header.visible = not in_session
        self.nav_bar.visible = not in_session
        self.search_field.visible = tasks_mode
        self.filter_tabs.visible = tasks_mode

        self.tasks_view.visible = tasks_mode

        self.history_view.visible = (
            self._view_name == "history"
            and not in_session
        )

        self.calendar_view.visible = (
            self._view_name == "calendar"
            and not in_session
        )

        self.statistics_view.visible = (
            self._view_name == "statistics"
            and not in_session
        )

        if tasks_mode:
            self.before_update()

    def show_view(self, name):
        self._view_name = name

        if name == "history":
            self._render_history()

        elif name == "calendar":
            self.calendar_view.refresh()
        elif name == "statistics":
            self.statistics_view.refresh()

        self._apply_visibility()
        self.update()

    @staticmethod
    def _format_duration(seconds):
        seconds = max(0, int(round(seconds)))
        minutes, remainder = divmod(seconds, 60)

        return f"{minutes} мин {remainder} сек"

    def _render_history(self):
        self.history_list.controls.clear()

        with db_connect() as con:
            rows = con.execute(
                """
                SELECT *
                FROM sessions
                ORDER BY started_at DESC
                LIMIT 200
                """
            ).fetchall()

        if not rows:
            self.history_list.controls.append(
                glass(
                    ft.Text(
                        "Здесь появятся рабочие сессии.",
                        color=MUTED
                    )
                )
            )
            self.history_list.update()
            return

        for row in rows:
            started = datetime.fromisoformat(row["started_at"])
            actual = int(row["active_seconds"])
            planned = int(row["planned_seconds"])
            delta = actual - planned

            delta_text = (
                "на " + str(abs(delta) // 60) + " мин больше"
                if delta > 0
                else "на " + str(abs(delta) // 60) + " мин меньше"
                if delta < 0
                else "по плану"
            )

            status_text = (
                "✓ Завершена"
                if row["completed"]
                else "○ Не окончена"
            )

            status_color = (
                CYAN
                if row["completed"]
                else ft.Colors.ORANGE_800
            )

            # Загружаем статистику микрошагов.
            try:
                step_times = json.loads(
                    row["step_times_json"] or "[]"
                )
            except (
                json.JSONDecodeError,
                TypeError,
                KeyError
            ):
                step_times = []

            # Формируем содержимое раскрывающегося отчёта.
            report_controls = []

            if step_times:
                report_controls.append(
                    ft.Divider(color=TRACK)
                )

                report_controls.append(
                    ft.Text(
                        "Время по микрошагам",
                        size=13,
                        weight=ft.FontWeight.BOLD,
                        color=FOAM
                    )
                )

                for index, step in enumerate(step_times, 1):
                    step_actual = float(
                        step.get("active_seconds", 0)
                    )

                    step_planned = int(
                        step.get("planned_seconds", 0)
                    )

                    step_status_value = step.get(
                        "status",
                        "completed" if step.get("completed") else "pending"
                    )

                    status_map = {
                        "completed": ("✓ Выполнен", CYAN),
                        "skipped": ("↷ Пропущен", ft.Colors.ORANGE_800),
                        "current": ("● Текущий", JELLY),
                        "pending": ("○ Не начат", MUTED),
                    }

                    step_status, step_status_color = status_map.get(
                        step_status_value,
                        ("○ Не начат", MUTED)
                    )

                    report_controls.append(
                        ft.Container(
                            padding=8,
                            border_radius=10,
                            bgcolor=ft.Colors.with_opacity(
                                0.35,
                                "#FFFFFF"
                            ),
                            content=ft.Column(
                                spacing=3,
                                controls=[
                                    ft.Row(
                                        spacing=6,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[
                                            ft.Text(
                                                f"{index}.",
                                                color=MUTED,
                                                weight=ft.FontWeight.BOLD
                                            ),
                                            ft.Text(
                                                step.get(
                                                    "text",
                                                    "Микрошаг"
                                                ),
                                                color=FOAM,
                                                size=12,
                                                expand=True
                                            ),
                                        ]
                                    ),
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Text(
                                                "Фактически: "
                                                + self._format_duration(
                                                    step_actual
                                                ),
                                                color=MUTED,
                                                size=11
                                            ),
                                            ft.Text(
                                                "План: "
                                                + self._format_duration(
                                                    step_planned
                                                ),
                                                color=MUTED,
                                                size=11
                                            ),
                                        ]
                                    ),
                                    ft.Text(
                                        step_status,
                                        color=step_status_color,
                                        size=11,
                                        weight=ft.FontWeight.BOLD
                                    )
                                ]
                            )
                        )
                    )

            else:
                report_controls.append(
                    ft.Text(
                        "Для этой сессии статистика микрошагов "
                        "не записывалась.",
                        color=MUTED,
                        size=11,
                        italic=True
                    )
                )

            report_details = ft.Column(
                spacing=8,
                visible=False,
                controls=report_controls
            )

            report_arrow = ft.IconButton(
                icon=ft.Icons.KEYBOARD_ARROW_DOWN,
                icon_color=CYAN,
                tooltip="Раскрыть подробный отчёт"
            )

            report_label = ft.Text(
                "Подробный отчёт по микрошагам",
                color=CYAN,
                size=12,
                weight=ft.FontWeight.BOLD,
                expand=True
            )

            def toggle_report(
                e,
                details=report_details,
                arrow=report_arrow
            ):
                details.visible = not details.visible

                if details.visible:
                    arrow.icon = ft.Icons.KEYBOARD_ARROW_UP
                    arrow.tooltip = "Свернуть подробный отчёт"
                else:
                    arrow.icon = ft.Icons.KEYBOARD_ARROW_DOWN
                    arrow.tooltip = "Раскрыть подробный отчёт"

                details.update()
                arrow.update()

            report_arrow.on_click = toggle_report

            report_header = ft.Container(
                padding=ft.Padding(
                    left=4,
                    top=2,
                    right=4,
                    bottom=2
                ),
                content=ft.Row(
                    spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        report_label,
                        report_arrow
                    ]
                ),
                on_click=toggle_report
            )

            history_card = glass(
                ft.Column(
                    spacing=6,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(
                                    row["task_name"],
                                    weight=ft.FontWeight.BOLD,
                                    color=FOAM,
                                    expand=True,
                                ),
                                ft.Text(
                                    status_text,
                                    color=status_color,
                                    size=12,
                                    weight=ft.FontWeight.BOLD,
                                ),
                            ],
                        ),
                        ft.Text(
                            started.strftime("%d.%m.%Y · %H:%M")
                            + "  —  "
                            + str(actual // 60)
                            + " мин фактически",
                            color=MUTED,
                            size=12
                        ),
                        ft.Text(
                            "План: "
                            + str(planned // 60)
                            + " мин · "
                            + delta_text,
                            color=CYAN,
                            size=12
                        ),
                        (
                            ft.Text(
                                row["notes"],
                                color=MUTED,
                                size=12
                            )
                            if row["notes"]
                            else ft.Container(height=0)
                        ),
                        ft.Divider(color=TRACK),
                        report_header,
                        report_details
                    ]
                ),
                padding=12
            )

            self.history_list.controls.append(history_card)

        self.history_list.update()

    # ---------- учёт времени сессии и микрошагов ----------

    def _begin_session_tracking(self, task):
        self._session_started_at = datetime.now().astimezone()
        self._session_started_mono = time.monotonic()
        self._session_active_since = None
        self._session_active_seconds = 0.0

        self._session_active_intervals = []
        self._session_interval_started_at = None

        self._session_task_name = task.task_name
        self._session_task = task

        self._session_planned_seconds = 0

        self._session_notes = ""
        self._session_id = str(uuid.uuid4())

        self._session_step_times = []

        for step in task.steps:
            try:
                planned = max(
                    1,
                    int(step.get("minutes", 5))
                ) * 60
            except (ValueError, TypeError):
                planned = 5 * 60

            self._session_planned_seconds += planned

            self._session_step_times.append({
                "text": step.get("text", "Микрошаг"),
                "planned_seconds": planned,
                "active_seconds": 0.0,
                "completed": False,
                "status": "pending"
            })

        self._session_current_step_index = (
            0 if self._session_step_times else -1
        )

        if self._session_step_times:
            self._session_step_times[0]["status"] = "current"

        self._session_step_active_since = None

        started = self._session_started_at.isoformat(
            timespec="seconds"
        )

        with db_connect() as con:
            con.execute(
                """
                INSERT INTO sessions(
                    id,
                    task_name,
                    started_at,
                    ended_at,
                    active_seconds,
                    planned_seconds,
                    completed,
                    notes,
                    step_times_json,
                    active_intervals_json
                )
                VALUES (?, ?, ?, ?, 0, ?, 0, '', ?, '[]')
                """,
                (
                    self._session_id,
                    self._session_task_name,
                    started,
                    started,
                    self._session_planned_seconds,
                    json.dumps(
                        self._session_step_times,
                        ensure_ascii=False
                    ),
                )
            )
        
    def _get_session_active_seconds(self):
        active_seconds = self._session_active_seconds

        if self._session_active_since is not None:
            active_seconds += (
                time.monotonic()
                - self._session_active_since
            )

        return active_seconds

    def _get_step_active_seconds(self, index):
        if (
            index < 0
            or index >= len(self._session_step_times)
        ):
            return 0.0

        seconds = self._session_step_times[index][
            "active_seconds"
        ]

        if (
            index == self._session_current_step_index
            and self._session_step_active_since is not None
        ):
            seconds += (
                time.monotonic()
                - self._session_step_active_since
            )

        return seconds

    def _get_session_intervals_for_save(self):
        """
        Возвращает интервалы для записи в БД.

        Если сессия сейчас активна, добавляет временную копию
        открытого интервала до текущего момента. Само состояние
        сессии при этом не изменяется.
        """

        intervals = [
            dict(interval)
            for interval in self._session_active_intervals
        ]

        if self._session_interval_started_at is not None:
            now = datetime.now().astimezone().isoformat(
                timespec="seconds"
            )

            intervals.append({
                "started_at": self._session_interval_started_at,
                "ended_at": now
            })

        return intervals

    def _persist_session_progress(self):
        if self._session_id is None:
            return

        active_seconds = self._get_session_active_seconds()

        step_times = []

        for index, step in enumerate(self._session_step_times):
            saved_step = dict(step)

            saved_step["completed"] = (
                saved_step.get("status") == "completed"
            )

            saved_step["active_seconds"] = round(
                self._get_step_active_seconds(index)
            )

            step_times.append(saved_step)

        ended = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )

        active_intervals = self._get_session_intervals_for_save()

        with db_connect() as con:
            con.execute(
                """
                UPDATE sessions
                SET ended_at = ?,
                    active_seconds = ?,
                    planned_seconds = ?,
                    notes = ?,
                    step_times_json = ?,
                    active_intervals_json = ?
                WHERE id = ?
                """,
                (
                    ended,
                    round(active_seconds),                    
                    self._session_planned_seconds,
                    self._session_notes,
                    json.dumps(
                        step_times,
                        ensure_ascii=False
                    ),
                    json.dumps(
                        active_intervals,
                        ensure_ascii=False
                    ),
                    self._session_id,
                )
            )

    def _set_session_running(self, running):
        if running:
            # Не открываем второй интервал, если сессия уже активна.
            if self._session_active_since is None:
                self._session_active_since = time.monotonic()

                self._session_interval_started_at = (
                    datetime.now()
                    .astimezone()
                    .isoformat(timespec="seconds")
                )

            if (
                self._session_step_times
                and self._session_step_active_since is None
                and self._session_current_step_index
                < len(self._session_step_times)
            ):
                self._session_step_active_since = time.monotonic()

        else:
            now_mono = time.monotonic()

            if self._session_active_since is not None:
                self._session_active_seconds += (
                    now_mono - self._session_active_since
                )

                self._session_active_since = None

            # Закрываем интервал только один раз.
            if self._session_interval_started_at is not None:
                ended_at = (
                    datetime.now()
                    .astimezone()
                    .isoformat(timespec="seconds")
                )

                self._session_active_intervals.append({
                    "started_at": self._session_interval_started_at,
                    "ended_at": ended_at
                })

                self._session_interval_started_at = None

            if self._session_step_active_since is not None:
                index = self._session_current_step_index

                if index < len(self._session_step_times):
                    self._session_step_times[index][
                        "active_seconds"
                    ] += (
                        now_mono - self._session_step_active_since
                    )

                self._session_step_active_since = None

        self._persist_session_progress()

    def _set_step_status(self, index, status):
        if not (0 <= index < len(self._session_step_times)):
            return

        step = self._session_step_times[index]

        step["status"] = status
        step["completed"] = status == "completed"

        self._persist_session_progress()


    def _complete_current_step(self):
        index = self._session_current_step_index

        if not (0 <= index < len(self._session_step_times)):
            return

        self._set_step_status(index, "completed")


    def _skip_current_step(self):
        index = self._session_current_step_index

        if not (0 <= index < len(self._session_step_times)):
            return

        self._set_step_status(index, "skipped")


    def _activate_step(self, index):
        if not (0 <= index < len(self._session_step_times)):
            return

        self._session_current_step_index = index

        for i, step in enumerate(self._session_step_times):
            if step.get("status") == "completed":
                continue

            if step.get("status") == "skipped":
                continue

            step["status"] = (
                "current" if i == index else "pending"
            )

        self._persist_session_progress()

    def _finish_session_tracking(self, completed=False):
        if self._session_started_at is None:
            return

        # Закрываем последний активный интервал, если он есть.
        self._set_session_running(False)

        started = self._session_started_at.isoformat(
            timespec="seconds"
        )

        ended = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )

        step_times_json = json.dumps(
            [
                {
                    **step,
                    "completed": step.get("status") == "completed",
                    "status": step.get(
                        "status",
                        "completed" if step.get("completed") else "pending"
                    ),
                    "active_seconds": round(
                        step["active_seconds"]
                    )
                }
                for step in self._session_step_times
            ],
            ensure_ascii=False
        )

        active_intervals_json = json.dumps(
            self._session_active_intervals,
            ensure_ascii=False
        )

        with db_connect() as con:
            con.execute(
                """
                UPDATE sessions
                SET task_name = ?,
                    started_at = ?,
                    ended_at = ?,
                    active_seconds = ?,
                    planned_seconds = ?,
                    completed = ?,
                    notes = ?,
                    step_times_json = ?,
                    active_intervals_json = ?
                WHERE id = ?
                """,
                (
                    self._session_task_name,
                    started,
                    ended,
                    round(self._session_active_seconds),
                    self._session_planned_seconds,
                    int(completed),
                    self._session_notes,
                    step_times_json,
                    active_intervals_json,
                    self._session_id,
                )
            )

        self._session_started_at = None
        self._session_started_mono = None
        self._session_active_since = None
        self._session_active_seconds = 0.0

        self._session_active_intervals = []
        self._session_interval_started_at = None

        self._session_id = None
        self._session_task = None
        self._session_task_name = ""
        self._session_planned_seconds = 0
        self._session_notes = ""

        self._session_step_times = []
        self._session_current_step_index = 0
        self._session_step_active_since = None

    def _complete_session_task(self):
        task = self._session_task

        if task is None:
            return

        task.completed = True
        task.display_task.value = True

        self._save_task(task)
        task.update()

        self.calendar_view.refresh()

    # ---------- запуск рабочей сессии ----------

    def start_session(self, task: Task):
        self._begin_session_tracking(task)

        self._view_name = "tasks"
        self.filter_tabs.visible = False
        self.tasks_view.visible = False
        self.session_view.visible = True
        self._apply_visibility()

        # Задача без микрошагов.
        if not task.steps:
            self.session_view.content = ft.Column(
                controls=[
                    ft.Text(
                        f"Задача: {task.task_name}",
                        size=24,
                        weight=ft.FontWeight.BOLD,
                        color=FOAM
                    ),
                    ft.Text(
                        "В этой задаче нет микрошагов. Просто начните делать!",
                        size=18,
                        color=MUTED
                    ),
                    ft.FilledButton(
                        "Завершить сессию",
                        on_click=lambda e: self.end_session(
                            success=True
                        )
                    )
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                expand=True
            )

            self._set_session_running(True)
            self._apply_visibility()
            self.update()
            return

        # Запоминаем размер окна.
        if self._saved_size is None:
            self._saved_size = (
                self.page.window.width or 760,
                self.page.window.height or 820
            )

        fab = self.page.floating_action_button

        if fab is not None:
            fab.visible = False

        current_step_index = 0
        n_steps = len(task.steps)

        ui = {
            "compact": True,
            "notes_open": False,
            "editing": False,
            "was_running": False,
            "steps_open": False
        }

        def get_step_mins(idx):
            try:
                return int(
                    task.steps[idx].get("minutes", 5)
                )
            except (ValueError, TypeError):
                return 5

        time_left = get_step_mins(current_step_index) * 60
        total_time = time_left
        timer_running = False
        timer_generation = 0

        def format_time(seconds):
            return (
                f"{seconds // 60:02d}:"
                f"{seconds % 60:02d}"
            )

        # ----- общие элементы -----

        track = TRACK

        task_title = ft.Text(
            task.task_name,
            color=MUTED,
            size=18
        )

        progress_text = ft.Text(
            f"Шаг 1 из {n_steps}",
            size=13,
            color=MUTED
        )

        step_bar = ft.ProgressBar(
            value=0,
            color=CYAN,
            bgcolor=track,
            height=6
        )

        step_text = ft.Text(
            task.steps[0]["text"],
            weight=ft.FontWeight.BOLD,
            color=FOAM
        )

        timer_text = ft.Text(
            format_time(time_left),
            weight=ft.FontWeight.BOLD,
            color=CYAN
        )

        time_bar = ft.ProgressBar(
            value=1,
            color=CYAN,
            bgcolor=track,
            height=4
        )

        notes_field = ft.TextField(
            multiline=True,
            hint_text=(
                "Записывайте сюда отвлекающие мысли, "
                "чтобы вернуться к ним позже..."
            ),
            border_radius=14,
            filled=True,
            fill_color=CARD,
            text_size=14
        )

        def refresh_timer():
            timer_text.value = format_time(time_left)

            time_bar.value = (
                max(0.0, time_left / total_time)
                if total_time
                else 0
            )

        async def run_timer():
            nonlocal time_left
            nonlocal timer_running
            nonlocal timer_generation

            my_gen = timer_generation

            while (
                time_left > 0
                and timer_running
                and my_gen == timer_generation
            ):
                await asyncio.sleep(1)

                if (
                    not timer_running
                    or my_gen != timer_generation
                ):
                    break

                time_left -= 1
                refresh_timer()

                # Сохраняем прогресс каждые 5 секунд.
                if time_left % 5 == 0:
                    self._persist_session_progress()

                try:
                    self.update()
                except Exception:
                    break

            if (
                time_left == 0
                and my_gen == timer_generation
            ):
                timer_text.color = JELLY
                play("bell")
                self.update()

        def parse_time(text):
            """
            '7' -> 7 минут.
            '05:30' -> 5 минут 30 секунд.
            """

            text = (
                (text or "")
                .strip()
                .replace(",", ".")
            )

            try:
                if ":" in text:
                    m, sec = text.split(":", 1)
                    secs = (
                        int(m or 0) * 60
                        + int(sec or 0)
                    )
                else:
                    secs = int(float(text) * 60)

            except ValueError:
                return None

            return (
                min(secs, 999 * 60)
                if secs >= 5
                else None
            )

        def resume_timer():
            nonlocal timer_running
            nonlocal timer_generation

            self._set_session_running(True)

            timer_running = True
            timer_generation += 1

            pause_btn.icon = ft.Icons.PAUSE

            self.update()
            self.page.run_task(run_timer)

        def start_edit(e):
            nonlocal timer_running
            nonlocal timer_generation

            if ui["editing"]:
                return

            ui["editing"] = True
            ui["was_running"] = (
                timer_running and time_left > 0
            )

            timer_running = False
            self._set_session_running(False)
            timer_generation += 1

            pause_btn.icon = ft.Icons.PLAY_ARROW

            timer_edit.value = ""
            timer_edit.hint_text = format_time(time_left)
            timer_slot.content = timer_edit

            self.update()
            focus_control(self.page, timer_edit)

        def finish_edit(e):
            nonlocal time_left
            nonlocal total_time

            if not ui["editing"]:
                return

            ui["editing"] = False
            timer_slot.content = timer_click

            secs = parse_time(timer_edit.value)

            if secs:
                time_left = secs
                total_time = secs
                timer_text.color = CYAN

                refresh_timer()
                resume_timer()

            elif ui["was_running"]:
                resume_timer()

            else:
                self.update()

        def toggle_timer(e):
            nonlocal timer_running
            nonlocal timer_generation

            timer_running = not timer_running

            self._set_session_running(timer_running)

            if timer_running:
                timer_generation += 1
                pause_btn.icon = ft.Icons.PAUSE
                self.page.run_task(run_timer)

            else:
                pause_btn.icon = ft.Icons.PLAY_ARROW

            self.update()

        def add_minute(e):
            nonlocal time_left
            nonlocal total_time
            nonlocal timer_running
            nonlocal timer_generation

            was_over = time_left <= 0

            time_left += 60
            total_time = max(total_time, time_left)

            timer_text.color = CYAN
            refresh_timer()

            if was_over:
                timer_running = True
                self._set_session_running(True)

                timer_generation += 1
                pause_btn.icon = ft.Icons.PAUSE

                self.update()
                self.page.run_task(run_timer)

            else:
                self.update()

        def toggle_sound(e):
            SOUND_ON["value"] = not SOUND_ON["value"]

            sound_btn.icon = (
                ft.Icons.VOLUME_UP
                if SOUND_ON["value"]
                else ft.Icons.VOLUME_OFF
            )

            self.update()

        def next_step(e, skipped=False):
            nonlocal current_step_index
            nonlocal time_left
            nonlocal total_time
            nonlocal timer_running
            nonlocal timer_generation
            nonlocal n_steps

            if current_step_index >= len(self._session_step_times):
                return

            timer_running = False
            timer_generation += 1

            self._set_session_running(False)

            if skipped:
                self._skip_current_step()
            else:
                self._complete_current_step()

            # Ищем следующий шаг, который ещё не завершён и не пропущен.
            next_index = next(
                (
                    i for i in range(current_step_index + 1, len(self._session_step_times))
                    if self._session_step_times[i].get("status") not in (
                        "completed", "skipped"
                    )
                ),
                None
            )

            if next_index is None:
                self._session_notes = notes_field.value or ""

                # Задача завершается только при выполнении всех шагов.
                all_completed = all(
                    st.get("status") == "completed"
                    for st in self._session_step_times
                )

                self.end_session(success=all_completed)
                return

            current_step_index = next_index
            n_steps = len(self._session_step_times)

            self._activate_step(current_step_index)

            progress_text.value = (
                f"Шаг {current_step_index + 1} из {n_steps}"
            )

            step_bar.value = current_step_index / n_steps

            step_text.value = self._session_step_times[
                current_step_index
            ]["text"]

            mins = max(
                1,
                int(
                    self._session_step_times[current_step_index][
                        "planned_seconds"
                    ] / 60
                )
            )

            time_left = mins * 60
            total_time = time_left

            refresh_timer()
            timer_text.color = CYAN

            refresh_steps()

            timer_running = True
            self._set_session_running(True)

            timer_generation += 1
            pause_btn.icon = ft.Icons.PAUSE

            play("bubble")

            fit_height()

            self.update()
            self.page.update()

            self.page.run_task(run_timer)

        def skip_step(e):
            next_step(e, skipped=True)

        def exit_session(e):
            nonlocal timer_running
            nonlocal timer_generation

            timer_running = False

            self._set_session_running(False)

            self._session_notes = (
                notes_field.value or ""
            )

            timer_generation += 1

            self.end_session()

        def toggle_mode(e):
            ui["compact"] = not ui["compact"]
            render()

        def toggle_notes(e):
            ui["notes_open"] = not ui["notes_open"]
            render()

        timer_click = ft.Container(
            content=timer_text,
            on_click=start_edit,
            border_radius=10,
            padding=4,
            tooltip="Нажмите, чтобы изменить время (7 или 05:30)"
        )

        timer_edit = ft.TextField(
            dense=True,
            text_align=ft.TextAlign.CENTER,
            keyboard_type=ft.KeyboardType.TEXT,
            on_submit=finish_edit,
            on_blur=finish_edit
        )

        timer_slot = ft.Container(
            content=timer_click
        )

        pause_btn = ft.IconButton(
            icon=ft.Icons.PAUSE,
            icon_color=CYAN,
            tooltip="Пауза/Продолжить",
            on_click=toggle_timer
        )

        plus_btn = ft.IconButton(
            icon=ft.Icons.MORE_TIME,
            icon_color=CYAN,
            tooltip="+1 минута",
            on_click=add_minute
        )

        sound_btn = ft.IconButton(
            icon=(
                ft.Icons.VOLUME_UP
                if SOUND_ON["value"]
                else ft.Icons.VOLUME_OFF
            ),
            icon_color=MUTED,
            icon_size=20,
            tooltip="Звук вкл/выкл",
            on_click=toggle_sound
        )

        mode_btn = ft.IconButton(
            icon_color=MUTED,
            icon_size=20,
            on_click=toggle_mode
        )

        notes_toggle = ft.IconButton(
            icon_color=MUTED,
            icon_size=20,
            tooltip="Показать/скрыть",
            on_click=toggle_notes
        )

        exit_icon = ft.IconButton(
            ft.Icons.CLOSE,
            icon_color=MUTED,
            icon_size=20,
            tooltip="Прервать сессию",
            on_click=exit_session
        )

        next_btn_full = ft.FilledButton(
            "Готово, дальше",
            icon=ft.Icons.CHECK,
            on_click=next_step,
            style=ft.ButtonStyle(
                padding=20,
                text_style=ft.TextStyle(size=18),
                bgcolor=CYAN,
                color=DEEP
            )
        )

        next_btn_compact = ft.FilledButton(
            "Дальше",
            on_click=next_step,
            style=ft.ButtonStyle(
                bgcolor=CYAN,
                color=DEEP,
                padding=8,
                text_style=ft.TextStyle(size=13)
            )
        )

        skip_btn_full = ft.OutlinedButton(
            "Пропустить шаг",
            icon=ft.Icons.SKIP_NEXT,
            on_click=skip_step
        )

        skip_btn_compact = ft.TextButton(
            "Пропустить",
            icon=ft.Icons.SKIP_NEXT,
            on_click=skip_step
        )

        exit_btn = ft.TextButton(
            "Прервать сессию",
            on_click=exit_session
        )

        steps_header = ft.Text(
            "",
            size=13,
            weight=ft.FontWeight.BOLD,
            color=MUTED
        )

        steps_holder = ft.Column(
            spacing=4,
            scroll=ft.ScrollMode.AUTO
        )

        steps_toggle = ft.IconButton(
            icon_color=MUTED,
            icon_size=20,
            tooltip="Показать/скрыть шаги",
            on_click=lambda e: toggle_steps(e)
        )

        def refresh_steps():
            rows = []

            status_map = {
                "completed": (
                    ft.Icons.CHECK_CIRCLE,
                    CYAN,
                    "Выполнен"
                ),
                "skipped": (
                    ft.Icons.SKIP_NEXT,
                    ft.Colors.ORANGE_800,
                    "Пропущен"
                ),
                "current": (
                    ft.Icons.RADIO_BUTTON_CHECKED,
                    JELLY,
                    "Сейчас"
                ),
                "pending": (
                    ft.Icons.RADIO_BUTTON_UNCHECKED,
                    MUTED,
                    "Впереди"
                )
            }

            completed_count = sum(
                1 for st in self._session_step_times
                if st.get("status") == "completed"
            )

            skipped_count = sum(
                1 for st in self._session_step_times
                if st.get("status") == "skipped"
            )

            for i, st in enumerate(self._session_step_times):
                status = st.get("status", "pending")

                icon, color, label = status_map.get(
                    status,
                    status_map["pending"]
                )

                rows.append(
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(icon, size=18, color=color),
                            ft.Text(
                                st["text"],
                                size=13,
                                expand=True,
                                color=FOAM,
                                weight=(
                                    ft.FontWeight.BOLD
                                    if status == "current"
                                    else ft.FontWeight.NORMAL
                                )
                            ),
                            ft.Text(
                                label,
                                size=10,
                                color=color
                            ),
                            ft.Text(
                                f"{int(st.get('planned_seconds', 300) / 60)} мин",
                                size=11,
                                color=MUTED
                            )
                        ]
                    )
                )

            steps_holder.controls = rows

            steps_header.value = (
                f"Выполнено: {completed_count} · "
                f"Пропущено: {skipped_count} · "
                f"Всего: {len(self._session_step_times)}"
            )
        
        def toggle_steps(e):
            ui["steps_open"] = not ui["steps_open"]
            render()

        def fit_height():
            """Высота мини-окна по содержимому."""

            if not ui["compact"]:
                return

            lines = max(
                1,
                math.ceil(len(step_text.value) / 28)
            )

            h = (
                340
                + 18 * lines
                + (200 if ui["notes_open"] else 0)
            )

            if ui["steps_open"]:
                h += min(n_steps, 5) * 28 + 14

            self._set_window(360, h, True)

        def sync_task_steps():
            task.steps = [
                {
                    "text": st["text"],
                    "minutes": max(
                        1,
                        int(st.get("planned_seconds", 300) / 60)
                    )
                }
                for st in self._session_step_times
            ]

            self._session_planned_seconds = sum(
                st.get("planned_seconds", 300)
                for st in self._session_step_times
            )

            self._save_task(task)

        # ----- сборка раскладки под режим -----

        def render():
            c = ui["compact"]

            step_text.size = 15 if c else 30
            progress_text.size = 11 if c else 14

            step_text.text_align = (
                ft.TextAlign.LEFT
                if c
                else ft.TextAlign.CENTER
            )

            timer_text.size = 24 if c else 44
            pause_btn.icon_size = 22 if c else 32
            plus_btn.icon_size = 20 if c else 28
            timer_edit.width = 86 if c else 130
            timer_edit.text_size = 18 if c else 30
            step_bar.height = 4 if c else 6
            time_bar.height = 3 if c else 4

            mode_btn.icon = (
                ft.Icons.OPEN_IN_FULL
                if c
                else ft.Icons.CLOSE_FULLSCREEN
            )

            mode_btn.tooltip = (
                "Развернуть"
                if c
                else "Свернуть в мини-окно"
            )

            notes_toggle.icon = (
                ft.Icons.EXPAND_LESS
                if ui["notes_open"]
                else ft.Icons.EXPAND_MORE
            )

            steps_toggle.icon = (
                ft.Icons.EXPAND_LESS
                if ui["steps_open"]
                else ft.Icons.EXPAND_MORE
            )

            refresh_steps()

            
            if c:
                notes_field.expand = False
                notes_field.min_lines = 3
                notes_field.max_lines = 3
                notes_field.visible = ui["notes_open"]

                # Карточка текущего микрошагa
                step_card = glass(
                    ft.Column(
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            progress_text,
                            step_bar,
                            step_text,
                        ]
                    ),
                    padding=12
                )

                # Настройка списка микрошагов
                steps_holder.expand = False
                steps_holder.height = min(n_steps, 5) * 28
                steps_holder.visible = ui["steps_open"]

                # Карточка списка и кнопок
                steps_card = glass(
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                [
                                    steps_header,
                                    steps_toggle
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                            ),
                            steps_holder,
                            ft.Row(
                                [
                                    next_btn_compact,
                                    skip_btn_compact
                                ],
                                alignment=ft.MainAxisAlignment.CENTER,
                                spacing=12
                            ),
                        ]
                    ),
                    padding=ft.Padding(
                        left=12,
                        top=4,
                        right=4,
                        bottom=12 if ui["steps_open"] else 4
                    )
                )

                # Карточка таймера
                timer_card = glass(
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                [
                                    timer_slot,
                                    ft.Row(
                                        [
                                            plus_btn,
                                            pause_btn
                                        ],
                                        spacing=0
                                    )
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER
                            ),
                            time_bar,
                        ]
                    ),
                    padding=10
                )

                # Карточка рабочей памяти
                notes_card = glass(
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                [
                                    ft.Text(
                                        "🫧 Рабочая память",
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color=MUTED
                                    ),
                                    notes_toggle
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            notes_field,
                        ]
                    ),
                    padding=ft.Padding(
                        left=12,
                        top=4,
                        right=4,
                        bottom=12 if ui["notes_open"] else 4
                    )
                )

                # Общая раскладка
                self.session_view.content = ft.Column(
                    expand=True,
                    spacing=8,
                    scroll=ft.ScrollMode.AUTO,
                    controls=[
                        step_card,
                        timer_card,
                        steps_card,
                        notes_card
                    ]
                )

                fit_height()

            else:
                notes_field.expand = True
                notes_field.min_lines = None
                notes_field.max_lines = None
                notes_field.visible = True

                left_col = ft.Column(
                    expand=2,
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=16,
                    controls=[
                        ft.Row(
                            [
                                task_title,
                                ft.Row(
                                    [sound_btn, mode_btn],
                                    spacing=0
                                )
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER
                        ),
                        glass(
                            ft.Column(
                                spacing=10,
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    progress_text,
                                    step_bar,
                                    step_text,
                                ]
                            ),
                            padding=24
                        ),
                        glass(
                            ft.Column(
                                spacing=8,
                                controls=[
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.CENTER,
                                        spacing=15,
                                        controls=[
                                            timer_slot,
                                            pause_btn,
                                            plus_btn,
                                        ]
                                    ),
                                    time_bar,
                                ]
                            ),
                            padding=18
                        ),
                        exit_btn,
                    ],
                )

                notes_card = ft.Container(
                    expand=1,
                    padding=14,
                    border_radius=18,
                    bgcolor=CARD,
                    content=ft.Column(
                        expand=True,
                        controls=[
                            ft.Text(
                                "🫧 Рабочая память",
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                color=MUTED
                            ),
                            notes_field,
                        ]
                    ),
                )

                steps_holder.expand = True
                steps_holder.height = None
                steps_holder.visible = True

                steps_card_full = ft.Container(
                    expand=1,
                    padding=14,
                    border_radius=18,
                    bgcolor=CARD,
                    content=ft.Column(
                        expand=True,
                        controls=[
                            ft.Text(
                                "✅ Микрошаги",
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                color=MUTED
                            ),
                            steps_header,
                            steps_holder,
                            ft.Row(
                                [
                                    next_btn_full,
                                    skip_btn_full
                                ],
                                alignment=ft.MainAxisAlignment.CENTER,
                                wrap=True
                            ),
                        ]
                    ),
                )

                right_col = ft.Column(
                    expand=1,
                    spacing=16,
                    controls=[
                        steps_card_full,
                        notes_card
                    ]
                )

                self.session_view.content = ft.Row(
                    expand=True,
                    controls=[
                        left_col,
                        right_col
                    ],
                    spacing=16
                )

                self._set_window(
                    self._saved_size[0],
                    self._saved_size[1],
                    False
                )

            self.update()
            self.page.update()

        render()
        play("bubble")

        timer_running = True

        self._set_session_running(True)

        timer_generation += 1
        self.page.run_task(run_timer)

    def _set_window(self, w, h, on_top):
        win = self.page.window

        win.width = w
        win.height = h
        win.always_on_top = on_top

    def end_session(self, success=False):
        # При успешном прохождении сессии
        # отмечаем задачу выполненной.
        if success:
            self._complete_session_task()

        self._finish_session_tracking(
            completed=success
        )

        # Обновляем календарь после окончательной записи
        # закрытого интервала в базу данных.
        self.calendar_view.refresh()

        self.session_view.visible = False
        self.session_view.content = None

        self._apply_visibility()

        if self._saved_size is not None:
            self._set_window(
                self._saved_size[0],
                self._saved_size[1],
                False
            )

            self._saved_size = None

        fab = self.page.floating_action_button

        if fab is not None:
            fab.visible = True

        if success:
            play("whale")

            self.page.show_dialog(
                ft.SnackBar(
                    ft.Text("🐋 Сессия успешно завершена!")
                )
            )

        self.update()
        self.page.update()

    # ---------- просмотр задачи ----------

    def show_task_details(self, task: Task):
        steps_controls = []

        if task.steps:
            for i, step in enumerate(task.steps, 1):
                steps_controls.append(
                    ft.Row(
                        [
                            ft.Text(
                                f"{i}.",
                                weight=ft.FontWeight.BOLD,
                                color=MUTED
                            ),
                            ft.Text(
                                step["text"],
                                expand=True
                            ),
                            ft.Text(
                                f"{step.get('minutes', 5)} мин.",
                                color=CYAN,
                                size=12
                            )
                        ]
                    )
                )

        else:
            steps_controls.append(
                ft.Text(
                    "Шагов пока нет.",
                    italic=True,
                    color=MUTED
                )
            )

        def close_dialog(e):
            e.page.pop_dialog()

        def go_to_edit(e):
            e.page.pop_dialog()
            self.open_task_dialog(e, task=task)

        def start_from_details(e):
            e.page.pop_dialog()
            self.start_session(task)

        dialog = ft.AlertDialog(
            bgcolor=DIALOG_BG,
            title=ft.Text(
                task.task_name,
                weight=ft.FontWeight.BOLD
            ),
            content=ft.Container(
                width=400,
                content=ft.Column(
                    controls=[
                        ft.Text(
                            f"⏰ Дедлайн: {task.deadline}",
                            visible=bool(task.deadline),
                            color=ft.Colors.ORANGE_800
                        ),
                        ft.Divider(),
                        ft.Text(
                            "Микрошаги:",
                            weight=ft.FontWeight.BOLD
                        ),
                        (
                            ft.Column(
                                controls=steps_controls,
                                spacing=10,
                                scroll=ft.ScrollMode.AUTO
                            )
                            if task.steps
                            else steps_controls[0]
                        ),
                    ],
                    tight=True,
                    spacing=15,
                )
            ),
            actions=[
                ft.TextButton(
                    "Редактировать",
                    icon=ft.Icons.EDIT,
                    on_click=go_to_edit
                ),
                ft.FilledButton(
                    "Начать",
                    icon=ft.Icons.PLAY_ARROW,
                    on_click=start_from_details
                ),
                ft.TextButton(
                    "Закрыть",
                    on_click=close_dialog
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        self.page.show_dialog(dialog)

    # ---------- создание и редактирование задачи ----------

    def open_task_dialog(self, e, task: Task = None):
        is_edit = task is not None

        task_field = ft.TextField(
            label="Название задачи",
            autofocus=True,
            value=task.task_name if is_edit else ""
        )

        deadline_field = ft.TextField(
            label="Дедлайн",
            value=task.deadline if is_edit else ""
        )

        steps_list = ft.ListView(
            spacing=10,
            height=200,
            auto_scroll=True,
            scroll=ft.ScrollMode.AUTO
        )

        def add_step_field(
            e=None,
            initial_text="",
            initial_mins="5",
            after=None
        ):
            def on_enter(ev):
                if row.controls[0].value.strip():
                    add_step_field(
                        ev,
                        after=row
                    )

            row = ft.Row(
                controls=[
                    ft.TextField(
                        label="Шаг",
                        value=initial_text,
                        expand=True,
                        on_submit=on_enter,
                        autofocus=e is not None
                    ),
                    ft.TextField(
                        label="Мин",
                        value=initial_mins,
                        width=80,
                        keyboard_type=ft.KeyboardType.NUMBER,
                        on_submit=on_enter
                    )
                ],
                spacing=10
            )

            if (
                after is not None
                and after in steps_list.controls
            ):
                steps_list.controls.insert(
                    steps_list.controls.index(after) + 1,
                    row
                )

            else:
                steps_list.controls.append(row)

            if e is not None:
                steps_list.update()
                focus_control(
                    self.page,
                    row.controls[0]
                )

        if is_edit and task.steps:
            for step in task.steps:
                add_step_field(
                    initial_text=step.get("text", ""),
                    initial_mins=str(
                        step.get("minutes", 5)
                    )
                )

        else:
            add_step_field()

        def close_dialog(e):
            e.page.pop_dialog()

        def default_task_name():
            """Название по умолчанию: «Без названия (N)»."""
            used = sum(
                1 for t in self.tasks_list.controls
                if t.task_name.startswith("Без названия")
            )
            return f"Без названия ({used + 1})"

        def save_task(e):
            entered_name = (task_field.value or "").strip()

            if entered_name:
                final_name = entered_name
            elif is_edit:
                final_name = task.task_name
            else:
                final_name = default_task_name()

            collected_steps = []

            for row in steps_list.controls:
                text = row.controls[0].value.strip()
                mins_str = row.controls[1].value.strip()

                if text:
                    try:
                        mins = int(mins_str)

                        if mins < 1:
                            mins = 1

                    except ValueError:
                        mins = 5

                    collected_steps.append({
                        "text": text,
                        "minutes": mins
                    })

            if is_edit:
                task.task_name = final_name
                task.deadline = deadline_field.value
                task.steps = collected_steps

                task.display_task.label = task.task_name

                task.deadline_text.value = (
                    f"⏰ {task.deadline}"
                )

                task.deadline_text.visible = bool(
                    task.deadline
                )

                self._save_task(task)
                task.update()

            else:
                new_task = Task(
                    task_name=final_name,
                    deadline=deadline_field.value,
                    steps=collected_steps,
                    on_status_change=self.task_status_change,
                    on_delete=self.task_delete,
                    on_view=self.show_task_details,
                    on_edit=self.open_task_dialog,
                    on_start=self.start_session
                )

                self.tasks_list.controls.append(new_task)
                self._save_task(new_task)

            e.page.pop_dialog()

            self.update()
            self.calendar_view.refresh()

        dialog = ft.AlertDialog(
            bgcolor=DIALOG_BG,
            title=ft.Text(
                "Редактировать задачу"
                if is_edit
                else "Новая задача"
            ),
            content=ft.Container(
                width=400,
                content=ft.Column(
                    controls=[
                        task_field,
                        deadline_field,
                        ft.Divider(),
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(
                                    "Шаги и время (мин):",
                                    weight=ft.FontWeight.BOLD
                                ),
                                ft.TextButton(
                                    "Добавить шаг",
                                    icon=ft.Icons.ADD,
                                    on_click=add_step_field
                                ),
                            ]
                        ),
                        steps_list,
                    ],
                    tight=True,
                    spacing=15,
                )
            ),
            actions=[
                ft.TextButton(
                    "Отмена",
                    on_click=close_dialog
                ),
                ft.FilledButton(
                    "Сохранить",
                    on_click=save_task
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )

        e.page.show_dialog(dialog)

    # ---------- действия с задачами ----------

    def task_status_change(self):
        for task in self.tasks_list.controls:
            if task.completed == task.display_task.value:
                self._save_task(task)

        self.update()
        self.calendar_view.refresh()

    def task_delete(self, task):
        self.tasks_list.controls.remove(task)

        with db_connect() as con:
            con.execute(
                "DELETE FROM tasks WHERE id=?",
                (task.task_id,)
            )

        self.update()
        self.calendar_view.refresh()

    def before_update(self):
        status = self.filter.tabs[
            self.filter_tabs.selected_index
        ].label

        for task in self.tasks_list.controls:
            status_ok = (
                status == "Все"
                or (
                    status == "Активные"
                    and not task.completed
                )
                or (
                    status == "Завершённые"
                    and task.completed
                )
            )

            query_ok = (
                not self._search_query
                or self._search_query
                in task.task_name.casefold()
            )

            task.visible = status_ok and query_ok

        visible_tasks = any(
            t.visible
            for t in self.tasks_list.controls
        )

        self.empty_hint.visible = (
            not visible_tasks
            and not self.session_view.visible
            and self._view_name == "tasks"
        )

        self.header.visible = not self.session_view.visible


def greeting() -> str:
    h = datetime.now().hour

    if 5 <= h < 12:
        return "Доброе утро"

    if 12 <= h < 18:
        return "Добрый день"

    if 18 <= h < 23:
        return "Добрый вечер"

    return "Доброй ночи"


def main(page: ft.Page):
    page.title = "Компаньон"
    page.padding = 0
    page.theme_mode = ft.ThemeMode.LIGHT

    page.theme = ft.Theme(
        color_scheme_seed=ft.Colors.LIGHT_BLUE
    )

    page.window.width = 760
    page.window.height = 820

    init_database()

    app = CompanionApp()

    page.floating_action_button = ft.FloatingActionButton(
        icon=ft.Icons.ADD,
        bgcolor=CYAN,
        foreground_color=DEEP,
        on_click=lambda e: app.open_task_dialog(
            e,
            task=None
        ),
        tooltip="Добавить задачу",
    )

    fit_cover = (
        ft.BoxFit
        if hasattr(ft, "BoxFit")
        else ft.ImageFit
    ).COVER

    page.add(
        ft.Stack(
            expand=True,
            controls=[
                ft.Container(
                    left=0,
                    top=0,
                    right=0,
                    bottom=0,
                    gradient=ft.LinearGradient(
                        begin=ft.Alignment.TOP_CENTER,
                        end=ft.Alignment.BOTTOM_CENTER,
                        colors=[
                            OCEAN_TOP,
                            OCEAN_MID,
                            OCEAN_BOTTOM
                        ],
                    ),
                ),
                ft.Image(
                    src="ocean.svg",
                    fit=fit_cover,
                    left=0,
                    top=0,
                    right=0,
                    bottom=0
                ),
                ft.Container(
                    left=0,
                    top=0,
                    right=0,
                    bottom=0,
                    padding=10,
                    content=app
                ),
            ],
        )
    )


ft.run(
    main,
    assets_dir=ASSETS_DIR
)