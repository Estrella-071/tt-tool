# Formation data and artwork

The offline guide is derived from [Critter Formations](https://critterformations.com/)
and the public [clash-critters-formations repository](https://github.com/qaz6209031/clash-critters-formations),
revision `219b8bedc8f99d42e694a7113023d3ce1754211c` (November 27, 2026).
`guide.json` records the source revision, original Discord message links and
observed player levels. The snapshot contains 5,576 explicitly covered main
stages. Missing stages remain missing. An observed level is not a promised
minimum level or a guarantee that the formation wins on another account.

Rows are numbered from zero, front to rear (top to bottom); columns run from
zero, left to right. Only records selected for the website and meeting the
website's publication date rules are included. Explicit `website_stage_numbers`
take precedence over caption ranges, including nonconsecutive subsets. Source
review notes and deliberately empty cells are preserved.

The catalog maps 242 named forms into 66 Tatari families. Every available
evolution maps to its original family; families with only two or three forms
are retained as published. Glitter artwork maps to the same family. The PNGs
retain their original alpha channels. Normal artwork was sourced by the guide
from [the Clash of Critters Wiki](https://clashofcritters.wiki.gg/wiki/Tatari);
Glitter artwork and the family catalog came from
[Jeremy Canlas's horde planner](https://jeremycanlas.github.io/clash-of-critters-horde-planner/).

The five `ui/element_*.png` templates are cropped from the anonymous in-game
roster fixture `tests/assets/formations/clear.jpg`. They identify a card's own
element before matching its forms; ambiguous icons retain the full search.

The `ui/rizzler-*.png` references represent Rizzler's paper-bag and goggles
costumes as the same Tatari. Their source artwork is shown on
[TataDex](https://tatadex.org/zh-hant/tatari/rizzler/). The
`ui/rizzler_roster.png` template is cropped from an in-game roster card.

The upstream formations repository has no LICENSE file at this revision.
Guide data, source submissions and game artwork retain their respective
owners' rights; they are not relicensed under tt tool's GPL license. Clash of
Critters and its characters belong to their respective owners. These are
unofficial fan reference materials, not an affiliation with or endorsement by
Farlight.

`taptap-35.json` contains second-attempt chapter 35 formations transcribed from
the images and stage ranges in [this TapTap discussion](https://www.taptap.cn/moment/864173810570495864),
shared by commenter D. The screenshots show the next stage after the submitted
win; the stage ranges come from the comment captions. The alternate board is
tried only after the primary guide has already failed and the tool has verified
the stage, and a further failure waits for manual adjustment. The photographs
are not bundled. Source contributions retain their respective owners' rights.

The `third_formations` entry for 35-60 records the user's successful manual
formation, reconstructed from the retained next-stage preparation screen. Its
level is an observation, not a guaranteed minimum. It is tried after both
other formations have failed for that stage.

To rebuild the snapshot from the same source data, run:

```powershell
python tools/import_formations.py --revision 219b8bedc8f99d42e694a7113023d3ce1754211c
```

The importer downloads only JSON and PNG data over HTTPS, verifies every PNG
against its Git blob hash, and rejects duplicate stages or repeated families.
It does not execute upstream code. Refreshing to a new revision requires
reviewing changes to the upstream selection and publication rules.
