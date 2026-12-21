# tt tool

[English](README.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

tt tool 是 Windows 上的 Android 手機活動助手，支援《塔塔冒險隊》（Clash of Critters）的釣魚、遺跡探險與主線推關。透過 USB 連線預覽手機畫面，辨識在電腦上執行。選擇活動並按下開始後才會操作手機。

**[下載 Windows x64 安裝程式](https://github.com/Estrella-071/tt-tool/releases/download/v1.1.4/tt-tool-1.1.4-windows-x64-setup.exe)** · [v1.1.4 版本資訊與檔案校驗](https://github.com/Estrella-071/tt-tool/releases/tag/v1.1.4)

![繁體中文主線推關面板，包含章節攻略完整度、工作階段統計與 i 按鈕](docs/images/tt-tool/zh_TW-main.png)

## 安裝與開始使用

1. 在 Windows 10 22H2 或 Windows 11（x64）開啟安裝程式並選擇語言。安裝程式已包含 Python 與 Qt。首次安裝可調整安裝資料夾，開始選單捷徑預設勾選，桌面捷徑可自行選用。完成安裝時可選擇是否開啟 **tt tool**。工具首次開啟時會沿用安裝語言。
2. 安裝 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) 和 [FFmpeg](https://ffmpeg.org/download.html#build-windows)。若工具找不到其中一個執行檔，從裝置選單開啟 **連線工具**，指定檔案後選擇 **檢查並重試**。
3. 從程式中的 **USB 連線教學** 或 [各品牌指南](docs/USB-DEBUGGING.zh-TW.md) 查詢如何開啟 USB 偵錯，以支援資料傳輸的 USB 線連接電腦，並在手機上允許偵錯。工具會自動連線至唯一已授權的手機。有多台時，選好裝置後按 **連線手機**。
4. 將遊戲維持直向並切到前景，進入對應的釣魚、遺跡探險或主線畫面。確認預覽完整，在工具選擇相同活動並按開始。工具視窗中，空白鍵可開始、暫停及繼續，Esc 可結束。從右下方切換介面語言。

若未選擇任何外部捷徑，可從安裝資料夾內的 **tt tool** 捷徑啟動。

## 選擇活動與調整設定

- **釣魚**辨識下鉤、上鉤、黃條與結算畫面。畫面未如預期切換時，會重新確認可操作的狀態後再試。可選擇持續釣魚，或設定下鉤次數與時間上限。
- **遺跡探險**辨識前進、首領決策、寶箱與結算。預設總勝率低於 **45%** 時撤離，紅色寶藏則採 **30%**，兩種門檻可各自調整。畫面顯示基礎勝率與隊友加成時，會相加算出總勝率。多張畫面仍無法確認首領決策時，工具會在短暫等待後戰鬥。
- **自動學習**使用確認過的控件調整位置。需要指定範圍或位置時，切換至 **手動設定**，拖曳預覽上的角點與操作點。兩種設定分開儲存。

![繁體中文遺跡設定，分別設定一般與紅色寶藏勝率門檻](docs/images/tt-tool/zh_TW-settings.png)

*設定畫面使用示意預覽。實際辨識會受手機、串流延遲及遊戲版面變化影響。詳細行為見 [ADB 手機模式](docs/ADB.zh-TW.md)。*


釣魚設定新增 **自動領取高級魚竿**，預設關閉；開啟後會處理支援的魚竿獎勵畫面。釣魚統計顯示消耗魚竿，時機也會依手機確認觸控的回應調整。工具會在可用時搜尋本機模擬器的 ADB 連線。

## 主線自動推關

1.1.4 的 Windows 安裝版已包含 **主線推關**。將遊戲切到主線地圖或佈陣畫面，在工具選擇 **主線推關**，再按 **開始推關**。從原始碼執行時可用 `python qt_fishing.py --formations`。

第 35 章提供另一套攻略，35-60 另有第三套。確認目前攻略戰敗後，工具會依序嘗試不同陣型；所有可用攻略都失敗時則等待手動調整。點 **i** 可並排查看各套陣型，紅色叉號表示該套已確認戰敗。等待手動調整時，點選宮格或數字可讓工具排成該套；排好後由你調整並在遊戲中開戰。

工具依隨附的 [Critter Formations 攻略](https://critterformations.com/zh-hant/)一鍵撤回塔塔，再從角色欄拖至 5×5 宮格，確認每個落點後開戰。四種型態與閃光外觀都視為同一隻塔塔。遊戲內自動戰鬥會持續推進，直到首領關或戰敗，再由工具進入首領關或按需要換陣。

戰敗時，只有本關攻略的塔塔種類或格位與上次已驗證、已開戰的攻略不同，才會自動套用新攻略重試。若相同陣型已試過，即使關卡編號不同，也會返回佈陣並 **等待手動調整，任務不結束**。調整後在遊戲中開始戰鬥，工具便會自動接續。型態差異本身不會觸發自動換角，也不能單憑型態較低判定戰敗原因。

點主線標題旁的 **i** 可開啟圓角、正方形的攻略宮格。持有型態較低顯示低飽和紅底，較高顯示綠底；點視窗外可關閉。**攻略來源** 直接開啟網站的目前章節。主面板會預告本章缺少攻略的關卡，並顯示 **開始章節、目前章節、通關數、運行時間**。

**設定** 可選擇只觀察、不操作手機、仿手動拖曳、持續推關，或設定佈陣後挑戰次數與時間上限。仿手動拖曳會平滑地微幅調整軌跡，並稍微變化按下與放開位置。

暫時無法確認畫面或戰鬥結果時，工具保持任務啟動，等待辨識恢復；主線地圖入口漏點時會依目前辨識到的按鈕重試。USB 或影像串流短暫中斷時會自動重連並保留統計。Space 暫停／繼續工具，Esc 結束工作階段；停止工具輸入後，遊戲本身的自動戰鬥仍可能繼續。

[主線推關操作與恢復流程](docs/FORMATIONS.zh-TW.md)

![圓角 5×5 攻略宮格，以低飽和紅綠底比較持有型態](docs/images/tt-tool/zh_TW-formations.png)

*截圖使用隨附遊戲範例與示例統計，不代表實測成績，也不保證攻略必定通關。*

## 更新與維護

從視窗底部選擇 **工具維護 → 檢查更新**。安裝版從 v1.0.5 起可在程式內下載並校驗新版本，經你確認後更新原安裝位置。

若使用重新編號前的早期版本，顯示舊版號 v1.1.0、v1.2.0 或 v1.3.0，且沒有主線推關頁簽，請先關閉工具，再執行目前的 1.1.4 安裝程式一次。設定會保留；目前這次 1.1.4 已含主線推關，不需要這項移轉。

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
