# 音樂排行榜與歌曲熱門趨勢

以 Streamlit、SQLite 與 Spotify Charts CSV 建立排行榜分析介面。

## 啟動

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

## 匯入資料

1. 從 [Spotify Charts](https://charts.spotify.com/charts/overview/global) 下載排行榜 CSV。
2. 在左側一次選擇一份或多份週榜 CSV。建議檔名使用 `regional-global-weekly-YYYY-MM-DD.csv`，例如 `regional-global-weekly-2026-11-26.csv`。
3. 檔名日期視為週期結束日，程式會往前推 6 天作為開始日；範例週期為 `2026-11-20 ~ 2026-11-26`。
4. 檔名不符合格式時，介面會要求逐檔輸入週期開始與結束日期。
5. 確認區間後按「匯入所有檔案」。同一批次會先驗證所有檔案，再一次寫入資料庫；若有檔案格式錯誤，該批次不會部分匯入。
6. 重新匯入同一排行榜、同一週期結束日會取代該週快照，不會重複計數。

CSV 至少需要 `rank`、`track_name`（或 `song_name`）及 `artist_names`（或 `artist`）欄位。Spotify 官方 CSV 的 `uri`、`source` 欄位會一併保留；額外提供 `date` 欄位時也會匯入。

歌曲排名趨勢以每份週榜為一個資料點；至少匯入兩週，才能看到排名變化。

## 切換週榜

首頁預設顯示日期最新的一組。使用排行榜上方的「上一組」和「下一組」按鈕，可依週期切換查看已匯入的各組排行榜資料。

## 刪除排行榜

在左側「刪除排行榜」區塊選擇排行榜，勾選確認後按「刪除所選排行榜」。這會刪除該排行榜的所有週資料，但不影響其他排行榜；刪除後無法復原。

## 測試

```bash
python -m unittest discover -s tests -v
```
