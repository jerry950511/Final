from datetime import date, timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest

from music_trends.csv_import import ChartEntry
from music_trends.database import (
    delete_chart,
    initialize_database,
    list_chart_names,
    load_entries,
    replace_snapshot,
    replace_snapshots,
)


class DatabaseTests(unittest.TestCase):
    def test_reimport_replaces_only_the_matching_chart_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "charts.db"
            initialize_database(database_path)
            first = ChartEntry(
                date(2026, 12, 8), 1, "Song A", "Singer A", None, None
            )
            replacement = ChartEntry(
                date(2026, 12, 8), 1, "Song B", "Singer B", None, None
            )
            earlier = ChartEntry(
                date(2026, 12, 7), 1, "Song C", "Singer C", None, None
            )

            replace_snapshot(database_path, "Global Top 50", [first])
            replace_snapshot(database_path, "Global Top 50", [earlier])
            replace_snapshot(database_path, "Global Top 50", [replacement])
            replace_snapshot(database_path, "Taiwan Top 50", [first])

            rows = load_entries(database_path, chart_name="Global Top 50")

            self.assertEqual(
                [(row["chart_date"], row["song_name"]) for row in rows],
                [
                    ("2026-12-07", "Song C"),
                    ("2026-12-08", "Song B"),
                ],
            )
            self.assertEqual(
                list_chart_names(database_path),
                ["Global Top 50", "Taiwan Top 50"],
            )

    def test_batch_import_saves_week_ranges_for_all_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "charts.db"
            initialize_database(database_path)
            snapshots = []
            for week in range(4):
                period_end = date(2026, 11, 26) - timedelta(days=7 * week)
                period_start = period_end - timedelta(days=6)
                entry = ChartEntry(
                    period_end,
                    1,
                    f"Song {week}",
                    "Singer",
                    None,
                    None,
                    period_start,
                )
                snapshots.append(("regional-global-weekly", [entry]))

            imported_rows = replace_snapshots(database_path, snapshots)
            rows = load_entries(
                database_path,
                chart_name="regional-global-weekly",
            )

            self.assertEqual(imported_rows, 4)
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[-1]["period_start"], "2026-11-20")
            self.assertEqual(rows[-1]["chart_date"], "2026-11-26")

    def test_batch_import_rolls_back_if_a_later_snapshot_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "charts.db"
            initialize_database(database_path)
            first = ChartEntry(
                date(2026, 12, 8), 1, "Song A", "Singer A", None, None
            )
            duplicate_rank_entries = [
                ChartEntry(
                    date(2026, 12, 1),
                    1,
                    "Song B",
                    "Singer B",
                    None,
                    None,
                ),
                ChartEntry(
                    date(2026, 12, 1),
                    1,
                    "Song C",
                    "Singer C",
                    None,
                    None,
                ),
            ]

            with self.assertRaises(sqlite3.IntegrityError):
                replace_snapshots(
                    database_path,
                    [
                        ("Global", [first]),
                        ("Global", duplicate_rank_entries),
                    ],
                )

            self.assertEqual(load_entries(database_path), [])

    def test_initialization_migrates_existing_daily_database(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "charts.db"
            with sqlite3.connect(database_path) as connection:
                connection.execute(
                    """
                    CREATE TABLE chart_entries (
                        id INTEGER PRIMARY KEY,
                        chart_name TEXT NOT NULL,
                        chart_date TEXT NOT NULL,
                        rank INTEGER NOT NULL,
                        song_name TEXT NOT NULL,
                        artist_names TEXT NOT NULL,
                        track_uri TEXT,
                        source TEXT,
                        genre TEXT NOT NULL DEFAULT '',
                        UNIQUE (chart_name, chart_date, rank)
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO chart_entries (
                        chart_name, chart_date, rank, song_name, artist_names,
                        genre
                    ) VALUES (
                        'Global', '2026-12-08', 1, 'Song A', 'Singer A', 'Pop'
                    )
                    """
                )

            initialize_database(database_path)

            rows = load_entries(database_path)
            self.assertEqual(rows[0]["period_start"], "2026-12-08")
            with sqlite3.connect(database_path) as connection:
                columns = {
                    row[1]
                    for row in connection.execute(
                        "PRAGMA table_info(chart_entries)"
                    ).fetchall()
                }
            self.assertNotIn("genre", columns)
            self.assertEqual(rows[0]["song_name"], "Song A")

    def test_delete_chart_removes_all_its_weeks_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "charts.db"
            initialize_database(database_path)
            global_entries = [
                ChartEntry(
                    date(2026, 12, 8),
                    1,
                    "Global Song",
                    "Singer",
                    None,
                    None,
                ),
                ChartEntry(
                    date(2026, 12, 1),
                    1,
                    "Older Global Song",
                    "Singer",
                    None,
                    None,
                ),
            ]
            taiwan_entry = ChartEntry(
                date(2026, 12, 8),
                1,
                "Taiwan Song",
                "Singer",
                None,
                None,
            )
            replace_snapshots(
                database_path,
                [
                    ("regional-global-weekly", [entry])
                    for entry in global_entries
                ]
                + [("regional-tw-weekly", [taiwan_entry])],
            )

            deleted_rows = delete_chart(
                database_path,
                "regional-global-weekly",
            )

            self.assertEqual(deleted_rows, 2)
            self.assertEqual(
                list_chart_names(database_path),
                ["regional-tw-weekly"],
            )
            self.assertEqual(len(load_entries(database_path)), 1)


if __name__ == "__main__":
    unittest.main()
