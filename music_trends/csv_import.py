from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
import re

import pandas as pd


@dataclass(frozen=True)
class ChartEntry:
    chart_date: date
    rank: int
    song_name: str
    artist_names: str
    track_uri: str | None
    source: str | None
    period_start: date | None = None


@dataclass(frozen=True)
class WeeklyChartFile:
    chart_name: str
    period_start: date
    period_end: date


_WEEKLY_FILENAME = re.compile(
    r"^(?P<chart_name>regional-[a-z0-9-]+-weekly)-"
    r"(?P<period_end>\d{4}-\d{2}-\d{2})\.csv$"
)
_WEEKLY_CHART_PREFIX = re.compile(
    r"^(?P<chart_name>regional-[a-z0-9-]+-weekly)(?:-|$)"
)


_HEADER_ALIASES = {
    "rank": {"rank", "position"},
    "song_name": {"track_name", "song_name", "song", "title"},
    "artist_names": {"artist_names", "artists", "artist", "artist_name"},
    "track_uri": {"uri", "track_uri", "spotify_uri", "track_id"},
    "source": {"source"},
    "chart_date": {"chart_date", "date"},
}


def _normalize_header(value: object) -> str:
    text = str(value).strip().lstrip("\ufeff").lower()
    return re.sub(r"[\s\-]+", "_", text)


def _clean_optional(value: object) -> str | None:
    if pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def parse_weekly_chart_filename(filename: str) -> WeeklyChartFile | None:
    """Return the seven-day period encoded by a Spotify weekly chart filename."""
    match = _WEEKLY_FILENAME.fullmatch(Path(filename).name)
    if match is None:
        return None

    try:
        period_end = date.fromisoformat(match["period_end"])
    except ValueError:
        return None

    return WeeklyChartFile(
        chart_name=match["chart_name"],
        period_start=period_end - timedelta(days=6),
        period_end=period_end,
    )


def chart_name_from_filename(filename: str) -> str:
    """Infer a chart identifier from a filename, including malformed dates."""
    basename = Path(filename).name
    match = _WEEKLY_CHART_PREFIX.match(basename)
    if match:
        return match["chart_name"]
    return Path(basename).stem


def parse_spotify_csv(
    content: bytes,
    fallback_date: date,
    period_start: date | None = None,
) -> list[ChartEntry]:
    """Parse a Spotify Charts CSV using the supplied snapshot period."""
    try:
        frame = pd.read_csv(BytesIO(content))
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as error:
        raise ValueError(f"無法讀取 CSV：{error}") from error

    if frame.empty:
        raise ValueError("CSV 沒有任何歌曲資料。")

    columns = {_normalize_header(column): column for column in frame.columns}
    resolved: dict[str, object] = {}
    for field, aliases in _HEADER_ALIASES.items():
        match = next(
            (columns[alias] for alias in aliases if alias in columns),
            None,
        )
        if match is not None:
            resolved[field] = match

    missing = {"rank", "song_name", "artist_names"} - resolved.keys()
    if missing:
        names = ", ".join(sorted(missing))
        raise ValueError(
            f"CSV 缺少必要欄位：{names}。"
            "需要 rank、track_name/song_name、artist_names/artist。"
        )

    entries: list[ChartEntry] = []
    seen_ranks: set[tuple[date, int]] = set()
    for row_number, row in enumerate(frame.to_dict(orient="records"), start=2):
        raw_rank = pd.to_numeric(row[resolved["rank"]], errors="coerce")
        if pd.isna(raw_rank) or not float(raw_rank).is_integer() or raw_rank < 1:
            raise ValueError(f"第 {row_number} 列的排名必須是正整數。")

        song_name = _clean_optional(row[resolved["song_name"]])
        artist_names = _clean_optional(row[resolved["artist_names"]])
        if not song_name or not artist_names:
            raise ValueError(f"第 {row_number} 列缺少歌曲名稱或歌手。")

        chart_date = fallback_date
        if period_start is None and "chart_date" in resolved:
            raw_date = _clean_optional(row[resolved["chart_date"]])
            if raw_date:
                parsed_date = pd.to_datetime(raw_date, errors="coerce")
                if pd.isna(parsed_date):
                    raise ValueError(f"第 {row_number} 列的日期格式無法辨識。")
                chart_date = parsed_date.date()

        rank = int(raw_rank)
        key = (chart_date, rank)
        if key in seen_ranks:
            raise ValueError(
                f"{chart_date.isoformat()} 的排行榜有重複排名 {rank}。"
            )
        seen_ranks.add(key)

        entries.append(
            ChartEntry(
                chart_date=chart_date,
                rank=rank,
                song_name=song_name,
                artist_names=artist_names,
                track_uri=_clean_optional(row[resolved["track_uri"]])
                if "track_uri" in resolved
                else None,
                source=_clean_optional(row[resolved["source"]])
                if "source" in resolved
                else None,
                period_start=period_start or chart_date,
            )
        )

    return entries
