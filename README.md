# Party Hats

Party hats on group nameplates for WoW Classic Era and WoW Forever.

When someone in your party or raid has a nameplate on screen, a hat sits on its left corner. The party leader, or the raid leader in a raid, wears the gold hat. Everyone else cycles through the other hats in the current style. Styles are striped party cones, Christmas hats, or random (one style rolled when a party forms and kept until it ends). Joining the group plays a short confetti burst, and leveling up plays a sparkle. You can turn off your own hat, set the size from 0.2 to 5, and change the rest from the settings panel under Game Menu, Interface, AddOns, Party Hats.

Friendly nameplates must be on, or there is nothing to hang a hat on. Press Shift+V until friendly nameplates are showing. Inside instances, Blizzard blocks addons from changing friendly nameplates, so party hats usually do not appear in dungeons or raids.

Hat textures were created with AI assistance.

## Install

Install the release from CurseForge, or download a [GitHub release](https://github.com/seanluce/PartyHats/releases) once one is published. Unzip it so this folder exists:

- Classic Era: `World of Warcraft/_classic_era_/Interface/AddOns/PartyHats`
- WoW Forever: `World of Warcraft/_forever_/Interface/AddOns/PartyHats`

`PartyHats.toc` must sit directly inside that `PartyHats` folder. Restart the client, or `/reload` if the game was already open, and enable Party Hats in the add-on list. If it is marked out of date, tick Load out of date AddOns. The TOC covers Classic Era 1.15 (`11500`–`11512`) and WoW Forever (`16000`–`16002`).

To try the current source before a release, clone this repository and rename the clone to `PartyHats` in the AddOns folder above. A packaged release replaces `@project-version@` in the TOC with the tag version.

## Slash commands

`/partyhats` and `/ph` are the same command.

| Command | What it does |
| --- | --- |
| `/ph` | Toggle hats on or off. |
| `/ph config` | Open the settings panel. |
| `/ph style party` | Striped party cones. This is the default. |
| `/ph style christmas` | Christmas hats. |
| `/ph style random` | Roll one style when a party forms. |
| `/ph scale 1` | Size from 0.2 to 5. `1` is about the height of the name text. The default is `0.75`. |
| `/ph leader on` | The group leader wears gold. This is the default. `off` gives the leader a normal hat. |
| `/ph effects on` | Confetti when someone joins, and a sparkle on level-up. `off` skips both. |
| `/ph self on` | Show a hat on your own nameplate. `off` hides only yours. |
| `/ph test` | Put a hat on your current target. With leader gold on, that hat is gold. |
| `/ph test levelup` | Play the level-up sparkle on your target. |
| `/ph test join` | Play the join confetti on your target. |
| `/ph help` | Print the command list in chat. |

`cone`, `xmas`, `santa`, and `roll` are accepted as style names. Settings are saved in `PartyHatsDB`.

## Issues

https://github.com/seanluce/PartyHats/issues

## Maintainers

To release, bump the CHANGELOG and run:

```bash
git tag v1.3.1 && git push --tags
```

Use the version you are releasing in place of `v1.3.1`. CurseForge's packager builds and uploads it automatically. The packager replaces `@project-version@` in the TOC with that tag, without the leading `v`.

Source renders live in `art/`. The scripts that turn them into textures live in `tools/`. Neither is included in the packaged add-on.
