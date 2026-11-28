# tt tool

[English](README.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

tt tool 是 Windows 上的 Android 手機活動助手，支援《塔塔冒險隊》（Clash of Critters）的釣魚、遺跡探險與主線推關。透過 USB 連線預覽手機畫面，辨識在電腦上執行。選擇活動並按下開始後才會操作手機。

**[下載 Windows x64 安裝程式](https://github.com/Estrella-071/tt-tool/releases/download/v1.0.6/tt-tool-1.0.6-windows-x64-setup.exe)** · [v1.0.6 版本資訊與檔案校驗](https://github.com/Estrella-071/tt-tool/releases/tag/v1.0.6)

![繁體中文主視窗，顯示連線區、手機預覽、釣魚與遺跡探險切換，以及右下角的語言選單](docs/images/tt-tool/zh_TW-main.png)

## 安裝與開始使用

1. 在 Windows 10 22H2 或 Windows 11（x64）開啟安裝程式並選擇語言。安裝程式已包含 Python 與 Qt。首次安裝可調整安裝資料夾，開始選單捷徑預設勾選，桌面捷徑可自行選用。完成安裝時可選擇是否開啟 **tt tool**。工具首次開啟時會沿用安裝語言。
2. 安裝 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) 和 [FFmpeg](https://ffmpeg.org/download.html#build-windows)。若工具找不到其中一個執行檔，從裝置選單開啟 **連線工具**，指定檔案後選擇 **檢查並重試**。
3. 從程式中的 **USB 連線教學** 或 [各品牌指南](docs/USB-DEBUGGING.zh-TW.md) 查詢如何開啟 USB 偵錯，以支援資料傳輸的 USB 線連接電腦，並在手機上允許偵錯。工具會自動連線至唯一已授權的手機。有多台時，選好裝置後按 **連線手機**。
4. 將遊戲維持直向並切到前景，進入對應的釣魚或遺跡探險畫面。確認預覽完整後按 **開始釣魚** 或 **開始探險**。工具視窗中，空白鍵可開始、暫停及繼續，Esc 可結束。從右下方切換介面語言。

若未選擇任何外部捷徑，可從安裝資料夾內的 **tt tool** 捷徑啟動。

## 選擇活動與調整設定

- **釣魚**辨識下鉤、上鉤、黃條與結算畫面。畫面未如預期切換時，會重新確認可操作的狀態後再試。可選擇持續釣魚，或設定下鉤次數與時間上限。
- **遺跡探險**辨識前進、首領決策、寶箱與結算。預設總勝率低於 **45%** 時撤離，紅色寶藏則採 **30%**，兩種門檻可各自調整。畫面顯示基礎勝率與隊友加成時，會相加算出總勝率。多張畫面仍無法確認首領決策時，工具會在短暫等待後戰鬥。
- **自動學習**使用確認過的控件調整位置。需要指定範圍或位置時，切換至 **手動設定**，拖曳預覽上的角點與操作點。兩種設定分開儲存。

![繁體中文遺跡探險設定，左側是示意畫面上的選區和操作點，右側可調整一般與紅色寶藏的撤離門檻](docs/images/tt-tool/zh_TW-settings.png)

*設定畫面使用示意預覽。實際辨識會受手機、串流延遲及遊戲版面變化影響。詳細行為見 [ADB 手機模式](docs/ADB.zh-TW.md)。*

## 主線推關（原始碼版本）

此原始碼版本新增 **主線推關**；上方連結的 v1.0.6 安裝程式尚未包含此功能。執行 `python qt_fishing.py --formations`，或在程式內選擇 **主線推關**。將遊戲切到主線地圖或佈陣畫面，再按 **開始推關**。

工具讀取關卡編號，查詢內附的 [Critter Formations 攻略](https://critterformations.com/)，撤回現有隊伍，再從角色欄拖曳攻略指定的塔塔至 5×5 網格。四種型態皆視為同一塔塔。確認佈陣後，工具會繼續遊戲內建的自動戰鬥。遊戲持續自動推進，首領關卡停下時，工具會讀取實際關卡並依攻略佈陣；內建續關失敗時先套用當關攻略重試，該關攻略仍失敗才等待你手動調整隊伍。每逢第 10 關首領戰、遊戲鎖住自動戰鬥時，工具會手動開始該場戰鬥，通關後再於可用時恢復內建自動推關。攻略陣型僅供參考，是否通關仍取決於你的隊伍等級等條件。

主線面板會持續顯示本章攻略收錄數與下一個未收錄關卡，預告可能需要手動處理的位置；將游標移至預告文字可查看本章全部缺漏範圍。若遊戲已自動通過未收錄關卡，就不需要介入。

點擊主線標題旁的 **i**，會開啟只有 5×5 宮格的方形圓角小視窗，圖像與排列依攻略呈現。已辨識的持有型態低於攻略時，該格顯示低飽和紅底；高於攻略則顯示低飽和綠底。型態較低本身不足以判定失敗原因。點擊空格或視窗外即可關閉，開啟與關閉皆不影響工作階段。**攻略來源** 會開啟攻略網站的目前章節。四項統計為 **開始章節**、**目前章節**、**通關數** 與 **運行時間**，章節包含關卡，例如 `27-11`。

**設定** 可選擇只觀察辨識、不操作手機，或設定佈陣後挑戰次數與時間上限。**仿手動拖曳** 預設開啟；關閉後使用固定路徑，方便重複測試。內建續關失敗後，工具先套用當關攻略挑戰一次；只有該關攻略仍失敗，才返回佈陣等待你手動調整，工作階段繼續保留。調整隊伍後在遊戲中開始戰鬥；確認開戰後自動接續監控與推關，接續時保留手動陣型；後續首領關仍依攻略佈陣。空白鍵可暫停或繼續，Esc 可結束工具工作階段。暫停或結束只會停止工具操作；已開啟的遊戲內自動戰鬥仍會繼續。攻略資料可離線使用，來源版本與署名見 [資料說明](assets/formations/README.md)。

## 更新與維護

從視窗底部選擇 **工具維護 → 檢查更新**。安裝版從 v1.0.5 起可在程式內下載並校驗新版本，經你確認後更新原安裝位置。

如果程式顯示 v1.1.0、v1.2.0 或 v1.3.0，請關閉 tt tool，再手動執行 v1.0.6 安裝程式一次。設定會保留。需要手動下載時，可選擇 **開啟發布頁**。

**工具維護** 也可開啟程式與資料資料夾，或啟動解除安裝。解除安裝前會顯示安裝位置。更新會保留資料，解除安裝也預設保留。勾選 **一併清除 tt tool 的本機資料** 才會移除。安裝程式未簽署，Windows 可能顯示「未知的發行者」。 [Windows 安裝指南](docs/INSTALLER.zh-TW.md)

## 排查與本機資料

- **手機未出現**：執行 `adb devices` 並確認裝置顯示為 `device`。若顯示 `unauthorized`，解鎖手機並允許本機 USB 偵錯。部分手機也需要製造商提供的 Windows USB 驅動程式。
- **裝置已連線，畫面仍空白**：確認 `ffmpeg -version` 可執行，檢查手機直向且畫面未鎖定，再嘗試重新連線。黑邊或裁切可在設定中調整。
- 安裝版的設定、校正與診斷記錄存於 `%LOCALAPPDATA%\tt-tool\data`。解除安裝預設保留資料。影像在本機處理，工具不會自動上傳。 [資料說明](docs/PRIVACY.zh-TW.md)

## 從原始碼執行與開發

開發環境使用 Windows、Git 與 Python 3.12。依照前述步驟準備 ADB 與 FFmpeg，再在 PowerShell 執行下列指令。

```powershell
git clone https://github.com/Estrella-071/tt-tool.git
cd tt-tool
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe qt_fishing.py
```

| 位置 | 用途 |
| --- | --- |
| [`qt_fishing.py`](qt_fishing.py)、[`fisher/visual_settings.py`](fisher/visual_settings.py) | Qt 主視窗、語言切換與圖形化設定 |
| [`fisher/adb.py`](fisher/adb.py) | 透過 ADB 擷取畫面、由 FFmpeg 解碼，並將輸入送回裝置 |
| [`fisher/phone_vision.py`](fisher/phone_vision.py)、[`fisher/ruins.py`](fisher/ruins.py) | 手機畫面的辨識與探險決策 |
| [`tests/`](tests/) | 去識別化測試素材與離線回歸測試 |

執行 `.\.venv\Scripts\python.exe selfcheck.py` 進行離線回歸。需要重建 Windows 安裝程式時，見 [安裝包建置與驗證](docs/INSTALLER.zh-TW.md)。舊版模擬器操作說明保存在 [模擬器手冊](docs/EMULATOR.zh-TW.md)。

## 貢獻

在 [Issues](https://github.com/Estrella-071/tt-tool/issues) 附上版本、Windows 與 Android 版本、活動、重現步驟和實際結果。若需要附畫面或記錄，請先遮蔽裝置序號、玩家資訊、聊天及個人路徑。

歡迎送出 Pull Request。說明修改的行為與驗證結果，辨識修正可附去識別化的測試畫面與回歸案例。新增介面文字時，請更新 [語系表](fisher/i18n.py) 並確認四種語言。

原始碼採 [GPL-3.0-only](LICENSE)。來源、第三方授權與遊戲畫面權利見 [NOTICE](NOTICE.zh-TW.md)。使用前請確認相關遊戲及服務規則。
