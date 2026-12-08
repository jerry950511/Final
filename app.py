from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

from music_trends.csv_import import (
    WeeklyChartFile,
    chart_name_from_filename,
    parse_spotify_csv,
    parse_weekly_chart_filename,
)
from music_trends.database import (
    initialize_database,
    delete_chart,
    list_chart_names,
    load_entries,
    replace_snapshots,
)


DATABASE_PATH = Path(__file__).parent / "data" / "music_charts.db"

st.set_page_config(
    page_title="音樂排行榜與熱門趨勢",
    page_icon="🎵",
    layout="wide",
)
initialize_database(DATABASE_PATH)
chart_names = list_chart_names(DATABASE_PATH)


def display_chart_name(chart_name: str) -> str:
    labels = {
        "regional-global-weekly": "Spotify 全球週榜",
        "regional-tw-weekly": "Spotify 台灣週榜",
    }
    return labels.get(chart_name, chart_name.replace("-", " ").title())


st.title("🎵 音樂排行榜與歌曲熱門趨勢")
if "flash_message" in st.session_state:
    st.success(st.session_state.pop("flash_message"))
st.caption(
    "一次匯入多份 Spotify Charts 週榜 CSV，累積每週排行榜快照，"
    "分析歌手上榜次數與歌曲排名變化。"
)

with st.sidebar:
    st.header("匯入排行榜")
    uploaded_files = st.file_uploader(
        "選擇 Spotify Charts CSV（可多選）",
        type=["csv"],
        accept_multiple_files=True,
    )
    file_periods: dict[int, tuple[WeeklyChartFile | None, date | None, date | None]] = {}
    if uploaded_files:
        for index, uploaded_file in enumerate(uploaded_files):
            chart_file = parse_weekly_chart_filename(uploaded_file.name)
            if chart_file is not None:
                st.caption(
                    f"{uploaded_file.name}："
                    f"{chart_file.period_start.isoformat()} ~ "
                    f"{chart_file.period_end.isoformat()}"
                )
                file_periods[index] = (
                    chart_file,
                    chart_file.period_start,
                    chart_file.period_end,
                )
            else:
                st.warning(
                    f"檔名「{uploaded_file.name}」不符合 "
                    "regional-global-weekly-YYYY-MM-DD.csv 格式，"
                    "請指定此排行榜週期。"
                )
                with st.expander(f"設定日期：{uploaded_file.name}", expanded=True):
                    start_column, end_column = st.columns(2)
                    period_start = start_column.date_input(
                        "開始日期",
                        value=None,
                        key=f"period_start_{index}_{uploaded_file.name}",
                    )
                    period_end = end_column.date_input(
                        "結束日期",
                        value=None,
                        key=f"period_end_{index}_{uploaded_file.name}",
                    )
                    file_periods[index] = (None, period_start, period_end)

    st.caption(
        "符合格式時，檔名日期視為週期結束日，並往前推 6 天作為開始日。"
        "CSV 至少需要 rank、track_name/song_name、artist_names/artist 欄位。"
    )
    if st.button("匯入所有檔案", type="primary", width="stretch"):
        if not uploaded_files:
            st.error("請先選擇一個或多個 CSV 檔案。")
        else:
            try:
                snapshots = []
                for index, uploaded_file in enumerate(uploaded_files):
                    chart_file, period_start, period_end = file_periods[index]
                    if period_start is None or period_end is None:
                        raise ValueError(
                            f"請補齊「{uploaded_file.name}」的開始與結束日期。"
                        )
                    if period_start > period_end:
                        raise ValueError(
                            f"「{uploaded_file.name}」的開始日期不可晚於結束日期。"
                        )

                    chart_name = (
                        chart_file.chart_name
                        if chart_file is not None
                        else chart_name_from_filename(uploaded_file.name)
                    )
                    entries = parse_spotify_csv(
                        uploaded_file.getvalue(),
                        period_end,
                        period_start=period_start,
                    )
                    snapshots.append((chart_name, entries))

                row_count = replace_snapshots(DATABASE_PATH, snapshots)
            except (ValueError, OSError, sqlite3.Error) as error:
                st.error(str(error))
            else:
                st.success(
                    f"已匯入 {len(snapshots)} 個週快照，共 {row_count} 首歌曲。"
                )

    st.divider()
    st.caption(
        "排行榜資料請從 Spotify Charts 網站下載 CSV。"
        "重新匯入同一排行榜、同一週期結束日會取代舊快照。"
    )

    st.divider()
    st.subheader("刪除排行榜")
    if chart_names:
        chart_to_delete = st.selectbox(
            "選擇要刪除的排行榜",
            chart_names,
            format_func=display_chart_name,
            key="chart_to_delete",
        )
        st.warning("刪除會移除該排行榜的所有週資料，無法復原。")
        confirmed = st.checkbox(
            f"確認刪除「{display_chart_name(chart_to_delete)}」",
            key=f"confirm_delete_{chart_to_delete}",
        )
        if st.button(
            "刪除所選排行榜",
            disabled=not confirmed,
            width="stretch",
        ):
            try:
                deleted_rows = delete_chart(DATABASE_PATH, chart_to_delete)
            except sqlite3.Error as error:
                st.error(f"刪除排行榜失敗：{error}")
            else:
                st.session_state["flash_message"] = (
                    f"已刪除「{display_chart_name(chart_to_delete)}」，"
                    f"共移除 {deleted_rows} 筆歌曲資料。"
                )
                st.rerun()
    else:
        st.caption("目前沒有可刪除的排行榜。")

chart_names = list_chart_names(DATABASE_PATH)
if not chart_names:
    st.info("目前還沒有資料。請從左側匯入 Spotify Charts CSV 開始。")
    st.stop()

selected_chart = st.sidebar.selectbox(
    "查看排行榜",
    chart_names,
    format_func=display_chart_name,
)
all_entries = pd.DataFrame(
    load_entries(DATABASE_PATH, chart_name=selected_chart)
)
all_entries["chart_date"] = pd.to_datetime(all_entries["chart_date"])
week_dates = sorted(all_entries["chart_date"].dt.date.unique())
week_state_key = f"selected_week_{selected_chart}"
week_date_values = {week.isoformat() for week in week_dates}
if st.session_state.get(week_state_key) not in week_date_values:
    st.session_state[week_state_key] = max(week_dates).isoformat()
selected_week = date.fromisoformat(st.session_state[week_state_key])
selected_week_index = week_dates.index(selected_week)

previous_column, week_label_column, next_column = st.columns([1, 3, 1])
with previous_column:
    if st.button(
        "← 上一組",
        disabled=selected_week_index == 0,
        width="stretch",
        key=f"previous_week_{selected_chart}",
    ):
        st.session_state[week_state_key] = week_dates[
            selected_week_index - 1
        ].isoformat()
        st.rerun()
with week_label_column:
    st.caption(
        f"第 {selected_week_index + 1} / {len(week_dates)} 組"
    )
with next_column:
    if st.button(
        "下一組 →",
        disabled=selected_week_index == len(week_dates) - 1,
        width="stretch",
        key=f"next_week_{selected_chart}",
    ):
        st.session_state[week_state_key] = week_dates[
            selected_week_index + 1
        ].isoformat()
        st.rerun()

selected_week_entries = all_entries[
    all_entries["chart_date"].dt.date == selected_week
].copy()

available_dates = all_entries["chart_date"].dt.date
min_date = available_dates.min()
max_date = available_dates.max()
default_start = max(min_date, max_date - timedelta(days=29))

date_range = st.sidebar.date_input(
    "分析日期區間",
    value=(default_start, max_date),
    min_value=min_date,
    max_value=max_date,
)
if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date = end_date = date_range

entries = pd.DataFrame(
    load_entries(
        DATABASE_PATH,
        chart_name=selected_chart,
        start_date=start_date,
        end_date=end_date,
    )
)
if entries.empty:
    st.warning("所選日期區間沒有排行榜資料。")
    st.stop()

entries["chart_date"] = pd.to_datetime(entries["chart_date"])
latest_period_start = pd.to_datetime(
    selected_week_entries["period_start"]
).min()

st.subheader(
    f"{display_chart_name(selected_chart)}｜"
    f"{latest_period_start:%Y-%m-%d} ~ {selected_week:%Y-%m-%d}"
)
st.dataframe(
    selected_week_entries[
        ["rank", "song_name", "artist_names"]
    ].rename(
        columns={
            "rank": "排名",
            "song_name": "歌曲",
            "artist_names": "歌手",
        }
    ),
    hide_index=True,
    width="stretch",
)

st.subheader("歌手上榜次數 Top 10")
artist_counts = (
    entries["artist_names"]
    .fillna("")
    .str.split(r"\s*,\s*")
    .explode()
    .str.strip()
)
artist_counts = (
    artist_counts[artist_counts.ne("")]
    .value_counts()
    .head(10)
    .rename_axis("歌手")
    .reset_index(name="上榜次數")
)
if artist_counts.empty:
    st.info("目前沒有可分析的歌手資料。")
else:
    st.plotly_chart(
        px.bar(
            artist_counts.sort_values("上榜次數"),
            x="上榜次數",
            y="歌手",
            orientation="h",
            color="上榜次數",
            color_continuous_scale="teal",
        ),
        width="stretch",
    )

st.subheader("歌曲排名變化")
track_options = (
    entries[["song_name", "artist_names"]]
    .drop_duplicates()
    .sort_values(["song_name", "artist_names"])
)
track_choices = list(track_options.itertuples(index=False, name=None))
selected_track = st.selectbox(
    "選擇歌曲",
    track_choices,
    format_func=lambda track: f"{track[0]} — {track[1]}",
)
trend = entries[
    (entries["song_name"] == selected_track[0])
    & (entries["artist_names"] == selected_track[1])
].copy()
trend = trend.sort_values("chart_date")
trend["week_period"] = (
    pd.to_datetime(trend["period_start"]).dt.strftime("%Y-%m-%d")
    + " ~ "
    + trend["chart_date"].dt.strftime("%Y-%m-%d")
)
st.plotly_chart(
    px.line(
        trend,
        x="week_period",
        y="rank",
        markers=True,
        labels={
            "week_period": "週期",
            "rank": "排名",
        },
        category_orders={
            "week_period": trend["week_period"].drop_duplicates().tolist()
        },
    ).update_yaxes(autorange="reversed", dtick=1),
    width="stretch",
)
