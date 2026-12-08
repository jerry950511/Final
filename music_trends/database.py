from __future__ import annotations

from datetime import date
from pathlib import Path
import sqlite3
from typing import Iterable

from music_trends.csv_import import ChartEntry


def initialize_database(database_path: Path) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS chart_entries (
                id INTEGER PRIMARY KEY,
                chart_name TEXT NOT NULL,
                chart_date TEXT NOT NULL,
                period_start TEXT NOT NULL,
                rank INTEGER NOT NULL CHECK (rank > 0),
                song_name TEXT NOT NULL,
                artist_names TEXT NOT NULL,
                track_uri TEXT,
                source TEXT,
                UNIQUE (chart_name, chart_date, rank)
            )
            """
        )
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(chart_entries)"
            ).fetchall()
        }
        if "period_start" not in columns:
            connection.execute(
                "ALTER TABLE chart_entries "
                "ADD COLUMN period_start TEXT NOT NULL DEFAULT ''"
            )
            connection.execute(
                "UPDATE chart_entries SET period_start = chart_date "
                "WHERE period_start = ''"
            )
        if "genre" in columns:
            connection.execute(
                "ALTER TABLE chart_entries DROP COLUMN genre"
            )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_chart_entries_song_date
            ON chart_entries (chart_name, song_name, chart_date)
            """
        )


def replace_snapshot(
    database_path: Path,
    chart_name: str,
    entries: Iterable[ChartEntry],
) -> int:
    return replace_snapshots(database_path, [(chart_name, entries)])


def replace_snapshots(
    database_path: Path,
    snapshots: Iterable[tuple[str, Iterable[ChartEntry]]],
) -> int:
    prepared: list[tuple[str, str, list[ChartEntry]]] = []
    seen_snapshots: set[tuple[str, str]] = set()
    total_rows = 0

    for chart_name, entries in snapshots:
        chart_name = chart_name.strip()
        if not chart_name:
            raise ValueError("排行榜名稱不可為空。")

        rows = list(entries)
        if not rows:
            raise ValueError("沒有可儲存的歌曲資料。")

        dates = {entry.chart_date for entry in rows}
        if len(dates) != 1:
            raise ValueError("一次匯入只能包含同一個排行榜日期。")
        snapshot_date = next(iter(dates)).isoformat()
        snapshot_key = (chart_name, snapshot_date)
        if snapshot_key in seen_snapshots:
            raise ValueError(
                f"同一批次包含重複排行榜日期：{chart_name} {snapshot_date}。"
            )
        seen_snapshots.add(snapshot_key)
        prepared.append((chart_name, snapshot_date, rows))
        total_rows += len(rows)

    if not prepared:
        raise ValueError("沒有可儲存的排行榜快照。")

    connection = sqlite3.connect(database_path)
    try:
        connection.execute("BEGIN")
        for chart_name, snapshot_date, rows in prepared:
            connection.execute(
                "DELETE FROM chart_entries "
                "WHERE chart_name = ? AND chart_date = ?",
                (chart_name, snapshot_date),
            )
            connection.executemany(
                """
                INSERT INTO chart_entries (
                    chart_name, chart_date, period_start, rank, song_name,
                    artist_names, track_uri, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        chart_name,
                        entry.chart_date.isoformat(),
                        (entry.period_start or entry.chart_date).isoformat(),
                        entry.rank,
                        entry.song_name,
                        entry.artist_names,
                        entry.track_uri,
                        entry.source,
                    )
                    for entry in rows
                ],
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    return total_rows


def list_chart_names(database_path: Path) -> list[str]:
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            "SELECT DISTINCT chart_name FROM chart_entries ORDER BY chart_name"
        ).fetchall()
    return [row[0] for row in rows]


def delete_chart(database_path: Path, chart_name: str) -> int:
    with sqlite3.connect(database_path) as connection:
        cursor = connection.execute(
            "DELETE FROM chart_entries WHERE chart_name = ?",
            (chart_name,),
        )
    return cursor.rowcount


def load_entries(
    database_path: Path,
    chart_name: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, object]]:
    conditions: list[str] = []
    parameters: list[object] = []

    if chart_name is not None:
        conditions.append("chart_name = ?")
        parameters.append(chart_name)
    if start_date is not None:
        conditions.append("chart_date >= ?")
        parameters.append(start_date.isoformat())
    if end_date is not None:
        conditions.append("chart_date <= ?")
        parameters.append(end_date.isoformat())

    query = """
        SELECT chart_name, chart_date, rank, song_name, artist_names,
               period_start, track_uri, source
        FROM chart_entries
    """
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY chart_date, rank"

    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in rows]
