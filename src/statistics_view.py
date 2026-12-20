
import json
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import flet as ft


DB_PATH = Path.home() / ".companion" / "companion.sqlite3"

BG = "#F4F8FA"
CARD = "#FFFFFF"
TEXT = "#173B56"
MUTED = "#7893A5"
ACCENT = "#168BA5"
GREEN = "#39A875"
ORANGE = "#E5A34A"
TRACK = "#E8F0F4"


def format_duration(seconds):
    """Преобразует секунды в часы и минуты."""
    seconds = max(0, int(seconds or 0))
    hours, remainder = divmod(seconds, 3600)
    minutes = remainder // 60

    if hours:
        return f"{hours} ч {minutes} мин"
    return f"{minutes} мин"


def parse_datetime(value):
    if not value:
        return None

    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def is_true(value):
    return value in (True, 1, "1", "true", "True", "yes", "YES")


def count_microsteps(raw_data):
    """
    Подсчитывает выполненные и пропущенные микрошаги
    из step_times_json.

    Учитывает распространённые варианты названий статусов.
    """
    if not raw_data:
        return 0, 0

    try:
        data = json.loads(raw_data) if isinstance(raw_data, str) else raw_data
    except (ValueError, TypeError):
        return 0, 0

    completed = 0
    skipped = 0

    completed_statuses = {
        "completed", "done", "finished", "complete"
    }
    skipped_statuses = {
        "skipped", "skip"
    }

    def walk(value):
        nonlocal completed, skipped

        if isinstance(value, list):
            for item in value:
                walk(item)
            return

        if not isinstance(value, dict):
            return

        status = str(
            value.get("status", value.get("state", ""))
        ).lower()

        if status in completed_statuses:
            completed += 1
        elif status in skipped_statuses:
            skipped += 1
        else:
            # В некоторых форматах статус хранится булевым полем.
            if is_true(value.get("skipped")):
                skipped += 1
            elif is_true(value.get("completed")):
                completed += 1

        for key, nested in value.items():
            if isinstance(nested, (list, dict)):
                walk(nested)

    walk(data)
    return completed, skipped


class StatisticsView(ft.ListView):
    """Экран пользовательской статистики Companion."""

    def __init__(self, db_path=DB_PATH):
        super().__init__(
            expand=True,
            spacing=14,
            padding=ft.Padding(
                left=0,
                top=0,
                right=0,
                bottom=24,
            ),
            auto_scroll=False,
        )

        self.db_path = Path(db_path)
        self.controls = []

    def _load_data(self):
        if not self.db_path.exists():
            return [], [], False

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row

            session_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(sessions)"
                ).fetchall()
            }

            task_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(tasks)"
                ).fetchall()
            }

            if "sessions" in {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }:
                sessions = conn.execute(
                    "SELECT * FROM sessions ORDER BY started_at DESC"
                ).fetchall()
            else:
                sessions = []

            if "tasks" in {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }:
                tasks = conn.execute(
                    "SELECT * FROM tasks"
                ).fetchall()
            else:
                tasks = []

        has_step_data = "step_times_json" in session_columns
        return sessions, tasks, has_step_data

    def _collect_statistics(self):
        sessions, tasks, has_step_data = self._load_data()

        today = date.today()
        week_start = today - timedelta(days=6)

        today_seconds = 0
        week_seconds = 0
        daily_seconds = {}

        completed_steps = 0
        skipped_steps = 0

        for i in range(7):
            day = week_start + timedelta(days=i)
            daily_seconds[day] = 0

        for session in sessions:
            started = parse_datetime(session["started_at"])

            try:
                seconds = max(0, int(session["active_seconds"] or 0))
            except (ValueError, TypeError):
                seconds = 0

            if started:
                session_day = started.date()

                if session_day == today:
                    today_seconds += seconds

                if week_start <= session_day <= today:
                    week_seconds += seconds
                    daily_seconds[session_day] += seconds

            if has_step_data:
                done, skipped = count_microsteps(
                    session["step_times_json"]
                )
                completed_steps += done
                skipped_steps += skipped

        completed_tasks = sum(
            1 for task in tasks
            if is_true(task["completed"])
        )

        total_tasks = len(tasks)

        return {
            "today_seconds": today_seconds,
            "week_seconds": week_seconds,
            "completed_tasks": completed_tasks,
            "total_tasks": total_tasks,
            "completed_steps": completed_steps,
            "skipped_steps": skipped_steps,
            "daily_seconds": daily_seconds,
            "sessions": sessions,
            "has_step_data": has_step_data,
        }

    def _card(self, title, value, subtitle, color=ACCENT):
        return ft.Container(
            expand=True,
            padding=16,
            bgcolor=CARD,
            border_radius=16,
            content=ft.Column(
                spacing=7,
                controls=[
                    ft.Text(title, size=12, color=MUTED),
                    ft.Text(
                        value,
                        size=23,
                        weight=ft.FontWeight.BOLD,
                        color=color,
                    ),
                    ft.Text(subtitle, size=11, color=MUTED),
                ],
            ),
        )

    def _section_title(self, title):
        return ft.Text(
            title,
            size=16,
            weight=ft.FontWeight.BOLD,
            color=TEXT,
        )

    def _daily_chart(self, daily_seconds):
        max_seconds = max(daily_seconds.values(), default=0)
        max_seconds = max(max_seconds, 1)

        rows = []

        for day, seconds in daily_seconds.items():
            fraction = seconds / max_seconds
            bar_width = max(3, int(190 * fraction))

            rows.append(
                ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            day.strftime("%d.%m"),
                            width=48,
                            size=11,
                            color=MUTED,
                        ),
                        ft.Container(
                            width=190,
                            height=11,
                            bgcolor=TRACK,
                            border_radius=8,
                            content=ft.Container(
                                width=bar_width,
                                height=11,
                                bgcolor=ACCENT,
                                border_radius=8,
                            ),
                        ),
                        ft.Text(
                            format_duration(seconds),
                            size=11,
                            color=TEXT,
                        ),
                    ],
                )
            )

        return ft.Container(
            padding=16,
            bgcolor=CARD,
            border_radius=16,
            content=ft.Column(
                spacing=12,
                controls=[
                    self._section_title("Активность за 7 дней"),
                    *rows,
                ],
            ),
        )

    def _recent_sessions(self, sessions):
        items = []

        for session in sessions[:5]:
            started = parse_datetime(session["started_at"])

            date_text = (
                started.strftime("%d.%m.%Y, %H:%M")
                if started else "Дата неизвестна"
            )

            name = session["task_name"] or "Без названия"
            duration = format_duration(session["active_seconds"])

            completed = is_true(session["completed"])

            status = (
                "Завершена"
                if completed
                else "Не завершена"
            )

            status_color = GREEN if completed else ORANGE

            items.append(
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=9),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                expand=True,
                                spacing=3,
                                controls=[
                                    ft.Text(
                                        name,
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=TEXT,
                                    ),
                                    ft.Text(
                                        date_text,
                                        size=11,
                                        color=MUTED,
                                    ),
                                ],
                            ),
                            ft.Column(
                                horizontal_alignment=ft.CrossAxisAlignment.END,
                                spacing=3,
                                controls=[
                                    ft.Text(
                                        duration,
                                        size=12,
                                        weight=ft.FontWeight.BOLD,
                                        color=TEXT,
                                    ),
                                    ft.Text(
                                        status,
                                        size=10,
                                        color=status_color,
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )

            items.append(ft.Divider(height=1, color=TRACK))

        if not items:
            items.append(
                ft.Text(
                    "Рабочих сессий пока нет.",
                    color=MUTED,
                    size=12,
                )
            )

        return ft.Container(
            padding=16,
            bgcolor=CARD,
            border_radius=16,
            content=ft.Column(
                spacing=5,
                controls=[
                    self._section_title("Последние сессии"),
                    *items,
                ],
            ),
        )

    def refresh(self, e=None):
        try:
            data = self._collect_statistics()
        except (sqlite3.Error, OSError) as error:
            self.controls = [
                ft.Text(
                    f"Не удалось загрузить статистику: {error}",
                    color="#C45B5B",
                )
            ]
            if self.page:
                self.update()
            return

        if not data["sessions"] and not data["total_tasks"]:
            empty_text = "Пока недостаточно данных для статистики."
        else:
            empty_text = None

        self.controls = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(
                        "Статистика",
                        size=23,
                        weight=ft.FontWeight.BOLD,
                        color=TEXT,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.REFRESH,
                        tooltip="Обновить статистику",
                        icon_color=ACCENT,
                        on_click=self.refresh,
                    ),
                ],
            ),

            ft.Row(
                spacing=10,
                controls=[
                    self._card(
                        "Сегодня",
                        format_duration(data["today_seconds"]),
                        "Время активной работы",
                    ),
                    self._card(
                        "За неделю",
                        format_duration(data["week_seconds"]),
                        "Последние 7 дней",
                    ),
                ],
            ),

            ft.Row(
                spacing=10,
                controls=[
                    self._card(
                        "Задачи",
                        str(data["completed_tasks"]),
                        f"Завершено из {data['total_tasks']}",
                        GREEN,
                    ),
                    self._card(
                        "Микрошаги",
                        str(data["completed_steps"]),
                        f"Пропущено: {data['skipped_steps']}",
                        ORANGE,
                    ),
                ],
            ),

            self._daily_chart(data["daily_seconds"]),
            self._recent_sessions(data["sessions"]),
        ]

        if empty_text:
            self.controls.insert(
                1,
                ft.Text(empty_text, size=12, color=MUTED),
            )

        if not data["has_step_data"]:
            self.controls.insert(
                4,
                ft.Text(
                    "Данные по микрошагам пока недоступны.",
                    size=11,
                    color=MUTED,
                ),
            )

        try:
            self.update()
        except RuntimeError:
            pass
