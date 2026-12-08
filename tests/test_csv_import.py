from datetime import date
import unittest

from music_trends.csv_import import (
    chart_name_from_filename,
    parse_spotify_csv,
    parse_weekly_chart_filename,
)


class SpotifyCsvImportTests(unittest.TestCase):
    def test_parses_spotify_charts_columns_and_fallback_date(self) -> None:
        csv_content = (
            "rank,uri,artist_names,track_name,source\n"
            "1,spotify:track:abc,\"Singer A, Singer B\",Song A,Album A\n"
        ).encode()

        entries = parse_spotify_csv(csv_content, date(2026, 12, 8))

        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].rank, 1)
        self.assertEqual(entries[0].song_name, "Song A")
        self.assertEqual(entries[0].artist_names, "Singer A, Singer B")
        self.assertEqual(entries[0].chart_date, date(2026, 12, 8))

    def test_uses_date_column_when_present(self) -> None:
        csv_content = (
            "rank,song_name,artist,date\n"
            "2,Song B,Singer B,2026-12-07\n"
        ).encode()

        entries = parse_spotify_csv(csv_content, date(2026, 12, 8))

        self.assertEqual(entries[0].chart_date, date(2026, 12, 7))

    def test_weekly_filename_resolves_seven_day_period(self) -> None:
        chart_file = parse_weekly_chart_filename(
            "regional-global-weekly-2026-11-26.csv"
        )

        self.assertIsNotNone(chart_file)
        assert chart_file is not None
        self.assertEqual(chart_file.chart_name, "regional-global-weekly")
        self.assertEqual(chart_file.period_start, date(2026, 11, 20))
        self.assertEqual(chart_file.period_end, date(2026, 11, 26))

    def test_invalid_filename_requests_manual_period_and_keeps_chart_name(self) -> None:
        self.assertIsNone(
            parse_weekly_chart_filename("regional-global-weekly-last-week.csv")
        )
        self.assertEqual(
            chart_name_from_filename("regional-global-weekly-last-week.csv"),
            "regional-global-weekly",
        )

    def test_explicit_week_period_overrides_csv_date_column(self) -> None:
        csv_content = (
            "rank,song_name,artist,date\n"
            "2,Song B,Singer B,2026-11-26\n"
        ).encode()

        entries = parse_spotify_csv(
            csv_content,
            date(2026, 11, 26),
            period_start=date(2026, 11, 20),
        )

        self.assertEqual(entries[0].chart_date, date(2026, 11, 26))
        self.assertEqual(entries[0].period_start, date(2026, 11, 20))

    def test_rejects_duplicate_ranks_in_same_snapshot(self) -> None:
        csv_content = (
            "rank,song_name,artist\n"
            "1,Song A,Singer A\n"
            "1,Song B,Singer B\n"
        ).encode()

        with self.assertRaisesRegex(ValueError, "重複排名"):
            parse_spotify_csv(csv_content, date(2026, 12, 8))

    def test_rejects_missing_required_columns(self) -> None:
        with self.assertRaisesRegex(ValueError, "缺少必要欄位"):
            parse_spotify_csv(
                b"rank,track_name\n1,Song A\n",
                date(2026, 12, 8),
            )


if __name__ == "__main__":
    unittest.main()
