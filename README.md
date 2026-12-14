# Party Hats

Party hats on group nameplates for WoW Classic Era and WoW Forever.

When someone in your party or raid has a nameplate on screen, a hat sits on its left corner. The party leader, or the raid leader in a raid, wears the gold hat. Everyone else cycles through the other hats in the current style. Styles are striped party cones, Santa caps, kitty beanies, pirate tricorns, or random (one style rolled when a party forms and kept until it ends). Every style sits on the same spot at the same slider values. Joining the group plays a short confetti burst, and leveling up plays a sparkle. You can set the size from 0.2 to 5. The default is 4, about four times the name text. Turn the hats by up to 90 degrees, clockwise or counterclockwise, around a point on the bottom of the brim, one-third of the brim width in from the right. Positive rotation is clockwise (the tip swings to the right). Zero is the normal look, which already includes a 5 degree counterclockwise turn. Horizontal and vertical position are screen pixels from that normal spot: positive is right and up, and they do not change when the hat size changes. Change the rest from the settings panel under Game Menu, Interface, AddOns, Party Hats. `/ph` opens that panel.

Friendly nameplates must be on, or there is nothing to hang a hat on. Press Shift+V until friendly nameplates are showing. Inside instances, Blizzard blocks addons from changing friendly nameplates, so party hats usually do not appear in dungeons or raids.

## Nameplate add-ons

Plater, Platynator, and Threat Plates are optional. When one is installed, Party Hats hangs its hat on that addon's health bar: Plater (`plate.unitFrame.healthBar`), Platynator (the health widget on Platynator's plate), or Threat Plates (`plate.TPFrame.visual.Healthbar`). The installed add-on is used first. `/ph debug` prints the anchor it chose (`Plater`, `Platynator`, `Threat Plates`, `Blizzard`, or `nameplate`).

If Blizzard's nameplate is hidden and none of those bars is on the plate yet, the hat uses the nameplate's top-left corner until the add-on's own bar appears.

Hat textures were created with AI assistance.

## Install

Install from [CurseForge](https://www.curseforge.com/wow/addons/party-hats), or download the zip from [GitHub Releases](https://github.com/seanluce/PartyHats/releases) and unzip it so `PartyHats` is directly inside `Interface/AddOns`:

- Classic Era: `World of Warcraft/_classic_era_/Interface/AddOns/PartyHats`
- WoW Forever: `World of Warcraft/_forever_/Interface/AddOns/PartyHats`

`PartyHats.toc` must sit directly inside that folder. Restart the client, or `/reload`, and enable Party Hats. If it is marked out of date, tick Load out of date AddOns.

To try the current source before a release, clone this repository and rename the clone to `PartyHats` in the AddOns folder above.

## Slash commands

`/partyhats` and `/ph` are the same command.

| Command | What it does |
| --- | --- |
| `/ph` | Open the options panel. `/ph help` prints the command list. |
| `/ph toggle` | Turn hats on or off. |
| `/ph status` | Print the current settings. |
| `/ph config` | Open the settings panel. |
| `/ph style party` | Striped party cones. This is the default. |
| `/ph style santa` | Santa caps. Party members cycle red, green, and striped. The leader wears gold when leader gold is on. |
| `/ph style kitty` | Dark beanies. Party members wear purple or teal ears. The leader wears gold ears when leader gold is on. |
| `/ph style pirate` | Tricorns. Party members wear a red or teal plume. The leader wears the captain's hat when leader gold is on. |
| `/ph style random` | Roll one style when a party forms. |
| `/ph scale 1` | Hat size from 0.2 to 5. `1` is about the height of the name text. The default is `4`. `/ph size` is the same command. |
| `/ph rotate 15` | Extra clockwise turn, from -90 to 90, around the right side of the brim. `0` is the normal look. `/ph rotate reset` clears it. |
| `/ph x 10` | Slide the hat right by 10 screen pixels. Range is -100 to 100. Negative is left. |
| `/ph y 8` | Slide the hat up by 8 screen pixels. Range is -50 to 100. Negative is down. |
| `/ph pos reset` | Put the hat back on its normal spot. `/ph position reset` is the same command. |
| `/ph leader on` | The group leader wears gold. This is the default. `off` gives the leader a normal hat. |
| `/ph effects on` | Confetti when someone joins, and a sparkle on level-up. `off` skips both. |
| `/ph test` | Put a hat on your current target. With leader gold on, that hat is gold. |
| `/ph test levelup` | Play the level-up sparkle on your target. |
| `/ph test join` | Play the join confetti on your target. |
| `/ph help` | Print the command list in chat. |

`cone`, `santa`, `cat`, and `roll` are accepted as style names. Settings are saved in `PartyHatsDB`.

`/ph debug` is a debug command. It lists visible nameplates and shows a texture test in the middle of the screen. `/ph debug hide` clears that test. It is not part of the settings panel.

## Issues

https://github.com/seanluce/PartyHats/issues

## Maintainers

To release, push a tag named `v1.3.4` (use the version you are releasing). GitHub Actions packages the addon and publishes the GitHub release. It also uploads to CurseForge when the `CF_API_KEY` repository secret is set. The CurseForge project id is `## X-Curse-Project-ID` in `PartyHats.toc`.

```bash
git tag v1.3.4
git push origin v1.3.4
```

The packager replaces `@project-version@` in the TOC with the tag name.

Source renders live in `art/`. The scripts that turn them into textures live in `tools/`. Neither is included in the packaged add-on.
