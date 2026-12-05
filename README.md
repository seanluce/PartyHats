# Party Hats

Party hats for party nameplates. When a nameplate belongs to someone in your party (or raid), a small hat sits on the **left corner** of that nameplate, tilted about 30 degrees to the left. It comes off when they leave the group or the nameplate goes away.

The default look is a striped cone with a pom-pom and a thin elastic. Christmas hats (Santa caps, plus a red-and-green elf cone) are included. Each party slot has its own colors so the hats are easy to tell apart.

## Install

1. Copy the `PartyHats` folder into your addons directory. Use whichever `Interface/AddOns` folder your WoW Forever install actually uses:

   - Classic Era: `World of Warcraft/_classic_era_/Interface/AddOns/PartyHats`
   - WoW Forever: `World of Warcraft/_forever_/Interface/AddOns/PartyHats`

   The retail, Wrath, or Cataclysm folders will not load it.

2. Restart the game, or `/reload` if you copied it in while the client was open.
3. Enable **Party Hats** in the add-on list. The folder name stays `PartyHats`. If it shows as out of date, tick **Load out of date AddOns**. The TOC lists Classic Era 1.15.x (`11500`–`11512`) and WoW Forever (`16000`–`16002`).

Friendly nameplates have to be visible or there is nothing to hang a hat on. Press **Shift+V** until friendly nameplates are on, or enable them under Interface options.

Inside instances, Blizzard blocks add-on changes to friendly nameplates. Hats will usually **not** show on party members in dungeons or raids. Enemy nameplates still work, which is enough for `/partyhats test` on a target.

Your own hat only appears if the client is drawing a personal nameplate for you. Some Classic setups never do. Other people's hats are not affected.

## Slash commands

`/partyhats` toggles the addon and prints the current settings. `/ph` is the same command, including every subcommand. `/partyhats help` lists these.

| Command | What it does |
| --- | --- |
| `/partyhats on` / `off` | Turn hats on or off. |
| `/partyhats status` | Print the current settings. |
| `/partyhats scale 0.75` | Hat size. `1` is about the height of the name text. The default, `0.75`, is 25% smaller. Allowed range is 0.2 to 5. |
| `/partyhats style party` | Striped cones: red/gold, teal/white, purple/orange, green/yellow. This is the default. |
| `/partyhats style christmas` | Santa hats: red/white, green/white, red-and-green elf, gold/white. |
| `/partyhats style random` | Pick one registered style when a party forms, and keep it until that party ends. |
| `/partyhats style` | Print the current style. |
| `/partyhats leader on` / `off` | Gold pom and star on the group leader. Default on. |
| `/partyhats effects on` / `off` | Level-up sparkle and join confetti. Default on. |
| `/partyhats self on` / `off` | Hat on your own nameplate. Default on. Off never hats you; everyone else is unchanged. |
| `/partyhats test` | Also hat your current target, so you can try it solo. |
| `/partyhats test levelup` | Play the sparkle on your target. |
| `/partyhats test join` | Play the confetti and the hat drop on your target. |
| `/partyhats config` | Open the AddOns options page. |
| `/partyhats debug` | List every visible nameplate and whether it has a hat, and show a hat texture in the middle of the screen. `/partyhats debug hide` removes that texture. |

The same controls are under **Game Menu → Interface → AddOns → Party Hats** (enable, style, scale, leader mark, effects, own hat, and the test buttons).

`cone`, `xmas`, `santa`, and `roll` are accepted as style names.

Settings are stored in the `PartyHatsDB` saved variable.

## How the hats are chosen

A visible nameplate is a party hat when `UnitInParty` or `UnitInRaid` says so. On current Forever and 1.15.9 clients, `UnitIsUnit` between a nameplate token and `party1` returns nil, so that comparison is only a fallback for older clients. Colors use the party or raid index when the client provides one, and otherwise the nameplate number so the four hats stay distinct. The hat is drawn on `UIParent` at the nameplate's screen position, because the Blizzard plate often clips children and can sit at alpha 0 while the name itself is still visible.

Random mode rolls when you go from not-in-a-group to in-a-group (`GROUP_ROSTER_UPDATE`). Logging in or reloading while already grouped keeps the saved roll, or rolls once if there isn't one. Leaving the group clears it. The roll is one of the styles in the registry below, not a mix of individual hats.

With leader gold on (the default), the party leader — the raid leader, in a raid — wears that style's gold hat. Other players never roll gold. Turning it off gives the leader a normal hat from the rotation. `PARTY_LEADER_CHANGED` and `GROUP_ROSTER_UPDATE` swap the hats immediately. Solo play keeps the normal rotation. `/partyhats test` shows the gold hat on your target.

## Effects

Both effects use WoW animation groups (alpha, scale, translation, and a path for the confetti). They are skipped when effects are off. The test commands play them anyway.

- **Level up.** `UNIT_LEVEL` for a party member, and `PLAYER_LEVEL_UP` for you. The first time someone is seen, their level is only recorded. A later increase sparkles for about 3 seconds and the hat gives a small pulse. Your own sparkle is skipped when self hats are off.
- **Join.** Someone whose guid was not in the previous roster gets a short confetti burst (about 1.7 seconds) and the hat drops onto the nameplate with a bounce. A reload does not celebrate the people who were already in the group. Joins in the first couple of seconds after a load or a zone are treated as "already here" so the whole party does not explode in confetti.

## Adding a style

Styles live in the `STYLES` table at the top of `PartyHats/PartyHats.lua`. A new style is a label plus one or more texture paths. Random mode iterates that table, so you do not register it anywhere else. Textures are not listed in the TOC; WoW loads them by path.

```lua
frost = {
    label = "Frost",
    hats = {
        MEDIA .. "frost_ice",
        MEDIA .. "frost_silver",
    },
},
```

Drop `frost_ice.tga` and `frost_silver.tga` in `PartyHats/media/`. Optional `leader` is the texture the group leader wears when leader gold is on; leave it out and the leader uses the normal rotation. Power-of-two size, 32-bit TGA with straight alpha (128×128 matches the included hats).

The painted party and Christmas hats are keyed from the sheets in `tools/`:

```bash
python3 tools/key_party_hats.py
python3 tools/key_xmas_hats.py
```

`python3 tools/generate_hats.py` only refreshes the sparkle and confetti. All of that needs [Pillow](https://python-pillow.org/). The game itself does not.

## What the addon will not touch

Nameplate frames are protected. Party Hats never calls `SetPoint`, `SetScale`, `Show`, or `Hide` on Blizzard's plate. It parents its own frame and, when it can, anchors that frame to the health bar or the name text. Plates that report `IsForbidden()` are ignored. On the Forever client, secret unit values are checked before they are compared, and a secret result simply skips that hat instead of throwing.

## Layout

```
PartyHats/
  PartyHats.toc
  PartyHats.lua
  media/
    party_*.tga
    xmas_*.tga
    leader_overlay.tga
    sparkle.tga
    confetti.tga
tools/generate_hats.py
PartyHats.zip
```

`PartyHats.zip` is the same addon folder, packed so the top level inside the zip is `PartyHats/`.
