# 九命聖所

迷因貓抽卡網站。向沉睡的貓神獻上供品，從迷霧裡召來一隻迷因貓，再用最莊嚴的史詩排場介紹牠。抽到的卡會存進收藏庫。

網站在 <https://paramecium5.github.io/cat-gacha/>。

## 抽卡規則

- 單抽一次抽一張。十連抽一次抽十張，而且至少有一張史詩以上。
- 機率是神話 1%、傳說 4%、史詩 12%、稀有 30%、普通 53%。
- 連續 59 抽都沒有傳說或神話時，第 60 抽一定是傳說或神話。
- 收藏只存在這個瀏覽器的 `localStorage`。換瀏覽器或清除網站資料，收藏就會消失。

完整規則和卡片資料格式寫在 [CONTRACT.md](CONTRACT.md)。

## 在本機執行

網站是純靜態檔案，不需要建置。在 repo 根目錄執行下面的指令，再打開 <http://localhost:8000/>。

```sh
python3 -m http.server 8000
```

網址加上 `?seed=123` 時，每次抽卡的結果都一樣，方便測試。

## 測試

| 指令 | 檢查的東西 |
| --- | --- |
| `node --test tests/` | 抽卡規則、演出狀態機、存檔解析 |
| `bash tools/mutate.sh` | 一次改壞一條規則，確認測試會失敗 |
| `python3 -I tools/check_cards.py` | `data/cards.json` 和 `img/cards/` 符合 `CONTRACT.md` |
| `python3 tools/verify.py` | 用無頭 Chromium 跑完整流程，截圖存到 `shots/` |

`check_cards.py`、`build_cards.py` 和 `sheets.py` 需要 Pillow，`clips.py` 還需要 `ffmpeg`。`verify.py` 和 `pacing.py` 需要 Python 版的 Playwright 和它的 Chromium。

## 修改卡片

每張卡的圖片來源、名稱、台詞、稀有度、裁切範圍和焦點都寫在 `tools/picks.json`。

1. 編輯 `tools/picks.json`。
2. 執行 `python3 -I tools/build_cards.py`，重建 `data/cards.json` 和 `img/cards/`。
3. 執行 `python3 -I tools/check_cards.py`。

玩家的收藏用卡片 id 記錄。已經上線的 id 不要改名，也不要拿來給別張卡用。

要找新圖時有兩個工具，候選圖都會先存進 `.cache/`：

- `tools/search.py` 從 Know Your Meme、imgflip 和 Bored Panda 收集貓咪迷因的候選圖。
- `tools/clips.py` 收集短影音迷因的畫面。每個迷因要去哪裡找寫在 `tools/targets.json`，來源有 Tenor 的影片（用 `ffmpeg` 抽出畫面）、Know Your Meme、YouTube 縮圖和 Bilibili 封面。

`tools/sheets.py` 會把候選圖排成編號縮圖表，方便挑選。挑好之後寫進 `tools/picks.json`，再照上面的步驟重建。

## 圖片來源

卡面是網路上的貓咪迷因圖，權利屬於原作者。網站不營利，只把圖片縮小和裁切成卡面，卡名和台詞是本站自己的惡搞。每張卡的迷因名稱、找到圖的網站和原始網址寫在 `data/cards.json` 的 `credit` 欄位，知道作者時也會寫上作者。網站的「圖片來源」頁會列出每張卡的來源。原作者想撤下圖片，可以到 [GitHub issues](https://github.com/paramecium5/cat-gacha/issues) 提出。圖片都縮小成長邊最多 720 px 的 WebP。

## 程式結構

| 檔案 | 內容 |
| --- | --- |
| `js/rules.js` | 抽卡規則。不碰畫面，也不碰存檔。 |
| `js/machine.js` | 抽卡演出的狀態機 |
| `js/storage.js` | 讀寫存檔。壞掉的資料會當成新的收藏。 |
| `js/stage.js`、`js/fx.js`、`js/audio.js` | 演出畫面、粒子特效、合成音效 |
| `js/app.js` | 路由、收藏庫、卡片詳情 |

設計說明、狀態機的轉換表和已知問題寫在 [NOTES.md](NOTES.md)。
