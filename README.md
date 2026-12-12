# tt tool

[繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

tt tool is a Windows companion for fishing, Ruins Adventure and main stages in Clash of Critters on Android. It previews the phone over USB and recognizes activity screens locally. Phone input begins after you select an activity and start a session.

**[Download the Windows x64 installer](https://github.com/Estrella-071/tt-tool/releases/download/v1.1.3/tt-tool-1.1.3-windows-x64-setup.exe)** · [v1.1.3 release notes and checksums](https://github.com/Estrella-071/tt-tool/releases/tag/v1.1.3)

![Main stages in English, with chapter coverage, session counters and the i button](docs/images/tt-tool/en-main.png)

## Install and get started

1. Run the installer on Windows 10 22H2 or Windows 11 (x64) and choose a language. The installer includes Python and Qt. On a first install, you can change the installation folder. The Start menu shortcut is selected by default, and the desktop shortcut is optional. Choose whether to open **tt tool** when setup finishes. On first launch, the app uses the language you selected during setup.
2. Install [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and [FFmpeg](https://ffmpeg.org/download.html#build-windows). Open **Connection tools** from the device menu to select either executable if it is missing, then choose **Check and retry**.
3. Use **USB connection guide** in tt tool or the [manufacturer guide](docs/USB-DEBUGGING.md) to enable USB debugging, connect the phone with a USB data cable and approve the debugging prompt. tt tool connects automatically when exactly one authorized phone is present. If you have several, select one and choose **Connect**.
4. Keep the phone in portrait orientation and open the fishing, ruins or main stage screen in the game. Check that the preview shows the whole screen, select the matching activity and choose its Start button. With the tt tool window focused, Space starts, pauses or resumes the activity, and Esc ends the session. Use the button at the bottom right to change the interface language.

If you skip both shortcuts, open the **tt tool** shortcut inside the installation folder.

## Choose an activity and adjust settings

- **Fishing** recognizes casting, bites, the yellow timing bar and results. When a screen change is missed, tt tool checks that the action screen is stable before retrying. Choose continuous fishing or set a cast and time limit.
- **Ruins adventure** recognizes progress screens, boss decisions, chests and results. By default, it retreats below a total win chance of **45%**, or **30%** for red treasure. The two thresholds can be adjusted separately. When the screen shows a base chance and teammate bonus, tt tool adds them. If it still cannot confirm a boss decision across several frames, it fights after a short wait.
- **Automatic learning** adjusts positions using confirmed controls. To specify your own region and positions, switch to **Manual setup**, then drag the corners and action points on the preview. The two modes save their settings separately.

![Ruins settings in English with separate standard and red-treasure thresholds](docs/images/tt-tool/en-settings.png)

*The settings screenshot uses a sample preview. Recognition depends on the phone, stream latency and game layout. See the [ADB mobile guide](docs/ADB.md) for details.*


Fishing settings include **Auto-claim better rods**, which is off by default. When enabled, the tool handles supported rod reward screens. Fishing statistics include rods used, and timing adapts to confirmed phone touch acknowledgements. Local emulator ADB endpoints are discovered when available.

## Main stage automation

Version 1.1.3 includes **Main stages** in the Windows installer. Open the game’s main stage map or formation screen, select **Main stages**, then choose **Start stages**. From source, run `python qt_fishing.py --formations`.

Chapter 35 includes an alternative guide, with a third formation for 35-60. After a confirmed defeat, the tool tries the next distinct formation; once the available guides have failed, it waits for manual adjustment. Select **i** to compare boards side by side; a red cross marks a confirmed loss. During manual adjustment, select a board or its number to have the tool arrange it, then adjust and start the battle in the game.

tt tool uses the bundled [Critter Formations guide](https://critterformations.com/) to recall the team and drag critters onto its 5×5 board. Four forms and glitter appearances count as the same critter family. Each placement is checked before battle starts. The game’s own auto battle continues until a boss or defeat; tt tool handles the next boss and changes formation when needed.

After a defeat, tt tool tries the current guide only if its critters or grid positions differ from the last verified guide attempt. If the same board has already been tried—even at a different stage—it returns to formation and **waits for manual adjustment without ending the session**. Adjust the team and start battle in the game to continue automatically. A form difference alone does not trigger substitutions or establish why the battle failed.

Select **i** to open the rounded, square guide board. Muted red cells show a lower recognized form and muted green cells a higher one. Click outside the board to close it. **Formation guide** opens the current chapter on the website. The panel forecasts missing guide stages and displays **Starting stage**, **Current stage**, **Cleared** and **Elapsed**.

**Settings** offers observation without phone input, human-like dragging, continuous progression, and optional attempt/time limits. Human-like dragging uses smooth, small path changes and slightly varied press/release positions.

Temporary recognition uncertainty keeps the session active and waits for confirmed screens. A missed map entry is retried using the currently recognized button. A temporary USB or video-stream interruption reconnects automatically and preserves session counters. Space pauses/resumes tt tool; Esc ends its session. The game’s own auto battle may continue after the tool stops sending input.

[Main-stage instructions and recovery behavior](docs/FORMATIONS.md)

![Rounded 5×5 guide popup with muted red and green form comparisons](docs/images/tt-tool/en-formations.png)

*These screenshots use bundled game examples and illustrative session data; they do not report a measured run or guarantee a clear.*

## Updates and maintenance

From the bottom of the window, choose **Maintenance → Check for updates**. From v1.0.5 onward, installed copies can download and verify a new release, then update in place after you confirm.

For an early build that uses the former numbering v1.1.0, v1.2.0 or v1.3.0 and has no Main stages tab, close tt tool and install the current 1.1.3 package once. Settings are preserved. The current 1.1.3 release already includes Main stages and needs no such migration.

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
