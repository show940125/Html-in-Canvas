# 重現本機量測與回退

使用同一部 Windows 11 電腦、同版 Google Chrome 159.0.8154.113、Node 24.22.1、Python 3.14、兩個隔離工作樹與各自的 Chrome 暫存設定檔。基準是 ad4363118bf21541886c7eff9c9abf18eb1f3262，須先在該版本獨立安裝鎖檔及建置。候選版的套件鎖檔與測試工具不可覆蓋基準。效能測試期間不並跑其他量測。每一條指令先確認前一條退出狀態，例外是下述故意保留的舊版錯誤。

## 準備

在 PowerShell 7 選用本機候選工作樹。下列為本次路徑。用新輸出名稱，避免混入舊結果。切換到其他電腦時更新三個絕對路徑。

```powershell
$root = Join-Path $HOME 'Html in Canvas\local\slides-optimization\Canvas Slides'
$base = Join-Path $env:TEMP 'canvas-slides-release-031\Canvas Slides'
$py = Join-Path $HOME 'Html in Canvas\Canvas Slides\.venv\Scripts\python.exe'
Set-Location -LiteralPath $root
$env:PYTHONIOENCODING = 'utf-8'
$run = Get-Date -Format yyyyMMdd-HHmmss
npm ci --no-audit --no-fund
& $py -m pip install -r requirements-test.txt
npm run build
```

範例 ZIP 已存在時沿用，不要在配對期間重建。全新工作樹先執行一次 `node examples/vitamin-c-style-a/build.mjs`。壓縮時間戳會影響 ZIP 雜湊，兩版必須共用同一檔案，當次比對用 output/fixture-manifest.json。輸入原件、程式與環境雜湊記錄在 output/evidence.json。測試不操作日常設定檔。

## 正確性、模型與限制

```powershell
Set-Location -LiteralPath $root
& ./scripts/verify-candidate.ps1 -Baseline $base -PythonExe $py -RunName "verify-$run"
node --expose-gc --max-old-space-size=4096 scripts/limits.mjs $base "output/limits-$run.jsonl" 5
```

verify-candidate 依序檢查單元、型別、建置、fixtures、模型、反例、程式量、切頁競態、首次點擊、圖片邊界、幾何性質、CSS、原生與相容主流程、自由物件、版型、播放、畫面、維他命 C、工作台、外觀與升級。每步均保存退出碼和單獨的 log。部分舊腳本有固定輸出目錄，重跑前請先保留欲比較的結果。模型程式不使用 Python 的 -O 最佳化，以保留斷言。limits 需要有足夠可用記憶體，其圖片部分擷取同一份 main.tsx 內的上限判定，另以 image_limits 驗證 Chrome 解碼和 UI 拒絕。

## 配對與原始資料

```powershell
Set-Location -LiteralPath $root
& $py scripts/benchmark.py --baseline "$base\dist" --candidate dist --sessions 5 --out "matrix-$run"
& $py scripts/summarize.py "output/performance/matrix-$run.jsonl" --out "summary-$run"
& $py scripts/interaction.py "$base\dist" "interaction-$run"
& $py scripts/summarize.py "output/performance/interaction-$run.jsonl" --out "interaction-summary-$run"
```

benchmark 以第一輪分開跑、後四輪交替的形式量得工作版三個檔案。合併重算時執行下列命令。interaction 遇任一分頁例外會以非零退出，包括基準已知的失焦例外。先逐筆核對 errors。若該次確有完成四種動作及重開，保留觀察值作診斷並計入失敗率。未完成的操作不填零。

```powershell
Set-Location -LiteralPath $root
& $py scripts/summarize.py output/performance/first-base.jsonl output/performance/first-candidate.jsonl output/performance/paired.jsonl
& $py scripts/summarize.py output/performance/gestures3.jsonl --out interactions
& $py scripts/summarize.py output/performance/retest-html.jsonl output/performance/retest-memory.jsonl --out repeat
& $py scripts/evidence.py $base final final-toast
node scripts/package.mjs
& $py scripts/package-check.py
```

evidence.py 彙整本次固定名稱，須先有 output/final/results.json 與上述既有輸出。完整新量測可直接比對新命名 run 的結果。最終封裝只含正式執行檔和原有五份說明，不包含測試、暫存設定檔、樣本、效能資料或本機路徑。若需重新建立同一版工作樹，先解壓本機候選 ZIP 到獨立目錄，使用另一個 Chrome 設定檔載入。

## 如何回退

本輪沒有修改日常安裝、GitHub 或既有專案資料，停止使用候選目錄即可。若使用者另行將日常安裝升級，先匯出可重編輯專案 ZIP，關閉同專案的編輯及講者頁，再從已保存的 v0.3.1 原始包回到原有安裝路徑。不要解除安裝或清除站點資料。本輪只驗證正向升級，未宣稱任意降級皆能恢復。程式可在隔離分支按提交回退，資料格式仍為 schema 1。88e79d7 是工具和版本，a5e95c6 是資料與序列化，7ca67f0 是切頁與舞台，3033247 是樣式。共用不可變版本的模型與編輯器必須一起保留或一起回退。
