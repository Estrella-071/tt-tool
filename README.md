# tt tool

[繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

tt tool is a Windows companion for fishing, Ruins Adventure and main stages in Clash of Critters on Android. It previews the phone over USB and recognizes activity screens locally. Phone input begins after you select an activity and start a session.

**[Download the Windows x64 installer](https://github.com/Estrella-071/tt-tool/releases/download/v1.0.6/tt-tool-1.0.6-windows-x64-setup.exe)** · [v1.0.6 release notes and checksums](https://github.com/Estrella-071/tt-tool/releases/tag/v1.0.6)

![tt tool main window in English, with the phone connection area, preview, activity selector and language button](docs/images/tt-tool/en-main.png)

## Install and get started

1. Run the installer on Windows 10 22H2 or Windows 11 (x64) and choose a language. The installer includes Python and Qt. On a first install, you can change the installation folder. The Start menu shortcut is selected by default, and the desktop shortcut is optional. Choose whether to open **tt tool** when setup finishes. On first launch, the app uses the language you selected during setup.
2. Install [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and [FFmpeg](https://ffmpeg.org/download.html#build-windows). Open **Connection tools** from the device menu to select either executable if it is missing, then choose **Check and retry**.
3. Use **USB connection guide** in tt tool or the [manufacturer guide](docs/USB-DEBUGGING.md) to enable USB debugging, connect the phone with a USB data cable and approve the debugging prompt. tt tool connects automatically when exactly one authorized phone is present. If you have several, select one and choose **Connect**.
4. Keep the phone in portrait orientation and bring the appropriate fishing or ruins screen to the foreground. Check that the preview shows the whole screen and choose **Start fishing** or **Start exploring**. With the tt tool window focused, Space starts, pauses or resumes the activity, and Esc ends the session. Use the button at the bottom right to change the interface language.

If you skip both shortcuts, open the **tt tool** shortcut inside the installation folder.

## Choose an activity and adjust settings

- **Fishing** recognizes casting, bites, the yellow timing bar and results. When a screen change is missed, tt tool checks that the action screen is stable before retrying. Choose continuous fishing or set a cast and time limit.
- **Ruins adventure** recognizes progress screens, boss decisions, chests and results. By default, it retreats below a total win chance of **45%**, or **30%** for red treasure. The two thresholds can be adjusted separately. When the screen shows a base chance and teammate bonus, tt tool adds them. If it still cannot confirm a boss decision across several frames, it fights after a short wait.
- **Automatic learning** adjusts positions using confirmed controls. To specify your own region and positions, switch to **Manual setup**, then drag the corners and action points on the preview. The two modes save their settings separately.

![Ruins settings in English, with a sample crop and touch point on the left and sliders for standard and red treasure thresholds on the right](docs/images/tt-tool/en-settings.png)

*The settings screenshot uses a sample preview. Recognition depends on the phone, stream latency and game layout. See the [ADB mobile guide](docs/ADB.md) for details.*

## Main stage automation (source checkout)

This source checkout adds **Main stages**; the linked v1.0.6 installer predates this feature. Run `python qt_fishing.py --formations`, or choose **Main stages** in the app. Open the game's main stage map or formation screen, then choose **Start stages**.

The tool reads the stage number, looks up the bundled [Critter Formations guide](https://critterformations.com/), recalls the existing team, and drags the required critters from the roster onto the guide's 5×5 grid. All four forms map to the same critter family. After confirming the arrangement, it resumes the game's own auto battle. The game progresses automatically until a boss stop or defeat. At a boss stop, the tool reads the stage and arranges its guide formation; after a native auto-battle defeat, it first applies that stage's guide and retries. Manual adjustment is needed only if the guided attempt also fails. At every tenth stage, where the game locks auto battle, the tool starts the boss fight manually and resumes native auto progression when it becomes available again. A guide formation is a reference, and does not guarantee a clear at your team's levels.

The main-stage panel keeps the current chapter’s guide coverage and next missing stage visible. Hover over the forecast to see all missing ranges in that chapter. A missing guide needs no intervention if the game clears that stage automatically.

Select **i** beside the main-stage heading to open a square, rounded 5×5 board with the same sprites and layout as the guide. Cells use a muted red background when your recognized form is lower than the guide and muted green when it is higher. A lower form alone does not establish why a battle failed. Click an empty cell or outside the window to close it; opening or closing it leaves the session unchanged. **Guide source** opens the current chapter on the guide website. The four session counters show **Starting stage**, **Current stage**, **Cleared** and **Elapsed**, with chapter and stage together, such as `27-11`.

**Settings** provides observation without phone input and optional limits on arranged attempts and session time. **Human-like drag** is on by default; turn it off for a repeatable path during diagnostics. After a native auto-battle defeat, the tool tries that stage's guide once. If that guided attempt also fails, it returns to formation and waits for your manual changes while keeping the session active. Adjust the team and start battle in the game; tt tool resumes monitoring and progression with your manual formation once that battle is confirmed. Later boss stops still use the guide formation. Space pauses/resumes the tool; Esc ends its session. Pausing or ending tt tool stops its inputs; any active in-game auto battle continues. The bundled guide works offline; its source revision and attribution are recorded in [the data notes](assets/formations/README.md).

## Updates and maintenance

From the bottom of the window, choose **Maintenance → Check for updates**. From v1.0.5 onward, installed copies can download and verify a new release, then update in place after you confirm.

If your installed app shows v1.1.0, v1.2.0, or v1.3.0, close tt tool and run the v1.0.6 installer once. The app keeps your settings. Use **Open releases** if you need to download the installer manually.

Open the app and data folders or start the uninstaller from **Maintenance**. The uninstall confirmation shows the installation folder. Updates preserve your data, and uninstall keeps it by default. Select **Also delete local tt tool data** to remove it. Windows may display **Unknown publisher** because the installer is unsigned. [Windows installer guide](docs/INSTALLER.md)

## Troubleshooting and local data

- **Phone is missing**. Run `adb devices` and check for the `device` status. If it says `unauthorized`, unlock the phone and authorize USB debugging for this computer. Some phones also need the manufacturer's Windows USB driver.
- **Phone is connected but the preview is blank**. Check that `ffmpeg -version` works, make sure the phone is unlocked and in portrait orientation, then reconnect. Adjust the game region from Settings if the game is cropped or has black borders.
- The installed app stores settings, calibration and diagnostic logs in `%LOCALAPPDATA%\tt-tool\data`. Uninstall keeps this data by default. Frames are processed locally and the app has no automatic uploads. See the [data guide](docs/PRIVACY.md).

## Run from source and develop

Use Windows, Git and Python 3.12 for development. Set up ADB and FFmpeg as above, then run these commands in PowerShell.

```powershell
git clone https://github.com/Estrella-071/tt-tool.git
cd tt-tool
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe qt_fishing.py
```

| Location | What it does |
| --- | --- |
| [`qt_fishing.py`](qt_fishing.py), [`fisher/visual_settings.py`](fisher/visual_settings.py) | Qt window, language selection and visual settings |
| [`fisher/adb.py`](fisher/adb.py) | Captures frames over ADB, decodes them with FFmpeg and dispatches input |
| [`fisher/phone_vision.py`](fisher/phone_vision.py), [`fisher/ruins.py`](fisher/ruins.py) | Mobile screen recognition and ruins decisions |
| [`tests/`](tests/) | Anonymized fixtures and offline regression tests |

Run `.\.venv\Scripts\python.exe selfcheck.py` for offline regression checks. See [building and verifying the installer](docs/INSTALLER.md) to reproduce the Windows installer. The [emulator manual](docs/EMULATOR.md) preserves the legacy workflow.

## Contribute

In an [issue](https://github.com/Estrella-071/tt-tool/issues), include the release, Windows and Android versions, activity, steps to reproduce and what happened. Remove device serial numbers, player details, chats and personal paths from screenshots or logs before sharing them.

Pull requests are welcome. Describe the behavior that changed and how you tested it. For a recognition fix, include an anonymized fixture and a regression case when possible. Update the [translation table](fisher/i18n.py) and check all four languages when adding interface text.

Source code is [GPL-3.0-only](LICENSE). See [NOTICE](NOTICE.md) for attribution, third-party notices and game image rights. Check the applicable game and service rules before using the tool.
