# 驗收、缺失和生成測試對照

盤點來源為本工作樹可追溯的四個 Canvas Slides 提交（609980a、2baf35a、6c759e3、ad43631）、ACCEPTANCE.md、既有 tests 與 scripts 的測試斷言，以及這輪對話的具體回報。版本提交中的同一現象合併為一項。總數是這份清單的口徑，無從推定未留檔的問題。測試結果以當次 output 及 OPTIMIZATION.md 為準。

**讀法**　G 是生成多個輸入或操作序列，M 是固定情境或輸入矩陣，R 是在舊版重播或局部故障注入。M 不能代替 G。G 只覆蓋表列規則，不代表曾讓相同根因重現。檔名前綴 T 指 tests/，S 指 scripts/。種子 310071。fast-check 失敗輸出 seed、path、最小輸入，指定相同 seed、path 到 fc.assert 的選項即可重播。Chrome 固定案例保留截圖或 JSON，隨機案例另記動作和種子。

| ID | 觸發與不能破壞的規則 | 自動化入口 | 類別 |
|---|---|---|---|
| 01 | 原生畫布中的文字必須能開始輸入，輸出可重開 | S interaction、navigation_acceptance、acceptance | G、M |
| 02 | 自由物件從 translate none 開始，拖曳結果必須是有限位移 | S interaction、advanced_acceptance | G、M |
| 03 | 重新整理後專案、頁數、最後一筆文字一致 | S navigation_acceptance、interaction、benchmark | G、M |
| 04 | 原始 Lucide 字典與內建腳本相容，兩風格不出現未捕捉錯誤 | T invariants、S layouts_acceptance、playback_acceptance | G、M |
| 05 | 版型縮圖不缺圖、不漏項與中線 | T invariants、S layouts_acceptance、playback_acceptance、finish-layouts | G、M，逐項美術完整性仍需人看 |
| 06 | 載入亂序不讓舊畫面解鎖新頁，舊畫布不得誤寫新縮圖 | S navigation_acceptance、T properties | G、R，縮圖逐張像素身分僅有來源守衛 |
| 07 | 鎖定後刪除、退格、鍵盤位移無效 | S geometry_properties、advanced_acceptance | G、M |
| 08 | 根 class、style、明示家族、背景保留 | T properties、invariants | G |
| 09 | 旋轉物件群組前後外框一致，縮放旋轉後解散維持外觀 | S geometry_properties、advanced_acceptance | G、M |
| 10 | 森林綠匯入、編輯、播放、PNG、HTML、PDF 保色 | T properties、S fidelity_acceptance | G、M，原間歇黑底未穩定重現 |
| 11 | PDF 等待字型、圖片與頁面繪製，解碼失敗不得成功 | T invariants、S fidelity_acceptance | G、R |
| 12 | 逐步揭示每次一項、列印恢復進度、低動態不跳步 | T invariants、S fidelity_acceptance | G、M |
| 13 | 播放尺寸使用可用空間，保留長寬比 | S fidelity_acceptance、styles_acceptance | G、M |
| 14 | 講者保存不還原舊標題，不同欄位保留雙方更新 | T properties、transactions、S workbench_acceptance | G、M |
| 15 | 同欄異值顯示衝突，衝突期間寫入後不可採過期選擇 | T invariants、transactions、S workbench_acceptance | G、M |
| 16 | 刪除後過期分頁不得重建，交易失敗可備份 | T invariants、S workbench_acceptance | G、R |
| 17 | 只補圖片可原地修正，重複路徑不覆蓋原檔 | T properties、S workbench_acceptance | G、M |
| 18 | 選擇器錯誤不丟失草稿和輸入 | T properties、S workbench_acceptance | G、M |
| 19 | 對話框初始焦點、Tab 循環、Esc 與焦點返回 | S workbench_acceptance | G、M |
| 20 | 小視窗無裁切、互斥抽屜、倍率對應實際寬度 | S interaction、styles_acceptance、workbench_acceptance | G、M，視窗寬度用固定矩陣 |
| 21 | 從目前頁播放，隱藏頁往後再往前找，全隱藏保留 ZIP | T properties、S workbench_acceptance | G、M |
| 22 | 彈窗封鎖可重試，未就緒不得宣告列印成功 | T invariants、S workbench_acceptance | G、R |
| 23 | 版本識別與升級後提詞、專案 ID 一致 | S upgrade_acceptance | G、M |
| 24 | 介面切換日夜與強調色不改原稿 | S appearance_acceptance、fidelity_acceptance | G、M |
| 25 | 連點頁面採最後一次，載入中不重播頁面命令 | S benchmark、navigation_acceptance、verify_invariants | G、R |
| 26 | 複製備註跟隨新頁，重複匯入 ID 仍唯一 | T properties、invariants、S counterexamples | G、R |
| 27 | 199 頁兩方各新增一頁，解決容量衝突仍保留獨立修改 | T invariants、S counterexamples | G、M、R |
| 28 | 新插入的自由物件可直接群組，解散後方向鍵位移正確 | S geometry_properties | G |
| 29 | 舊復原快照不能覆蓋後到標題和多行提詞 | T invariants、properties、S workbench_acceptance | G、M |
| 30 | HTML 限制依 UTF-16 單元判定，不能用 MiB 誤導 | S limits | G、M，含三種字元與三條入口 |
| 31 | 未知腳本、事件處理器不執行，ZIP 路徑不可越界 | T invariants、properties、S advanced_acceptance | G、M |
| 32 | 移除 contenteditable 時失焦重入，不能中斷提交和切頁 | S interaction、navigation_acceptance | G、R |
| 33 | 匯入後第一次點擊應命中正確物件，150% 不能誤選 | S first_click、interaction、acceptance、workbench_acceptance | G、M，偶發首次命中失敗另列 |
| 34 | 訊息不可攔截其下方的主要操作，關閉按鈕仍可操作 | S styles_acceptance、workbench_acceptance | G、M、R，生成 25 個訊息區命中點 |

**反例索引**　原生與相容模式的同一事件回合點選 2→3→4 是固定錯頁反例。備註複製最小輸入「日」，種子 310071，縮減路徑 0:0:0。兩個新增物件與兩側各一張新增頁都是結構性反例。載入失敗、回覆重排、儲存失敗和彈窗封鎖均屬受控，不能與日常錯誤率相加。
