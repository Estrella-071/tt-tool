# Main stage automation

[English](FORMATIONS.md) · [繁體中文](FORMATIONS.zh-TW.md) · [日本語](FORMATIONS.ja.md) · [한국어](FORMATIONS.ko.md)

Version 1.1.0 includes **Main stages** in the Windows installer. Open the game’s main stage map or formation screen, select **Main stages**, then choose **Start stages**. From source, run `python qt_fishing.py --formations`.

Chapter 35 includes an alternative guide, with a third formation for 35-60. After a confirmed defeat, the tool tries the next distinct formation; once the available guides have failed, it waits for manual adjustment. Select **i** to compare boards side by side; a red cross marks a confirmed loss. During manual adjustment, select a board or its number to have the tool arrange it, then adjust and start the battle in the game.

![Main stages in English, with chapter coverage, session counters and the i button](images/tt-tool/en-main.png)

tt tool uses the bundled [Critter Formations guide](https://critterformations.com/) to recall the team and drag critters onto its 5×5 board. Four forms and glitter appearances count as the same critter family. Each placement is checked before battle starts. The game’s own auto battle continues until a boss or defeat; tt tool handles the next boss and changes formation when needed.

After a defeat, tt tool tries the current guide only if its critters or grid positions differ from the last verified guide attempt. If the same board has already been tried—even at a different stage—it returns to formation and **waits for manual adjustment without ending the session**. Adjust the team and start battle in the game to continue automatically. A form difference alone does not trigger substitutions or establish why the battle failed.

Temporary recognition uncertainty keeps the session active and waits for confirmed screens. A missed map entry is retried using the currently recognized button. A temporary USB or video-stream interruption reconnects automatically and preserves session counters. Space pauses/resumes tt tool; Esc ends its session. The game’s own auto battle may continue after the tool stops sending input.

Select **i** to open the rounded, square guide board. Muted red cells show a lower recognized form and muted green cells a higher one. Click outside the board to close it. **Formation guide** opens the current chapter on the website. The panel forecasts missing guide stages and displays **Starting stage**, **Current stage**, **Cleared** and **Elapsed**.

![Rounded 5×5 guide popup with muted red and green form comparisons](images/tt-tool/en-formations.png)

**Settings** offers observation without phone input, human-like dragging, continuous progression, and optional attempt/time limits. Human-like dragging uses smooth, small path changes and slightly varied press/release positions.

![Main stage settings in English, including observation, dragging and continuous progression](images/tt-tool/en-formations-settings.png)

*These screenshots use bundled game examples and illustrative session data; they do not report a measured run or guarantee a clear.*
