-- PartyHats: a party cone, Santa cap, kitty beanie, or pirate tricorn
-- on each party nameplate.
--
-- The Blizzard plate is never resized, restacked, or shown/hidden. This addon
-- only parents its own frame to the plate and reads a few child widgets to
-- find the left edge. Forbidden plates (friendly nameplates inside instances)
-- are skipped.

local ADDON = "PartyHats"
local DISPLAY_NAME = "Party Hats"
local MEDIA = "Interface\\AddOns\\PartyHats\\media\\"

-- Scale 1 draws the hat about as tall as the name text. The saved default is
-- 4. VISIBLE is the opaque fraction of hat_*.tga (tools/generate_hats.py).
-- BOTTOM_INSET tucks the transparent footer so the brim sits on the nameplate
-- corner. TILT_NUDGE shifts that corner right to match the painted tilt.
local VISIBLE = 0.90
local BOTTOM_INSET = 0.08
local TILT_NUDGE = 0.12

-- Tuned in game and folded into the anchor. Slider 0 is this pose: -5°
-- (counterclockwise), 5px left, and 3px down from the old corner. X and Y are
-- screen pixels and are not multiplied by hat size, so the bake is those
-- exact pixels on every anchor.
local BAKED_ROTATION = -5
local BAKED_OFFSET_X = -5
local BAKED_OFFSET_Y = -3
local ANCHOR_VERSION = 2
local OLD_DEFAULT_SCALE = 0.75

-- Clockwise degrees added on top of the baked turn and the painted tilt.
-- Slider 0 is the tuned look. Positive turns the tip to the right.
local ROTATION_MIN = -90
local ROTATION_MAX = 90

-- Extra screen pixels on top of the baked nudge. Positive X is right,
-- positive Y is up. They do not grow when the hat size changes.
local OFFSET_X_MIN, OFFSET_X_MAX = -100, 100
local OFFSET_Y_MIN, OFFSET_Y_MAX = -50, 100

-- Hat TGAs are 512 square. The painted 128 art sits inside so the brim pivot
-- is the canvas center. A ±90° turn stays in the transparent margin.
local TEX_SRC = 128
local TEX_PAD = 512

-- Offsets below were measured at hat size 4 and the 14px name fallback.
-- They scale with the current hat size so the styles still share a spot.
local FIT_REF_SIZE = (14 / VISIBLE) * 4

-- One row per style, measured from the texture alpha (y grows downward).
-- Party is the reference Sean tuned, so its row is identity and slider 0
-- stays that cone. offsetX and offsetY are screen pixels at hat size 4
-- with a 14px name (positive X right, positive Y up). They grow with the
-- current hat size. They line the base center up with the party brim and
-- sit the lowest opaque pixel there on the same spot as that brim.
-- scale is the visual size. Kitty is scaled so the whole cap, ears
-- included, is about as tall as the cone (about 59px at hat size 4).
-- Pirate and the Santa caps use 1.15 so a wide hat stays head-sized.
-- rotation is clockwise degrees added at slider 0. It is 0 when the hat is
-- drawn upright. The Santa cap's body leans 8° further than the cone's
-- axis, so that style gets +8. The pivot is on the base, one-third of the
-- base width in from the right. The kitty pivot is the center of the hem.
local STYLE_FIT = {
    party = {
        offsetX = 0, offsetY = 0, scale = 1, rotation = 0, pivotX = 80, pivotY = 114,
    },
    christmas = {
        offsetX = -7.16, offsetY = -3.20, scale = 1.15, rotation = 8, pivotX = 93, pivotY = 109,
    },
    kitty = {
        offsetX = 0.08, offsetY = 1.83, scale = 1.21, rotation = 0, pivotX = 64, pivotY = 122,
    },
    pirate = {
        offsetX = 1.43, offsetY = 1.45, scale = 1.15, rotation = 0, pivotX = 80, pivotY = 122,
    },
}

local function PivotPixel(kind)
    local fit = STYLE_FIT[kind] or STYLE_FIT.party
    return fit.pivotX, fit.pivotY
end

local function ArtPaste(kind)
    local x, y = PivotPixel(kind)
    return (TEX_PAD * 0.5) - x, (TEX_PAD * 0.5) - y
end

-- Styles are a registry. Add a key, point it at textures in media/, and
-- /partyhats style random will pick it up. "random" is a mode, not an entry.
local STYLES = {
    party = {
        label = "Party",
        hats = {
            MEDIA .. "party_red_gold.tga",
            MEDIA .. "party_teal_white.tga",
            MEDIA .. "party_purple_orange.tga",
            MEDIA .. "party_green_yellow.tga",
        },
        leader = MEDIA .. "party_gold.tga",
    },
    christmas = {
        label = "Santa",
        -- Gold is the leader cap only. Everyone else cycles red, green, striped.
        hats = {
            MEDIA .. "xmas_red_white.tga",
            MEDIA .. "xmas_green_white.tga",
            MEDIA .. "xmas_elf.tga",
        },
        leader = MEDIA .. "xmas_gold_white.tga",
    },
    kitty = {
        label = "Kitty",
        -- Purple and teal ears cycle across the group. Gold is the leader only.
        hats = {
            MEDIA .. "kitty_purple.tga",
            MEDIA .. "kitty_teal.tga",
        },
        leader = MEDIA .. "kitty_gold.tga",
    },
    pirate = {
        label = "Pirate",
        -- Red and teal plumes cycle across the group. The captain is the leader only.
        hats = {
            MEDIA .. "pirate_red.tga",
            MEDIA .. "pirate_teal.tga",
        },
        leader = MEDIA .. "pirate_gold.tga",
    },
}

local LEADER_TEXTURE = MEDIA .. "leader_overlay.tga"
local SPARKLE_TEXTURE = MEDIA .. "sparkle.tga"
local CONFETTI_TEXTURE = MEDIA .. "confetti.tga"

local SPARK_OFFSETS = {
    { -0.46, 0.22 },
    { 0.40, 0.26 },
    { 0.02, 0.52 },
    { -0.30, -0.02 },
    { 0.34, -0.08 },
}

local CONFETTI_COLORS = {
    { 0.90, 0.18, 0.16 },
    { 0.98, 0.78, 0.22 },
    { 0.18, 0.76, 0.72 },
    { 0.98, 0.98, 0.98 },
    { 0.62, 0.32, 0.84 },
    { 0.28, 0.76, 0.26 },
    { 0.98, 0.50, 0.14 },
    { 0.96, 0.84, 0.46 },
}

local STYLE_ALIASES = {
    party = "party",
    cone = "party",
    striped = "party",
    default = "party",
    christmas = "christmas",
    xmas = "christmas",
    santa = "christmas",
    kitty = "kitty",
    cat = "kitty",
    pirate = "pirate",
    random = "random",
    roll = "random",
}

local DEFAULTS = {
    enabled = true,
    scale = 4,
    testMode = false,
    style = "party",
    showLeader = true,
    effects = true,
    rotation = 0,
    offsetX = 0,
    offsetY = 0,
}

local db
local ready = false
local seeded = false
local rosterReady = false
local wasInGroup = false
local suppressUntil = math.huge
local roster = {}
local pendingJoin = {}
local levels = {}
local sparkleLock = {}
local forceHat = {}
local hatsByPlate = {}
local tokenToPlate = {}
local tokenByPlate = {}
local guidToPlate = {}
local removeSerial = {}
local pool = {}
local RefreshOptions
local optionsPanel
local optionsCategoryID
local textureTest
local EachVisiblePlate
local TestEffect
local HatIsShown

local function Print(msg)
    if DEFAULT_CHAT_FRAME then
        DEFAULT_CHAT_FRAME:AddMessage("|cff7ec8ff" .. DISPLAY_NAME .. "|r: " .. msg)
    end
end

local function Secret(value)
    if type(issecretvalue) ~= "function" then
        return false
    end
    local ok, hidden = pcall(issecretvalue, value)
    if not ok then
        return true
    end
    return hidden and true or false
end

local function Trim(text)
    if strtrim then
        return strtrim(text)
    end
    return (text:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function Clamp(value, lo, hi)
    if value < lo then
        return lo
    end
    if value > hi then
        return hi
    end
    return value
end

local function FormatNumber(value)
    return string.format("%.2f", value)
end

local function FormatDegrees(value)
    return string.format("%d°", math.floor((value or 0) + 0.5))
end

local function Snap(value, step)
    return math.floor(value / step + 0.5) * step
end

local function After(delay, fn)
    if C_Timer and C_Timer.After then
        C_Timer.After(delay, fn)
        return
    end
    local ticker = CreateFrame("Frame")
    local elapsed = 0
    ticker:SetScript("OnUpdate", function(self, dt)
        elapsed = elapsed + dt
        if elapsed >= delay then
            self:SetScript("OnUpdate", nil)
            fn()
        end
    end)
end

local function Seed()
    if seeded then
        return
    end
    seeded = true
    local now = (GetTime and GetTime() or 0) * 100000
    math.randomseed(math.floor(now) % 2147483646 + 1)
    math.random()
    math.random()
end

local function StyleKeys()
    local keys = {}
    for key in pairs(STYLES) do
        keys[#keys + 1] = key
    end
    table.sort(keys)
    return keys
end

local function RollStyle()
    Seed()
    local keys = StyleKeys()
    if #keys == 0 then
        return "party"
    end
    return keys[math.random(#keys)]
end

local function ResolvedStyle()
    if db.style == "random" then
        if db.rolledStyle and STYLES[db.rolledStyle] then
            return db.rolledStyle
        end
        return "party"
    end
    if STYLES[db.style] then
        return db.style
    end
    return "party"
end

local function Exists(unit)
    if not unit or not UnitExists then
        return false
    end
    local ok, result = pcall(UnitExists, unit)
    if not ok or Secret(result) then
        return false
    end
    return result and true or false
end

local function SafeIsUnit(a, b)
    if not a or not b or not UnitIsUnit then
        return false
    end
    local ok, result = pcall(UnitIsUnit, a, b)
    if not ok or Secret(result) then
        return false
    end
    return result and true or false
end

local function PlainGUID(unit)
    if not UnitGUID or not Exists(unit) then
        return nil
    end
    local ok, guid = pcall(UnitGUID, unit)
    if not ok or Secret(guid) or type(guid) ~= "string" then
        return nil
    end
    return guid
end

local function PlayerInGroup()
    if IsInGroup then
        local ok, result = pcall(IsInGroup)
        if ok and not Secret(result) then
            return result and true or false
        end
    end
    if GetNumGroupMembers then
        local ok, count = pcall(GetNumGroupMembers)
        if ok and type(count) == "number" and not Secret(count) then
            return count > 0
        end
    end
    return Exists("party1") or Exists("raid1")
end

local function InRaid()
    if IsInRaid then
        local ok, result = pcall(IsInRaid)
        if ok and not Secret(result) then
            return result and true or false
        end
    end
    return Exists("raid1")
end

-- Party slots 1-4, otherwise the raid index. Nil for units that are not members.
local function PartySlot(unit)
    for i = 1, 4 do
        local party = "party" .. i
        if Exists(party) and SafeIsUnit(unit, party) then
            return i
        end
    end
    if not InRaid() then
        return nil
    end
    local count = 40
    if GetNumGroupMembers then
        local ok, n = pcall(GetNumGroupMembers)
        if ok and type(n) == "number" and not Secret(n) and n > 0 and n <= 40 then
            count = n
        end
    end
    for i = 1, count do
        local raid = "raid" .. i
        if Exists(raid) and SafeIsUnit(unit, raid) then
            return i
        end
    end
    return nil
end

-- UnitIsUnit(nameplate, "party1") returns nil on Forever / modern 1.15.9+.
-- The client allows UnitInParty and UnitInRaid on a nameplate token, and it
-- allows UnitIsUnit only when one side is player, target, or similar.
local function PlainCall(fn, ...)
    if type(fn) ~= "function" then
        return nil, "missing"
    end
    local ok, result = pcall(fn, ...)
    if not ok then
        return nil, "error"
    end
    if Secret(result) then
        return nil, "secret"
    end
    return result, nil
end

local function PlainBool(fn, ...)
    local result, why = PlainCall(fn, ...)
    if why then
        return nil
    end
    return result and true or false
end

local function PlainNumber(fn, ...)
    local result, why = PlainCall(fn, ...)
    if why or type(result) ~= "number" then
        return nil
    end
    return result
end

local function ExistsState(unit)
    if not unit or not UnitExists then
        return nil
    end
    local result, why = PlainCall(UnitExists, unit)
    if why then
        return nil
    end
    return result and true or false
end

local function GroupIndexFromGUID(unit)
    local guid = PlainGUID(unit)
    if not guid then
        return nil
    end
    for i = 1, 4 do
        if guid == PlainGUID("party" .. i) then
            return i
        end
    end
    if InRaid() then
        for i = 1, 40 do
            if guid == PlainGUID("raid" .. i) then
                return i
            end
        end
    end
    return nil
end

local function InGroupUnit(unit)
    if PlainBool(UnitInParty, unit) then
        return true
    end
    local raidIndex = PlainNumber(UnitInRaid, unit)
    if raidIndex and raidIndex > 0 then
        return true
    end
    -- Older clients still answer UnitIsUnit(nameplate, "party1").
    if PartySlot(unit) then
        return true
    end
    -- Open world, where names and GUIDs are plain, can match the roster directly.
    if GroupIndexFromGUID(unit) then
        return true
    end
    local guid = PlainGUID(unit)
    if guid and roster[guid] then
        local mine = PlainGUID("player")
        if not mine or guid ~= mine then
            return true
        end
    end
    return false
end

-- The player is never decorated. WoW Forever has no personal nameplate, and
-- the old self-hat option was removed.
local function IsPlayerUnit(unit)
    if unit == "player" or SafeIsUnit(unit, "player") then
        return true
    end
    local guid = PlainGUID(unit)
    local mine = PlainGUID("player")
    return guid and mine and guid == mine or false
end

local function GroupIndex(unit)
    local slot = PartySlot(unit)
    if slot then
        return slot
    end
    local raidIndex = PlainNumber(UnitInRaid, unit)
    if raidIndex and raidIndex > 0 then
        return raidIndex
    end
    local byGuid = GroupIndexFromGUID(unit)
    if byGuid then
        return byGuid
    end
    if type(unit) == "string" then
        local n = tonumber(unit:match("^nameplate(%d+)$"))
        if n then
            return n
        end
    end
    return 1
end

local function IsGroupLeader(unit)
    -- UnitIsGroupLeader covers the party leader and the raid leader. Older
    -- clients only have UnitIsPartyLeader. Raid rank 2 is the leader if the
    -- unit call does not answer.
    local fn = UnitIsGroupLeader or UnitIsPartyLeader
    if fn and unit then
        local ok, result = pcall(fn, unit)
        if ok and not Secret(result) and result then
            return true
        end
    end
    if InRaid() and GetRaidRosterInfo and UnitInRaid and unit then
        local okIndex, index = pcall(UnitInRaid, unit)
        if okIndex and type(index) == "number" and not Secret(index) and index > 0 then
            local okInfo, _, rank = pcall(GetRaidRosterInfo, index)
            if okInfo and type(rank) == "number" and not Secret(rank) and rank >= 2 then
                return true
            end
        end
    end
    return false
end

local function WantsLeaderHat(unit)
    if not db.showLeader then
        return false
    end
    local style = STYLES[ResolvedStyle()]
    if not style or not style.leader then
        return false
    end
    -- /ph test puts the gold hat on your target so the leader look is visible
    -- without waiting for a promotion.
    if db.testMode and SafeIsUnit(unit, "target") then
        return true
    end
    -- Solo has no group leader, so nobody wears gold.
    if not PlayerInGroup() then
        return false
    end
    return IsGroupLeader(unit)
end

local function ShouldHat(unit)
    if not unit then
        return false
    end
    -- A hard "does not exist" skips the unit. Secret or error is not a no.
    if ExistsState(unit) == false then
        return false
    end
    if forceHat[unit] then
        return true
    end
    if not db.enabled then
        return false
    end
    if db.testMode and SafeIsUnit(unit, "target") then
        return true
    end
    if IsPlayerUnit(unit) then
        return false
    end
    return InGroupUnit(unit)
end

-- True only when the unit is on screen and is definitely not someone we hat.
-- A secret or missing answer is not a no: the next scan will try again.
local function HatDenied(unit)
    if not unit or ExistsState(unit) ~= true then
        return false
    end
    if forceHat[unit] then
        return false
    end
    if db.testMode and SafeIsUnit(unit, "target") then
        return false
    end
    if IsPlayerUnit(unit) then
        return true
    end
    if InGroupUnit(unit) then
        return false
    end
    if PlainBool(UnitInParty, unit) == false and not GroupIndexFromGUID(unit) then
        local raid = PlainNumber(UnitInRaid, unit)
        if not raid or raid <= 0 then
            return true
        end
    end
    return false
end

local function VariantIndex(unit)
    local style = STYLES[ResolvedStyle()]
    local count = style and #style.hats or 1
    if count < 1 then
        return 1
    end
    local slot = GroupIndex(unit)
    return ((slot - 1) % count) + 1
end

local function PlateForbidden(plate)
    if not plate then
        return true
    end
    if plate.IsForbidden then
        local ok, forbidden = pcall(plate.IsForbidden, plate)
        if not ok or forbidden then
            return true
        end
    end
    return false
end

local function GetPlate(unit)
    if not unit or not C_NamePlate or not C_NamePlate.GetNamePlateForUnit then
        return nil
    end
    local ok, plate = pcall(C_NamePlate.GetNamePlateForUnit, unit)
    if not ok or not plate or PlateForbidden(plate) then
        return nil
    end
    return plate
end

local function SameFrame(a, b)
    if a == b then
        return true
    end
    if not a or not b or not a.GetName or not b.GetName then
        return false
    end
    local okA, nameA = pcall(a.GetName, a)
    local okB, nameB = pcall(b.GetName, b)
    return okA and okB and type(nameA) == "string" and nameA ~= "" and nameA == nameB
end

local function TokenOnPlate(plate)
    -- The live nameplate token wins. A recycled plate keeps a stale unitToken
    -- field, and trusting that field makes the rescan release the new hat.
    local bound = tokenByPlate[plate]
    if type(bound) == "string" and SameFrame(GetPlate(bound), plate) then
        return bound
    end
    for i = 1, 40 do
        local token = "nameplate" .. i
        if SameFrame(GetPlate(token), plate) then
            return token
        end
    end
    local fields = { plate.unitToken, plate.namePlateUnitToken }
    if plate.UnitFrame then
        fields[#fields + 1] = plate.UnitFrame.unit
        fields[#fields + 1] = plate.UnitFrame.namePlateUnitToken
        fields[#fields + 1] = plate.UnitFrame.displayedUnit
    end
    for i = 1, #fields do
        local value = fields[i]
        if type(value) == "string" and not Secret(value) and value ~= "" and SameFrame(GetPlate(value), plate) then
            return value
        end
    end
    if plate.GetUnit then
        local ok, unit = pcall(plate.GetUnit, plate)
        if ok and type(unit) == "string" and not Secret(unit) and unit ~= "" and SameFrame(GetPlate(unit), plate) then
            return unit
        end
    end
    return nil
end

local function Shown(widget)
    if not widget or not widget.IsShown then
        return false
    end
    local ok, result = pcall(widget.IsShown, widget)
    if not ok or Secret(result) then
        return false
    end
    return result and true or false
end

local function WidgetWidth(widget)
    if not widget or not widget.GetWidth then
        return 0
    end
    local ok, width = pcall(widget.GetWidth, widget)
    if not ok or type(width) ~= "number" or Secret(width) then
        return 0
    end
    return width
end

local function UnitFrameOf(plate)
    if plate.UnitFrame then
        return plate.UnitFrame
    end
    if plate.healthBar or plate.name then
        return plate
    end
    return nil
end

local function UsableBar(widget)
    return widget and not PlateForbidden(widget) and Shown(widget) and WidgetWidth(widget) > 1
end

local function ChildList(frame)
    if not frame or PlateForbidden(frame) or not frame.GetChildren then
        return nil
    end
    local ok, children = pcall(function()
        return { frame:GetChildren() }
    end)
    if not ok or type(children) ~= "table" then
        return nil
    end
    return children
end

-- Platynator parents its display to the Blizzard nameplate and does not store
-- it on a named field. The display has a widgets list; the health bar widget
-- has details.kind == "health" and a statusBar.
-- https://github.com/WOWRainbowUI/RainbowUI-Retail/blob/master/AddOns/Platynator/Display/Initialize.lua
-- https://github.com/WOWRainbowUI/RainbowUI-Retail/blob/master/AddOns/Platynator/Display/Widgets.lua
local function PlatynatorDisplay(plate, hat)
    -- A miss stays cached so Blizzard plates do not allocate GetChildren
    -- every frame. RescanPlates clears platyMiss on its 0.5s pass.
    if hat and hat.platyMiss then
        return nil
    end
    local cached = hat and hat.platyDisplay
    if cached and not PlateForbidden(cached) and cached.GetParent then
        local ok, parent = pcall(cached.GetParent, cached)
        if ok and parent == plate and type(cached.widgets) == "table" then
            return cached
        end
    end
    local children = ChildList(plate)
    if not children then
        if hat then
            hat.platyDisplay = nil
            hat.platyMiss = true
        end
        return nil
    end
    for i = 1, #children do
        local child = children[i]
        if child and type(child.widgets) == "table" and not PlateForbidden(child) then
            if hat then
                hat.platyDisplay = child
                hat.platyMiss = nil
            end
            return child
        end
    end
    if hat then
        hat.platyDisplay = nil
        hat.platyMiss = true
    end
    return nil
end

local function PlatynatorHealth(display)
    local widgets = display.widgets
    if type(widgets) ~= "table" then
        return nil
    end
    for i = 1, #widgets do
        local widget = widgets[i]
        local details = widget and widget.details
        if details and details.kind == "health" then
            if UsableBar(widget.statusBar) then
                return widget.statusBar
            end
            if widget.statusBar and not PlateForbidden(widget.statusBar) and Shown(widget) then
                return widget
            end
        end
    end
    return nil
end

-- anchor, parent, provider, claimed
-- claimed means an add-on owns this plate, so a missing bar must not fall
-- through to Blizzard's hidden UnitFrame.
local function ResolveAnchor(plate, hat)
    if not plate or PlateForbidden(plate) then
        return nil, nil, "none", false
    end

    -- Plater: plate.unitFrame.healthBar (unitFramePlater is the same frame).
    -- https://github.com/Tercioo/Plater-Nameplates/blob/master/Plater.lua
    local plater = plate.unitFrame or plate.unitFramePlater
    if plater and not PlateForbidden(plater) then
        local bar = plater.healthBar
        if UsableBar(bar) then
            return bar, plater, "Plater", true
        end
        if Shown(plater) then
            return nil, plater, "Plater", true
        end
    end

    -- Threat Plates: plate.TPFrame.visual.Healthbar, alias visual.healthbar.
    -- Active is false when this plate is not one Threat Plates is drawing.
    -- https://github.com/Backupiseasy/ThreatPlates/blob/main/Nameplate.lua
    -- https://github.com/Backupiseasy/ThreatPlates/blob/main/Elements/Healthbar.lua
    local tp = plate.TPFrame
    if tp and tp.Active and not PlateForbidden(tp) then
        local visual = tp.visual
        local bar = visual and (visual.Healthbar or visual.healthbar)
        if UsableBar(bar) then
            return bar, tp, "Threat Plates", true
        end
        if visual and Shown(visual.NameText) and not PlateForbidden(visual.NameText) then
            return visual.NameText, tp, "Threat Plates", true
        end
        return nil, tp, "Threat Plates", true
    end

    local platy = PlatynatorDisplay(plate, hat)
    if platy then
        if not Shown(platy) then
            return nil, platy, "Platynator", true
        end
        local bar = PlatynatorHealth(platy)
        if bar then
            return bar, platy, "Platynator", true
        end
        return nil, platy, "Platynator", true
    end

    local unitFrame = plate.UnitFrame
    if unitFrame and not PlateForbidden(unitFrame) and Shown(unitFrame) then
        local bar = unitFrame.healthBar
        if UsableBar(bar) then
            return bar, unitFrame, "Blizzard", false
        end
        if Shown(unitFrame.HealthBarsContainer) and not PlateForbidden(unitFrame.HealthBarsContainer) then
            return unitFrame.HealthBarsContainer, unitFrame, "Blizzard", false
        end
        if Shown(unitFrame.name) and not PlateForbidden(unitFrame.name) then
            return unitFrame.name, unitFrame, "Blizzard", false
        end
        return unitFrame, unitFrame, "Blizzard", false
    end

    if Shown(plate) then
        return plate, plate, "nameplate", false
    end
    return nil, plate, "hidden", false
end

local function NameHeight(plate)
    local unitFrame = UnitFrameOf(plate)
    local name = unitFrame and unitFrame.name
    if name and name.GetStringHeight then
        local ok, height = pcall(name.GetStringHeight, name)
        if ok and type(height) == "number" and not Secret(height) and height >= 8 and height <= 48 then
            return height
        end
    end
    return 14
end

local function HatSize(plate)
    local scale = db.scale
    if type(scale) ~= "number" then
        scale = DEFAULTS.scale
    end
    local size = (NameHeight(plate) / VISIBLE) * scale
    local fit = STYLE_FIT[ResolvedStyle()] or STYLE_FIT.party
    size = size * fit.scale
    if size < 8 then
        size = 8
    elseif size > 96 then
        size = 96
    end
    return size
end

local function FindToken(unit)
    if not unit then
        return nil
    end
    if unit:match("^nameplate%d+$") and GetPlate(unit) then
        return unit
    end
    local found
    if EachVisiblePlate then
        EachVisiblePlate(function(_, token)
            if found or not token then
                return
            end
            if token == unit or SafeIsUnit(token, unit) then
                found = token
            end
        end)
    end
    if found then
        return found
    end
    for i = 1, 40 do
        local token = "nameplate" .. i
        if GetPlate(token) and (token == unit or SafeIsUnit(token, unit)) then
            return token
        end
    end
    return nil
end

local function Bind(token, plate)
    local previous = tokenByPlate[plate]
    if previous and previous ~= token then
        tokenToPlate[previous] = nil
    end
    tokenToPlate[token] = plate
    tokenByPlate[plate] = token
end

local function Bump(hat)
    hat.generation = (hat.generation or 0) + 1
    return hat.generation
end

local function ResetInner(hat)
    local inner = hat.inner
    inner:SetScript("OnUpdate", nil)
    inner:SetScale(1)
    inner:ClearAllPoints()
    inner:SetAllPoints(hat.outer)
end

local function StopGroup(group)
    if group and group.Stop and group.IsPlaying and group:IsPlaying() then
        group:Stop()
    end
end

local function StopFX(hat)
    if hat.sparkles then
        for i = 1, #hat.sparkles do
            local tex = hat.sparkles[i]
            StopGroup(tex.group)
            tex:Hide()
        end
    end
    if hat.confetti then
        for i = 1, #hat.confetti do
            local tex = hat.confetti[i]
            StopGroup(tex.group)
            tex:Hide()
        end
    end
    StopGroup(hat.pulse)
    if hat.inner then
        hat.inner:SetScale(1)
    end
end

local function Fade(anim, fromAlpha, toAlpha)
    if anim.SetFromAlpha then
        anim:SetFromAlpha(fromAlpha)
        anim:SetToAlpha(toAlpha)
    elseif anim.SetChange then
        anim:SetChange(toAlpha - fromAlpha)
    end
end

local function ScaleRange(anim, fromScale, toScale)
    if anim.SetScaleFrom then
        anim:SetScaleFrom(fromScale, fromScale)
        anim:SetScaleTo(toScale, toScale)
    elseif anim.SetScale then
        anim:SetScale(toScale, toScale)
    end
    if anim.SetOrigin then
        pcall(anim.SetOrigin, anim, "BOTTOM", 0, 0)
    end
end

local function BuildPulse(inner)
    local group = inner:CreateAnimationGroup()
    group:SetLooping("NONE")
    local steps = {
        { 1.00, 1.14, 0.20 },
        { 1.14, 1.00, 0.32 },
        { 1.00, 1.10, 0.18 },
        { 1.10, 1.00, 0.30 },
        { 1.00, 1.08, 0.16 },
        { 1.08, 1.00, 0.34 },
    }
    for i = 1, #steps do
        local anim = group:CreateAnimation("Scale")
        anim:SetOrder(i)
        anim:SetDuration(steps[i][3])
        anim:SetSmoothing("IN_OUT")
        ScaleRange(anim, steps[i][1], steps[i][2])
    end
    return group
end

local function BuildSparkle(parent, index)
    local tex = parent:CreateTexture(nil, "OVERLAY")
    tex:SetTexture(SPARKLE_TEXTURE)
    if tex.SetBlendMode then
        pcall(tex.SetBlendMode, tex, "ADD")
    end
    tex:Hide()
    local group = tex:CreateAnimationGroup()
    group:SetLooping("REPEAT")
    if group.SetToFinalAlpha then
        group:SetToFinalAlpha(true)
    end
    local delay = (index - 1) * 0.09
    local fadeIn = group:CreateAnimation("Alpha")
    fadeIn:SetOrder(1)
    fadeIn:SetDuration(0.18)
    fadeIn:SetStartDelay(delay)
    Fade(fadeIn, 0, 1)
    local grow = group:CreateAnimation("Scale")
    grow:SetOrder(1)
    grow:SetDuration(0.18)
    grow:SetStartDelay(delay)
    ScaleRange(grow, 0.35, 1.15)
    local fadeOut = group:CreateAnimation("Alpha")
    fadeOut:SetOrder(2)
    fadeOut:SetDuration(0.40)
    Fade(fadeOut, 1, 0)
    local shrink = group:CreateAnimation("Scale")
    shrink:SetOrder(2)
    shrink:SetDuration(0.40)
    ScaleRange(shrink, 1.15, 0.30)
    local drift = group:CreateAnimation("Translation")
    drift:SetOrder(1)
    drift:SetDuration(0.58)
    drift:SetStartDelay(delay)
    drift:SetOffset(0, 6)
    tex.group = group
    tex.drift = drift
    return tex
end

local function BuildConfetti(parent)
    local tex = parent:CreateTexture(nil, "OVERLAY")
    tex:SetTexture(CONFETTI_TEXTURE)
    tex:Hide()
    local group = tex:CreateAnimationGroup()
    if group.SetToFinalAlpha then
        group:SetToFinalAlpha(true)
    end
    local fade = group:CreateAnimation("Alpha")
    fade:SetOrder(1)
    fade:SetDuration(1.45)
    fade:SetStartDelay(0.22)
    fade:SetSmoothing("IN")
    Fade(fade, 1, 0)
    local pop = group:CreateAnimation("Scale")
    pop:SetOrder(1)
    pop:SetDuration(0.20)
    ScaleRange(pop, 0.30, 1)
    local pathOK, path = pcall(group.CreateAnimation, group, "Path")
    local cp1, cp2
    if pathOK and path then
        pcall(function()
            path:SetOrder(1)
            path:SetDuration(1.65)
            if path.SetCurve then
                path:SetCurve("SMOOTH")
            elseif path.SetCurveType then
                path:SetCurveType("SMOOTH")
            end
        end)
        local firstOK, first = pcall(path.CreateControlPoint, path)
        local secondOK, second = pcall(path.CreateControlPoint, path)
        if firstOK and secondOK and first and second then
            first:SetOrder(1)
            second:SetOrder(2)
            cp1, cp2 = first, second
        else
            path = nil
        end
    else
        path = nil
    end
    if not path then
        local fall = group:CreateAnimation("Translation")
        fall:SetOrder(1)
        fall:SetDuration(1.55)
        fall:SetSmoothing("OUT")
        fall:SetOffset(0, -12)
        tex.fall = fall
    end
    tex.group = group
    tex.cp1 = cp1
    tex.cp2 = cp2
    return tex
end

local function EnsureFX(hat)
    if hat.fxReady then
        return true
    end
    local ok = pcall(function()
        hat.pulse = BuildPulse(hat.inner)
        hat.sparkles = {}
        for i = 1, #SPARK_OFFSETS do
            hat.sparkles[i] = BuildSparkle(hat.outer, i)
        end
        hat.confetti = {}
        for i = 1, 10 do
            hat.confetti[i] = BuildConfetti(hat.outer)
        end
    end)
    if not ok then
        return false
    end
    hat.fxReady = true
    return true
end

local function EaseOutBack(t)
    local c1 = 1.70158
    local c3 = c1 + 1
    local u = t - 1
    return 1 + c3 * u * u * u + c1 * u * u
end

local function PlayDrop(hat)
    local inner = hat.inner
    local outer = hat.outer
    local distance = outer:GetHeight() * 0.85
    if not distance or distance < 8 then
        distance = 12
    end
    local start = GetTime()
    inner:SetScript("OnUpdate", function(self)
        local t = (GetTime() - start) / 0.48
        if t >= 1 then
            self:SetScript("OnUpdate", nil)
            self:SetScale(1)
            self:ClearAllPoints()
            self:SetAllPoints(outer)
            return
        end
        local eased = EaseOutBack(t)
        local y = distance * (1 - eased)
        local scale
        if eased <= 1 then
            scale = 0.58 + 0.42 * eased
        else
            scale = 1 + (eased - 1) * 0.22
        end
        self:ClearAllPoints()
        self:SetPoint("CENTER", outer, "CENTER", 0, y)
        self:SetScale(scale)
    end)
end

local function PlaySparkle(hat)
    if not EnsureFX(hat) then
        return
    end
    if hat.confetti then
        for i = 1, #hat.confetti do
            StopGroup(hat.confetti[i].group)
            hat.confetti[i]:Hide()
        end
    end
    local size = hat.outer:GetHeight()
    if not size or size < 8 then
        size = 16
    end
    local gen = Bump(hat)
    for i = 1, #hat.sparkles do
        local tex = hat.sparkles[i]
        local ox, oy = SPARK_OFFSETS[i][1], SPARK_OFFSETS[i][2]
        local spark = math.max(6, size * 0.36)
        tex:SetSize(spark, spark)
        tex:ClearAllPoints()
        tex:SetPoint("CENTER", hat.outer, "CENTER", ox * size, oy * size)
        if i % 2 == 0 then
            tex:SetVertexColor(1, 0.86, 0.40, 1)
        else
            tex:SetVertexColor(1, 1, 1, 1)
        end
        tex.drift:SetOffset((math.random() - 0.5) * size * 0.18, size * 0.14)
        tex:SetAlpha(0)
        tex:Show()
        StopGroup(tex.group)
        tex.group:Play()
    end
    StopGroup(hat.pulse)
    hat.pulse:Play()
    After(3.05, function()
        if hat.generation ~= gen then
            return
        end
        for i = 1, #hat.sparkles do
            StopGroup(hat.sparkles[i].group)
            hat.sparkles[i]:Hide()
        end
        StopGroup(hat.pulse)
        hat.inner:SetScale(1)
    end)
end

local function PlayConfetti(hat)
    if not EnsureFX(hat) then
        return
    end
    local size = hat.outer:GetHeight()
    if not size or size < 8 then
        size = 16
    end
    local gen = hat.generation
    local spread = size * 0.62
    for i = 1, #hat.confetti do
        local tex = hat.confetti[i]
        local angle = ((i - 1) / #hat.confetti) * math.pi * 2
        local dx = math.cos(angle) * spread * (0.72 + (i % 3) * 0.16)
        local pop = size * (0.26 + (i % 4) * 0.05)
        local fall = -size * (0.50 + (i % 5) * 0.07)
        local piece = math.max(5, size * 0.18)
        tex:SetSize(piece, piece * 1.35)
        tex:ClearAllPoints()
        tex:SetPoint("CENTER", hat.outer, "CENTER", dx * 0.12, size * 0.04)
        local color = CONFETTI_COLORS[((i - 1) % #CONFETTI_COLORS) + 1]
        tex:SetVertexColor(color[1], color[2], color[3], 1)
        if tex.SetRotation then
            pcall(tex.SetRotation, tex, angle)
        end
        if tex.cp1 and tex.cp2 then
            tex.cp1:SetOffset(dx * 0.40, pop)
            tex.cp2:SetOffset(dx, fall)
        elseif tex.fall then
            tex.fall:SetOffset(dx, fall)
        end
        tex:SetAlpha(1)
        tex:Show()
        StopGroup(tex.group)
        tex.group:Play()
    end
    After(1.9, function()
        if hat.generation ~= gen then
            return
        end
        for i = 1, #hat.confetti do
            StopGroup(hat.confetti[i].group)
            hat.confetti[i]:Hide()
        end
    end)
end

local function PlayLevel(hat)
    PlaySparkle(hat)
end

local function PlayJoin(hat)
    Bump(hat)
    PlayDrop(hat)
    PlayConfetti(hat)
end

-- Draw the padded texture so the original 128 art still covers the hat
-- frame. The brim pivot is the center of that texture.
local function LayoutIcon(hat, size, kind)
    if not size or size < 1 then
        size = hat.size or 24
    end
    local pasteX, pasteY = ArtPaste(kind or hat.kind or "party")
    local widget = size * (TEX_PAD / TEX_SRC)
    hat.icon:ClearAllPoints()
    hat.icon:SetSize(widget, widget)
    hat.icon:SetPoint("TOPLEFT", hat.inner, "TOPLEFT", -(pasteX / TEX_SRC) * size, (pasteY / TEX_SRC) * size)
end

local function HatDegrees()
    local degrees = db and db.rotation or 0
    if type(degrees) ~= "number" then
        degrees = 0
    end
    local fit = STYLE_FIT[ResolvedStyle()] or STYLE_FIT.party
    return degrees + BAKED_ROTATION + fit.rotation
end

-- WoW Forever's Texture:SetRotation ignores the origin and spins around the
-- bottom-left of the texture, which is why 1.3.2 looked hinged on the left.
-- The tex coords are turned here instead. The pivot is the center of the
-- padded texture, which is that style's base point from STYLE_FIT.
-- Positive slider degrees are clockwise, on top of BAKED_ROTATION. Sampling
-- counter-clockwise in y-down space makes the image appear clockwise.
local function ApplyIconRotation(icon)
    if not icon then
        return
    end
    local degrees = HatDegrees()
    if icon.spinGroup then
        pcall(icon.spinGroup.Stop, icon.spinGroup)
    end
    local theta = math.rad(degrees)
    local cosA, sinA = math.cos(theta), math.sin(theta)
    local function sample(x, y)
        local dx, dy = x - 0.5, y - 0.5
        return 0.5 + dx * cosA + dy * sinA, 0.5 - dx * sinA + dy * cosA
    end
    local ulx, uly = sample(0, 0)
    local llx, lly = sample(0, 1)
    local urx, ury = sample(1, 0)
    local lrx, lry = sample(1, 1)
    if pcall(icon.SetTexCoord, icon, ulx, uly, llx, lly, urx, ury, lrx, lry) then
        icon.spinDegrees = nil
        return
    end
    if icon.spinGroup and icon.spinDegrees == degrees then
        return
    end
    local ok = pcall(function()
        if not icon.spinGroup then
            local group = icon:CreateAnimationGroup()
            local spin = group:CreateAnimation("Rotation")
            spin:SetDuration(0.01)
            spin:SetSmoothing("NONE")
            spin:SetEndDelay(86400)
            pcall(spin.SetOrigin, spin, "CENTER", 0, 0)
            icon.spinGroup = group
            icon.spinAnim = spin
        end
        icon.spinAnim:SetDegrees(-degrees)
        icon.spinGroup:Stop()
        icon.spinGroup:Play()
        icon.spinDegrees = degrees
    end)
    if not ok then
        icon.spinDegrees = nil
    end
end

local function HatOffset()
    if not db then
        return 0, 0
    end
    local x = db.offsetX
    local y = db.offsetY
    if type(x) ~= "number" then
        x = 0
    end
    if type(y) ~= "number" then
        y = 0
    end
    return x, y
end

-- Style nudges are pixels at FIT_REF_SIZE. They grow with the hat so a
-- size change does not pull the styles apart. `size` is the drawn frame,
-- which already includes STYLE_FIT.scale.
local function StyleNudge(size)
    local fit = STYLE_FIT[ResolvedStyle()] or STYLE_FIT.party
    local scale = fit.scale
    if type(scale) ~= "number" or scale <= 0 then
        scale = 1
    end
    if type(size) ~= "number" or size <= 0 then
        size = FIT_REF_SIZE * scale
    end
    local grown = (size / scale) / FIT_REF_SIZE
    return (fit.offsetX or 0) * grown, (fit.offsetY or 0) * grown
end

local function CreateHat()
    local outer = CreateFrame("Frame", nil, UIParent)
    outer:SetSize(24, 24)
    outer:EnableMouse(false)
    if outer.SetIgnoreParentAlpha then
        outer:SetIgnoreParentAlpha(true)
    end
    local inner = CreateFrame("Frame", nil, outer)
    inner:SetAllPoints(outer)
    inner:EnableMouse(false)
    local icon = inner:CreateTexture(nil, "ARTWORK")
    local leader = inner:CreateTexture(nil, "OVERLAY")
    leader:SetAllPoints(inner)
    leader:SetTexture(LEADER_TEXTURE)
    leader:Hide()
    return {
        outer = outer,
        inner = inner,
        icon = icon,
        leader = leader,
        generation = 0,
    }
end

local function Acquire()
    local hat = table.remove(pool)
    if not hat then
        hat = CreateHat()
    end
    hat.outer:Show()
    return hat
end

local function ReleasePlate(plate)
    local hat = hatsByPlate[plate]
    if not hat then
        return
    end
    hatsByPlate[plate] = nil
    if hat.token and tokenToPlate[hat.token] == plate then
        tokenToPlate[hat.token] = nil
    end
    if hat.guid and guidToPlate[hat.guid] == plate then
        guidToPlate[hat.guid] = nil
    end
    tokenByPlate[plate] = nil
    hat.token = nil
    hat.guid = nil
    hat.plate = nil
    hat.anchor = nil
    hat.anchored = nil
    hat.follow = false
    hat.platyDisplay = nil
    hat.platyMiss = nil
    Bump(hat)
    ResetInner(hat)
    StopFX(hat)
    hat.outer:SetScript("OnUpdate", nil)
    hat.outer:Hide()
    pcall(hat.outer.SetParent, hat.outer, UIParent)
    pool[#pool + 1] = hat
end

local function ReleaseAll()
    local plates = {}
    for plate in pairs(hatsByPlate) do
        plates[#plates + 1] = plate
    end
    for i = 1, #plates do
        ReleasePlate(plates[i])
    end
end

local function MatchStrata(hat, plate)
    local strata = "HIGH"
    if plate.GetFrameStrata then
        local ok, value = pcall(plate.GetFrameStrata, plate)
        if ok and type(value) == "string" then
            strata = value
        end
    end
    pcall(hat.outer.SetFrameStrata, hat.outer, strata)
    local level = 200
    if plate.GetFrameLevel then
        local ok, value = pcall(plate.GetFrameLevel, plate)
        if ok and type(value) == "number" and not Secret(value) then
            level = value + 20
        end
    end
    pcall(hat.outer.SetFrameLevel, hat.outer, level)
end

local function ScreenEdge(widget)
    if not widget or not widget.GetLeft or not widget.GetTop or not widget.GetEffectiveScale then
        return nil
    end
    local okL, left = pcall(widget.GetLeft, widget)
    local okT, top = pcall(widget.GetTop, widget)
    local okS, scale = pcall(widget.GetEffectiveScale, widget)
    if not okL or not okT or not okS then
        return nil
    end
    if Secret(left) or Secret(top) or Secret(scale) then
        return nil
    end
    if type(left) ~= "number" or type(top) ~= "number" then
        return nil
    end
    if type(scale) ~= "number" or scale <= 0 then
        scale = 1
    end
    return left, top, scale
end

local function ParentAlpha(frame)
    if not frame or not frame.GetAlpha then
        return 1
    end
    local ok, alpha = pcall(frame.GetAlpha, frame)
    if not ok or type(alpha) ~= "number" or Secret(alpha) then
        return 1
    end
    return alpha
end

-- Nameplate roots are often alpha 0 or clip children. Follow the anchor in
-- screen space from UIParent so the hat is not clipped or faded with them.
local function AnchorOnPlate(hat, plate, anchor, size, parent)
    if not parent then
        parent = plate
        if plate.UnitFrame and Shown(plate.UnitFrame) and not PlateForbidden(plate.UnitFrame) then
            parent = plate.UnitFrame
        end
    end
    local ok = pcall(hat.outer.SetParent, hat.outer, parent)
    if not ok then
        return false
    end
    if hat.outer.SetIgnoreParentAlpha then
        hat.outer:SetIgnoreParentAlpha(ParentAlpha(parent) < 0.05)
    end
    MatchStrata(hat, plate)
    hat.outer:ClearAllPoints()
    local ox, oy = HatOffset()
    local sx, sy = StyleNudge(size)
    local x = size * TILT_NUDGE + BAKED_OFFSET_X + ox + sx
    local y = -size * BOTTOM_INSET + BAKED_OFFSET_Y + oy + sy
    if not pcall(hat.outer.SetPoint, hat.outer, "BOTTOM", anchor, "TOPLEFT", x, y) then
        pcall(hat.outer.SetPoint, hat.outer, "TOPLEFT", parent, "TOPLEFT", BAKED_OFFSET_X + ox + sx, size * 0.2 + BAKED_OFFSET_Y + oy + sy)
    end
    return true
end

local function ApplyHatBox(hat, plate)
    local size = HatSize(plate)
    hat.size = size
    hat.outer:SetSize(size, size)
    LayoutIcon(hat, size, hat.kind)
end

local function PlaceHat(hat, plate)
    ApplyHatBox(hat, plate)
    hat.plate = plate
    hat.follow = true
    hat.outer:SetScript("OnUpdate", function(self)
        if not hat.follow then
            return
        end
        -- Re-resolve every frame so a nameplate add-on that builds its frame
        -- after NAME_PLATE_UNIT_ADDED is picked up without waiting on a reload.
        local anchor, parent, provider = ResolveAnchor(plate, hat)
        hat.anchor = anchor
        hat.anchorParent = parent
        hat.provider = provider
        if not anchor then
            if HatIsShown(hat) then
                hat.outer:Hide()
            end
            return
        end
        if not HatIsShown(hat) then
            hat.outer:Show()
        end
        local left, top, scale = ScreenEdge(anchor)
        if not left then
            left, top, scale = ScreenEdge(plate)
        end
        if not left then
            local ox, oy = HatOffset()
            if not hat.anchored or hat.anchorOX ~= ox or hat.anchorOY ~= oy or hat.anchoredTo ~= anchor then
                hat.anchored = AnchorOnPlate(hat, plate, anchor, hat.size, parent)
                hat.anchorOX, hat.anchorOY = ox, oy
                hat.anchoredTo = anchor
            end
            return
        end
        if self:GetParent() ~= UIParent then
            pcall(self.SetParent, self, UIParent)
            hat.anchored = false
        end
        local uiScale = 1
        if UIParent and UIParent.GetEffectiveScale then
            local ok, value = pcall(UIParent.GetEffectiveScale, UIParent)
            if ok and type(value) == "number" and not Secret(value) and value > 0 then
                uiScale = value
            end
        end
        local ox, oy = HatOffset()
        local sx, sy = StyleNudge(hat.size)
        local x = left * scale / uiScale + hat.size * TILT_NUDGE + BAKED_OFFSET_X + ox + sx
        local y = top * scale / uiScale - hat.size * BOTTOM_INSET + BAKED_OFFSET_Y + oy + sy
        self:ClearAllPoints()
        pcall(self.SetPoint, self, "BOTTOM", UIParent, "BOTTOMLEFT", x, y)
    end)
    pcall(hat.outer.SetParent, hat.outer, UIParent)
    if hat.outer.SetIgnoreParentAlpha then
        hat.outer:SetIgnoreParentAlpha(true)
    end
    MatchStrata(hat, plate)
end

local function ApplyLook(hat, unit)
    local style = STYLES[ResolvedStyle()]
    local texture
    if WantsLeaderHat(unit) then
        texture = style.leader
    else
        local index = VariantIndex(unit)
        texture = style.hats[index] or style.hats[1]
    end
    local kind = ResolvedStyle()
    if not STYLE_FIT[kind] then
        kind = "party"
    end
    hat.kind = kind
    LayoutIcon(hat, hat.size, kind)
    hat.icon:SetTexture(texture)
    -- Gold is the leader mark. The old star sits on the pom and vanishes into
    -- a gold hat, so it stays off.
    hat.leader:Hide()
    ApplyIconRotation(hat.icon)
end

local function ShowOnPlate(unit, plate)
    local guid = PlainGUID(unit)
    if guid then
        local previous = guidToPlate[guid]
        if previous and previous ~= plate then
            -- The nameplate frame was replaced. Drop the hat on the old one.
            ReleasePlate(previous)
        end
    end
    Bind(unit, plate)
    local hat = hatsByPlate[plate]
    local fresh = false
    if not hat then
        hat = Acquire()
        if not hat then
            return nil
        end
        hatsByPlate[plate] = hat
        fresh = true
    end
    hat.token = unit
    hat.guid = guid
    if guid then
        guidToPlate[guid] = plate
    end
    hat.plate = plate
    PlaceHat(hat, plate)
    ApplyLook(hat, unit)
    -- A replacement nameplate may not have built its bar yet. Leave the join
    -- burst armed and let the follow tick show the hat once the bar exists.
    local anchor = ResolveAnchor(plate, hat)
    if not anchor then
        hat.outer:Hide()
        return hat
    end
    hat.outer:Show()
    -- Confetti is armed by a roster join, not by a nameplate coming back.
    local celebrate = false
    if guid and pendingJoin[guid] then
        if db.effects and GetTime() <= pendingJoin[guid] then
            celebrate = true
        end
        pendingJoin[guid] = nil
    end
    if celebrate then
        local ok = pcall(PlayJoin, hat)
        if not ok then
            ResetInner(hat)
        end
    elseif fresh then
        ResetInner(hat)
    end
    return hat
end

EachVisiblePlate = function(fn)
    local found = false
    if C_NamePlate and C_NamePlate.GetNamePlates then
        local ok, list = pcall(C_NamePlate.GetNamePlates)
        if ok and type(list) == "table" then
            found = true
            for i = 1, #list do
                local plate = list[i]
                if plate and not PlateForbidden(plate) then
                    fn(plate, TokenOnPlate(plate))
                end
            end
        end
    end
    if found then
        return
    end
    for i = 1, 40 do
        local token = "nameplate" .. i
        local plate = GetPlate(token)
        if plate then
            fn(plate, token)
        end
    end
end

HatIsShown = function(hat)
    if not hat or not hat.outer or not hat.outer.IsShown then
        return false
    end
    local ok, shown = pcall(hat.outer.IsShown, hat.outer)
    return ok and shown and true or false
end

-- Walk the live nameplate tokens. GetNamePlates() frames on Forever often do
-- not match GetNamePlateForUnit, and a recycled plate's unitToken field lies,
-- so those are not the source of truth.
local function RescanPlates()
    if not ready or not db or not db.enabled then
        return
    end
    for _, hat in pairs(hatsByPlate) do
        hat.platyMiss = nil
    end
    local seen = {}
    local function consider(token)
        local plate = GetPlate(token)
        if not plate then
            return
        end
        seen[plate] = true
        if ShouldHat(token) then
            local hat = hatsByPlate[plate]
            local guid = PlainGUID(token)
            local waiting = guid and pendingJoin[guid]
            if not hat or hat.token ~= token or not HatIsShown(hat) or waiting then
                ShowOnPlate(token, plate)
            else
                local size = HatSize(plate)
                if hat.size ~= size then
                    hat.size = size
                    hat.outer:SetSize(size, size)
                    LayoutIcon(hat, size, hat.kind)
                end
                ApplyLook(hat, token)
            end
        elseif HatDenied(token) and hatsByPlate[plate] then
            ReleasePlate(plate)
            seen[plate] = nil
        end
    end
    for i = 1, 40 do
        consider("nameplate" .. i)
    end
    local stale = {}
    local moves = {}
    for plate, hat in pairs(hatsByPlate) do
        if not seen[plate] then
            local token = hat.token
            local live = token and GetPlate(token)
            if live and live ~= plate then
                stale[#stale + 1] = plate
                moves[#moves + 1] = { token, live }
            elseif not live then
                stale[#stale + 1] = plate
            end
        end
    end
    for i = 1, #stale do
        ReleasePlate(stale[i])
    end
    for i = 1, #moves do
        local token, plate = moves[i][1], moves[i][2]
        if ShouldHat(token) then
            ShowOnPlate(token, plate)
        end
    end
end

local function RefreshAll()
    if not ready or not db then
        return
    end
    RescanPlates()
    if RefreshOptions then
        RefreshOptions()
    end
end

local function CaptureRoster()
    local set = {}
    local function add(unit)
        local guid = PlainGUID(unit)
        if guid then
            set[guid] = true
        end
    end
    add("player")
    for i = 1, 4 do
        add("party" .. i)
    end
    if InRaid() then
        for i = 1, 40 do
            add("raid" .. i)
        end
    end
    return set
end

local function AnnounceRoll()
    local style = STYLES[db.rolledStyle]
    if style then
        Print("This party rolled " .. style.label .. " hats.")
    end
end

local function QuietSnapshot()
    local now = PlayerInGroup()
    -- A reload while already grouped keeps the saved roll. Roll only if this
    -- group does not have one yet. Don't clear it here: the roster often
    -- reports "not in a group" for a moment while the UI is loading.
    if db.style == "random" and now and not (db.rolledStyle and STYLES[db.rolledStyle]) then
        db.rolledStyle = RollStyle()
        AnnounceRoll()
    end
    wasInGroup = now
    roster = CaptureRoster()
    rosterReady = true
end

local function OnRoster()
    local now = PlayerInGroup()
    if not rosterReady or GetTime() < suppressUntil then
        QuietSnapshot()
        RefreshAll()
        return
    end
    if db.style == "random" and now and not wasInGroup then
        db.rolledStyle = RollStyle()
        AnnounceRoll()
    elseif db.style == "random" and not now then
        db.rolledStyle = nil
    end
    wasInGroup = now
    local updated = CaptureRoster()
    local player = PlainGUID("player")
    if db.effects then
        local nowTime = GetTime()
        for guid in pairs(updated) do
            if not roster[guid] and guid ~= player then
                pendingJoin[guid] = nowTime + 12
            end
        end
    end
    for guid in pairs(levels) do
        if guid ~= player and not updated[guid] then
            levels[guid] = nil
        end
    end
    roster = updated
    RefreshAll()
end

local function OnUnitLevel(unit, explicit)
    if not unit then
        return
    end
    local key = PlainGUID(unit) or unit
    if not explicit then
        local ok, lvl = pcall(UnitLevel, unit)
        if not ok or type(lvl) ~= "number" or Secret(lvl) or lvl <= 0 then
            return
        end
        local previous = levels[key]
        levels[key] = lvl
        if not previous or lvl <= previous then
            return
        end
    end
    if not db.effects then
        return
    end
    if IsPlayerUnit(unit) then
        return
    end
    local now = GetTime()
    if sparkleLock[key] and now < sparkleLock[key] then
        return
    end
    sparkleLock[key] = now + 3
    local token = FindToken(unit)
    if not token then
        return
    end
    local plate = GetPlate(token)
    local hat = plate and hatsByPlate[plate]
    if hat then
        pcall(PlayLevel, hat)
    end
end

local function InitDB()
    if ready then
        return
    end
    if type(PartyHatsDB) ~= "table" then
        PartyHatsDB = {}
    end
    -- One-time move onto the tuned anchor. X/Y were never scaled by hat size,
    -- so the bake is a flat -5px, -3px, and -5°. Subtracting those from a
    -- saved slider keeps that hat where it was. A save still on the old
    -- 0/0/0 and scale 0.75 never chose a pose, so it takes the new look.
    if PartyHatsDB.anchorVersion ~= ANCHOR_VERSION then
        local hadSave = PartyHatsDB.scale ~= nil or PartyHatsDB.rotation ~= nil
            or PartyHatsDB.offsetX ~= nil or PartyHatsDB.offsetY ~= nil
        if hadSave then
            local rot = PartyHatsDB.rotation or 0
            local ox = PartyHatsDB.offsetX or 0
            local oy = PartyHatsDB.offsetY or 0
            local scale = PartyHatsDB.scale
            local oldDefault = (scale == nil or scale == OLD_DEFAULT_SCALE)
                and rot == 0 and ox == 0 and oy == 0
            if oldDefault then
                PartyHatsDB.scale = DEFAULTS.scale
                PartyHatsDB.rotation = 0
                PartyHatsDB.offsetX = 0
                PartyHatsDB.offsetY = 0
            else
                PartyHatsDB.rotation = rot - BAKED_ROTATION
                PartyHatsDB.offsetX = ox - BAKED_OFFSET_X
                PartyHatsDB.offsetY = oy - BAKED_OFFSET_Y
            end
        end
        PartyHatsDB.anchorVersion = ANCHOR_VERSION
    end
    for key, value in pairs(DEFAULTS) do
        if PartyHatsDB[key] == nil then
            PartyHatsDB[key] = value
        end
    end
    -- Retired in 1.3.2. Forever has no personal nameplate, so a saved self flag
    -- is dropped instead of being read.
    PartyHatsDB.showSelf = nil
    PartyHatsDB.self = nil
    if type(PartyHatsDB.rotation) ~= "number" then
        PartyHatsDB.rotation = DEFAULTS.rotation
    end
    PartyHatsDB.rotation = math.floor(Clamp(PartyHatsDB.rotation, ROTATION_MIN, ROTATION_MAX) + 0.5)
    if type(PartyHatsDB.offsetX) ~= "number" then
        PartyHatsDB.offsetX = DEFAULTS.offsetX
    end
    if type(PartyHatsDB.offsetY) ~= "number" then
        PartyHatsDB.offsetY = DEFAULTS.offsetY
    end
    PartyHatsDB.offsetX = math.floor(Clamp(PartyHatsDB.offsetX, OFFSET_X_MIN, OFFSET_X_MAX) + 0.5)
    PartyHatsDB.offsetY = math.floor(Clamp(PartyHatsDB.offsetY, OFFSET_Y_MIN, OFFSET_Y_MAX) + 0.5)
    if type(PartyHatsDB.scale) ~= "number" then
        PartyHatsDB.scale = DEFAULTS.scale
    end
    PartyHatsDB.scale = Clamp(PartyHatsDB.scale, 0.2, 5)
    -- Test mode is for the current session. A saved flag must not survive login.
    PartyHatsDB.testMode = false
    if PartyHatsDB.style ~= "random" and not STYLES[PartyHatsDB.style] then
        PartyHatsDB.style = "party"
    end
    if PartyHatsDB.rolledStyle and not STYLES[PartyHatsDB.rolledStyle] then
        PartyHatsDB.rolledStyle = nil
    end
    db = PartyHatsDB
    ready = true
end

local function StatusText()
    local style = db.style
    local detail = ""
    if style == "random" then
        if db.rolledStyle and STYLES[db.rolledStyle] then
            detail = " (this party: " .. STYLES[db.rolledStyle].label .. ")"
        else
            detail = " (rolls when a party forms)"
        end
    end
    return string.format(
        "%s. Style: %s%s. Hat size: %s. Rotation: %s. Position: %d, %d. Leader gold: %s. Effects: %s. Test mode: %s.",
        db.enabled and "On" or "Off",
        style,
        detail,
        FormatNumber(db.scale),
        FormatDegrees(db.rotation),
        db.offsetX,
        db.offsetY,
        db.showLeader and "on" or "off",
        db.effects and "on" or "off",
        db.testMode and "on" or "off"
    )
end

local function ApplyStyle(picked, announce)
    db.style = picked
    if picked == "random" then
        if PlayerInGroup() then
            db.rolledStyle = RollStyle()
            if announce then
                AnnounceRoll()
            end
        else
            db.rolledStyle = nil
            if announce then
                Print("Random style. A hat is picked the next time a party forms.")
            end
        end
    elseif announce then
        Print("Style set to " .. STYLES[picked].label .. ".")
    end
    RefreshAll()
end

local function StyleCaption()
    if db.style == "random" then
        local rolled = db.rolledStyle and STYLES[db.rolledStyle]
        if rolled then
            return "Random (" .. rolled.label .. ")"
        end
        return "Random"
    end
    local style = STYLES[db.style]
    return style and style.label or "Party"
end

local function ShowTextureTest()
    if not textureTest then
        textureTest = CreateFrame("Frame", "PartyHatsTextureTest", UIParent)
        textureTest:SetSize(72, 72)
        textureTest:SetPoint("CENTER", UIParent, "CENTER", 0, 140)
        textureTest:SetFrameStrata("TOOLTIP")
        textureTest:EnableMouse(false)
        local backdrop = textureTest:CreateTexture(nil, "BACKGROUND")
        backdrop:SetAllPoints()
        if backdrop.SetColorTexture then
            pcall(backdrop.SetColorTexture, backdrop, 0, 0, 0, 0.7)
        end
        local icon = textureTest:CreateTexture(nil, "ARTWORK")
        icon:SetPoint("CENTER")
        icon:SetSize(64, 64)
        textureTest.icon = icon
        local label = textureTest:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
        label:SetPoint("TOP", textureTest, "BOTTOM", 0, -4)
        textureTest.label = label
    end
    local path = STYLES.party.hats[1]
    textureTest.icon:SetTexture(path)
    local loaded = textureTest.icon.GetTexture and textureTest.icon:GetTexture()
    if textureTest.label then
        textureTest.label:SetText(loaded and (DISPLAY_NAME .. " texture loaded") or (DISPLAY_NAME .. " texture failed"))
    end
    textureTest:Show()
    if loaded then
        Print("Texture test is in the middle of the screen. File: " .. tostring(loaded))
    else
        Print("Texture test frame is up, but the TGA did not load (" .. path .. ").")
    end
end

local function HideTextureTest()
    if textureTest then
        textureTest:Hide()
    end
    Print("Texture test hidden.")
end

local function ProbeText(fn, ...)
    if type(fn) ~= "function" then
        return "missing"
    end
    local ok, result = pcall(fn, ...)
    if not ok then
        return "error"
    end
    if Secret(result) then
        return "secret"
    end
    if result == nil then
        return "nil"
    end
    if type(result) == "boolean" then
        return result and "yes" or "no"
    end
    if type(result) == "number" then
        return tostring(result)
    end
    if type(result) == "string" then
        return result
    end
    return type(result)
end

local function DebugPlates()
    if not C_NamePlate or not C_NamePlate.GetNamePlates then
        Print("C_NamePlate.GetNamePlates is missing on this client.")
        ShowTextureTest()
        return
    end
    local ok, list = pcall(C_NamePlate.GetNamePlates)
    if not ok or type(list) ~= "table" then
        Print("GetNamePlates failed.")
        ShowTextureTest()
        return
    end
    Print(string.format("%d visible nameplate(s). UnitIsUnit(nameplate, party) is nil on this client; membership uses UnitInParty.", #list))
    if #list == 0 then
        Print("No nameplates returned. Stand near a party member with friendly nameplates on.")
    end
    for i = 1, #list do
        local plate = list[i]
        if PlateForbidden(plate) then
            Print(string.format("%d: forbidden. Addons cannot attach to this plate.", i))
        else
            local token = TokenOnPlate(plate) or "?"
            local hat = hatsByPlate[plate]
            local hatState = "hat=none"
            if hat and hat.outer then
                local shown = hat.outer.IsShown and hat.outer:IsShown()
                local width = hat.outer.GetWidth and hat.outer:GetWidth() or 0
                hatState = string.format("hat=%s w=%.0f", shown and "shown" or "hidden", width)
            end
            local party = ProbeText(UnitInParty, token)
            local _, _, provider = ResolveAnchor(plate, hat)
            Print(string.format(
                "%d %s member=%s inParty=%s inRaid=%s vsParty1=%s vsPlayer=%s vsTarget=%s %s anchor=%s",
                i,
                token,
                (party == "yes" or InGroupUnit(token)) and "yes" or "no",
                party,
                ProbeText(UnitInRaid, token),
                ProbeText(UnitIsUnit, token, "party1"),
                ProbeText(UnitIsUnit, token, "player"),
                ProbeText(UnitIsUnit, token, "target"),
                hatState,
                provider or "none"
            ))
        end
    end
    ShowTextureTest()
end

local optionChecks = {}
local optionSlider
local optionRotate
local optionOffsetX
local optionOffsetY
local optionStyleText
local optionStyleDrop

local function ChooseStyle(key)
    if not STYLES[key] and key ~= "random" then
        return
    end
    ApplyStyle(key, false)
end

local function MakeCheck(parent, name, label, x, y, getter, setter, tooltip)
    local box = CreateFrame("CheckButton", name, parent, "UICheckButtonTemplate")
    box:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
    local text = box.Text or _G[name .. "Text"]
    if text and text.SetText then
        text:SetText(label)
        if text.SetPoint then
            text:SetPoint("LEFT", box, "RIGHT", 2, 0)
        end
    end
    box:SetScript("OnClick", function(self)
        if self._lock then
            return
        end
        setter(self:GetChecked() and true or false)
        RefreshAll()
    end)
    if tooltip and GameTooltip then
        box.tooltipTitle = label
        box.tooltipText = tooltip
        box:SetScript("OnEnter", function(self)
            GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
            GameTooltip:SetText(self.tooltipTitle or "", 1, 1, 1)
            GameTooltip:AddLine(self.tooltipText, 1, 0.82, 0, true)
            GameTooltip:Show()
        end)
        box:SetScript("OnLeave", function()
            GameTooltip:Hide()
        end)
    end
    optionChecks[#optionChecks + 1] = {
        box = box,
        getter = getter,
    }
    return box
end

local function MakeButton(parent, label, x, y, onClick, width, tooltip)
    local button = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
    button:SetSize(width or 160, 24)
    button:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
    button:SetText(label)
    button:SetScript("OnClick", onClick)
    if tooltip and GameTooltip then
        button.tooltipTitle = label
        button.tooltipText = tooltip
        button:SetScript("OnEnter", function(self)
            GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
            GameTooltip:SetText(self.tooltipTitle or "", 1, 1, 1)
            GameTooltip:AddLine(self.tooltipText, 1, 0.82, 0, true)
            GameTooltip:Show()
        end)
        button:SetScript("OnLeave", function()
            GameTooltip:Hide()
        end)
    end
    return button
end

local function TestModeMessage(on)
    if not on then
        return "Preview hat off."
    end
    if db.showLeader then
        return "Preview hat on your target. With leader gold on, that hat is gold."
    end
    return "Preview hat on your target."
end

-- Nil when the current target can show a hat. Otherwise a line of chat help.
local function TargetPreviewProblem()
    if not Exists("target") then
        return "Target a friendly player first."
    end
    local token = FindToken("target")
    if not token then
        return "No nameplate on your target. Turn friendly nameplates on with Shift+V and stand close enough to see them."
    end
    if not GetPlate(token) then
        return "That nameplate can't be decorated. Instances block friendly nameplates."
    end
    return nil
end

local function BuildOptions()
    if optionsPanel or not db then
        return
    end
    local built, problem = pcall(function()
        local panel = CreateFrame("Frame")
        panel.name = DISPLAY_NAME
        optionsPanel = panel

        local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
        title:SetPoint("TOPLEFT", 16, -16)
        title:SetText(DISPLAY_NAME)

        local note = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
        note:SetPoint("TOPLEFT", title, "BOTTOMLEFT", 0, -6)
        note:SetWidth(480)
        note:SetJustifyH("LEFT")
        note:SetText(
            "Hats sit on the left edge of party nameplates. "
            .. "Friendly nameplates must be on (Shift+V). "
            .. "Instances block changes to friendly plates."
        )

        MakeCheck(panel, "PartyHatsCheckEnable", "Enable hats", 16, -70, function()
            return db.enabled
        end, function(value)
            db.enabled = value
            if not value then
                ReleaseAll()
            end
        end, "Show a hat on each party and raid nameplate.")
        MakeCheck(panel, "PartyHatsCheckLeader", "Leader wears gold", 16, -96, function()
            return db.showLeader
        end, function(value)
            db.showLeader = value
        end, "The party leader, or the raid leader, wears the gold hat. Turn this off and the leader wears a normal hat too.")
        MakeCheck(panel, "PartyHatsCheckEffects", "Level-up sparkle and join confetti", 16, -122, function()
            return db.effects
        end, function(value)
            db.effects = value
        end, "Play a sparkle when someone levels up, and confetti when they join the group.")

        local styleLabel = panel:CreateFontString(nil, "ARTWORK", "GameFontNormal")
        styleLabel:SetPoint("TOPLEFT", 16, -156)
        styleLabel:SetText("Style")

        if UIDropDownMenu_Initialize and UIDropDownMenu_CreateInfo and UIDropDownMenu_AddButton then
            local drop = CreateFrame("Frame", "PartyHatsStyleDrop", panel, "UIDropDownMenuTemplate")
            drop:SetPoint("TOPLEFT", styleLabel, "BOTTOMLEFT", -16, -2)
            UIDropDownMenu_SetWidth(drop, 180)
            UIDropDownMenu_Initialize(drop, function()
                local keys = { "party", "christmas", "kitty", "pirate", "random" }
                for i = 1, #keys do
                    local key = keys[i]
                    local info = UIDropDownMenu_CreateInfo()
                    info.text = key == "random" and "Random" or STYLES[key].label
                    info.checked = db.style == key
                    info.func = function()
                        ChooseStyle(key)
                        UIDropDownMenu_SetText(drop, StyleCaption())
                    end
                    UIDropDownMenu_AddButton(info)
                end
            end)
            UIDropDownMenu_SetText(drop, StyleCaption())
            optionStyleDrop = drop
        else
            local cycle = MakeButton(panel, StyleCaption(), 16, -176, function(self)
                local order = { "party", "christmas", "kitty", "pirate", "random" }
                local nextKey = order[1]
                for i = 1, #order do
                    if db.style == order[i] then
                        nextKey = order[(i % #order) + 1]
                    end
                end
                ChooseStyle(nextKey)
                self:SetText(StyleCaption())
            end)
            optionStyleText = cycle
        end

        local slider = CreateFrame("Slider", "PartyHatsScaleSlider", panel, "OptionsSliderTemplate")
        slider:SetPoint("TOPLEFT", 16, -240)
        slider:SetWidth(200)
        slider:SetMinMaxValues(0.2, 5)
        slider:SetValueStep(0.05)
        if slider.SetObeyStepOnDrag then
            slider:SetObeyStepOnDrag(true)
        end
        local low = _G["PartyHatsScaleSliderLow"]
        local high = _G["PartyHatsScaleSliderHigh"]
        local caption = _G["PartyHatsScaleSliderText"]
        if low then
            low:SetText("0.2")
        end
        if high then
            high:SetText("5")
        end
        if caption then
            caption:SetText("Hat size " .. FormatNumber(db.scale))
        end
        slider:SetScript("OnValueChanged", function(self, value)
            if self._lock then
                return
            end
            db.scale = Clamp(value, 0.2, 5)
            if caption then
                caption:SetText("Hat size " .. FormatNumber(db.scale))
            end
            RefreshAll()
        end)
        if GameTooltip then
            slider:SetScript("OnEnter", function(self)
                GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
                GameTooltip:SetText("Hat size", 1, 1, 1)
                GameTooltip:AddLine("How big the hat is. 1 is about the height of the name. The default is 4.", 1, 0.82, 0, true)
                GameTooltip:Show()
            end)
            slider:SetScript("OnLeave", function()
                GameTooltip:Hide()
            end)
        end
        optionSlider = slider

        local rotate = CreateFrame("Slider", "PartyHatsRotateSlider", panel, "OptionsSliderTemplate")
        rotate:SetPoint("TOPLEFT", 16, -304)
        rotate:SetWidth(200)
        rotate:SetMinMaxValues(ROTATION_MIN, ROTATION_MAX)
        rotate:SetValueStep(5)
        if rotate.SetObeyStepOnDrag then
            rotate:SetObeyStepOnDrag(true)
        end
        local rotateLow = _G["PartyHatsRotateSliderLow"]
        local rotateHigh = _G["PartyHatsRotateSliderHigh"]
        local rotateCaption = _G["PartyHatsRotateSliderText"]
        if rotateLow then
            rotateLow:SetText("-90")
        end
        if rotateHigh then
            rotateHigh:SetText("90")
        end
        if rotateCaption then
            rotateCaption:SetText("Rotation " .. FormatDegrees(db.rotation))
        end
        rotate:SetScript("OnValueChanged", function(self, value)
            if self._lock then
                return
            end
            local snapped = Clamp(Snap(value, 5), ROTATION_MIN, ROTATION_MAX)
            if math.abs(snapped - value) > 0.01 then
                self._lock = true
                self:SetValue(snapped)
                self._lock = nil
            end
            db.rotation = snapped
            if rotateCaption then
                rotateCaption:SetText("Rotation " .. FormatDegrees(snapped))
            end
            RefreshAll()
        end)
        if GameTooltip then
            rotate:SetScript("OnEnter", function(self)
                GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
                GameTooltip:SetText("Rotation", 1, 1, 1)
                GameTooltip:AddLine(
                    "Turns the hat clockwise around the right side of the brim. 0 is the normal look.",
                    1, 0.82, 0, true
                )
                GameTooltip:Show()
            end)
            rotate:SetScript("OnLeave", function()
                GameTooltip:Hide()
            end)
        end
        optionRotate = rotate

        local function MakeOffsetSlider(name, x, y, lowValue, highValue, label, tooltip, read, write)
            local widget = CreateFrame("Slider", name, panel, "OptionsSliderTemplate")
            widget:SetPoint("TOPLEFT", x, y)
            widget:SetWidth(200)
            widget:SetMinMaxValues(lowValue, highValue)
            widget:SetValueStep(1)
            if widget.SetObeyStepOnDrag then
                widget:SetObeyStepOnDrag(true)
            end
            local lowText = _G[name .. "Low"]
            local highText = _G[name .. "High"]
            local offsetCaption = _G[name .. "Text"]
            if lowText then
                lowText:SetText(tostring(lowValue))
            end
            if highText then
                highText:SetText(tostring(highValue))
            end
            if offsetCaption then
                offsetCaption:SetText(label .. " " .. read())
            end
            widget:SetScript("OnValueChanged", function(self, value)
                if self._lock then
                    return
                end
                local snapped = Clamp(Snap(value, 1), lowValue, highValue)
                if math.abs(snapped - value) > 0.01 then
                    self._lock = true
                    self:SetValue(snapped)
                    self._lock = nil
                end
                write(snapped)
                if offsetCaption then
                    offsetCaption:SetText(label .. " " .. snapped)
                end
                RefreshAll()
            end)
            if GameTooltip then
                widget:SetScript("OnEnter", function(self)
                    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
                    GameTooltip:SetText(label, 1, 1, 1)
                    GameTooltip:AddLine(tooltip, 1, 0.82, 0, true)
                    GameTooltip:Show()
                end)
                widget:SetScript("OnLeave", function()
                    GameTooltip:Hide()
                end)
            end
            widget._lock = true
            widget:SetValue(read())
            widget._lock = nil
            return widget
        end

        optionOffsetX = MakeOffsetSlider(
            "PartyHatsOffsetXSlider", 248, -240, OFFSET_X_MIN, OFFSET_X_MAX,
            "Horizontal position",
            "Screen pixels from the normal spot. Positive is right. 0 is that spot. Hat size does not change this.",
            function()
                return db.offsetX
            end,
            function(value)
                db.offsetX = value
            end
        )
        optionOffsetY = MakeOffsetSlider(
            "PartyHatsOffsetYSlider", 248, -304, OFFSET_Y_MIN, OFFSET_Y_MAX,
            "Vertical position",
            "Screen pixels from the normal spot. Positive is up. 0 is that spot. Hat size does not change this.",
            function()
                return db.offsetY
            end,
            function(value)
                db.offsetY = value
            end
        )

        MakeButton(panel, "Reset position", 16, -358, function()
            db.offsetX = 0
            db.offsetY = 0
            Print("Position reset.")
            RefreshAll()
        end, 150, "Put the hat back on its normal spot.")

        local preview = panel:CreateFontString(nil, "ARTWORK", "GameFontNormal")
        preview:SetPoint("TOPLEFT", 16, -398)
        preview:SetText("Preview")

        local previewNote = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
        previewNote:SetPoint("TOPLEFT", preview, "BOTTOMLEFT", 0, -4)
        previewNote:SetWidth(460)
        previewNote:SetJustifyH("LEFT")
        previewNote:SetText("Try the effects without needing a group. Target a friendly player first.")

        local previewButton = 210
        MakeButton(panel, "Test hat on target", 16, -440, function()
            local problem = TargetPreviewProblem()
            if problem then
                Print(problem)
                return
            end
            db.testMode = not db.testMode
            Print(TestModeMessage(db.testMode))
            RefreshAll()
        end, previewButton, "Puts a hat on your current target so you can check size, style, and rotation. "
            .. "Target a friendly player with nameplates on. Click again to take it off.")
        MakeButton(panel, "Test level-up sparkle", 16, -470, function()
            TestEffect("levelup")
        end, previewButton, "Plays the level-up sparkle on your target. A hat is added for a moment if they do not already have one.")
        MakeButton(panel, "Test join confetti", 234, -470, function()
            TestEffect("join")
        end, previewButton, "Plays the join confetti on your target. A hat is added for a moment if they do not already have one.")

        panel.OnRefresh = function()
            RefreshOptions()
        end
        panel.refresh = panel.OnRefresh

        if Settings and Settings.RegisterCanvasLayoutCategory and Settings.RegisterAddOnCategory then
            local category = Settings.RegisterCanvasLayoutCategory(panel, DISPLAY_NAME)
            category.ID = DISPLAY_NAME
            Settings.RegisterAddOnCategory(category)
            if category.GetID then
                optionsCategoryID = category:GetID()
            else
                optionsCategoryID = DISPLAY_NAME
            end
        elseif InterfaceOptions_AddCategory then
            InterfaceOptions_AddCategory(panel)
            optionsCategoryID = DISPLAY_NAME
        end
    end)
    if not built then
        optionsPanel = nil
        local detail = ""
        if type(problem) == "string" then
            detail = " " .. problem:sub(1, 160)
        end
        Print(DISPLAY_NAME .. " options could not be created." .. detail)
        return
    end
    RefreshOptions()
end

local function OpenConfig()
    if InCombatLockdown and InCombatLockdown() then
        Print("Can't open options in combat.")
        return
    end
    if not optionsPanel then
        BuildOptions()
    end
    if not optionsPanel then
        Print("Open Game Menu, Interface, AddOns, and select " .. DISPLAY_NAME .. ".")
        return
    end
    RefreshOptions()
    if Settings and Settings.OpenToCategory then
        local id = optionsCategoryID or DISPLAY_NAME
        if pcall(Settings.OpenToCategory, id) or pcall(Settings.OpenToCategory, DISPLAY_NAME) then
            return
        end
        if InCombatLockdown and InCombatLockdown() then
            Print("Can't open options in combat.")
        else
            Print("Open Game Menu, Interface, AddOns, and select " .. DISPLAY_NAME .. ".")
        end
        return
    end
    if InterfaceOptionsFrame_OpenToCategory then
        -- Called twice so the old panel both selects the category and shows it.
        if pcall(InterfaceOptionsFrame_OpenToCategory, optionsPanel) then
            pcall(InterfaceOptionsFrame_OpenToCategory, optionsPanel)
            return
        end
        if InCombatLockdown and InCombatLockdown() then
            Print("Can't open options in combat.")
        else
            Print("Open Game Menu, Interface, AddOns, and select " .. DISPLAY_NAME .. ".")
        end
        return
    end
    Print("Open Game Menu, Interface, AddOns, and select " .. DISPLAY_NAME .. ".")
end

RefreshOptions = function()
    if not db or not optionsPanel then
        return
    end
    for i = 1, #optionChecks do
        local entry = optionChecks[i]
        entry.box._lock = true
        entry.box:SetChecked(entry.getter() and true or false)
        entry.box._lock = nil
    end
    if optionSlider then
        optionSlider._lock = true
        optionSlider:SetValue(db.scale)
        optionSlider._lock = nil
        local caption = _G["PartyHatsScaleSliderText"]
        if caption then
            caption:SetText("Hat size " .. FormatNumber(db.scale))
        end
    end
    if optionRotate then
        optionRotate._lock = true
        optionRotate:SetValue(db.rotation or 0)
        optionRotate._lock = nil
        local rotateCaption = _G["PartyHatsRotateSliderText"]
        if rotateCaption then
            rotateCaption:SetText("Rotation " .. FormatDegrees(db.rotation))
        end
    end
    if optionOffsetX then
        optionOffsetX._lock = true
        optionOffsetX:SetValue(db.offsetX or 0)
        optionOffsetX._lock = nil
        local xCaption = _G["PartyHatsOffsetXSliderText"]
        if xCaption then
            xCaption:SetText("Horizontal position " .. (db.offsetX or 0))
        end
    end
    if optionOffsetY then
        optionOffsetY._lock = true
        optionOffsetY:SetValue(db.offsetY or 0)
        optionOffsetY._lock = nil
        local yCaption = _G["PartyHatsOffsetYSliderText"]
        if yCaption then
            yCaption:SetText("Vertical position " .. (db.offsetY or 0))
        end
    end
    if optionStyleDrop and UIDropDownMenu_SetText then
        UIDropDownMenu_SetText(optionStyleDrop, StyleCaption())
    elseif optionStyleText then
        optionStyleText:SetText(StyleCaption())
    end
end

local function PrintHelp()
    Print("Hats on party nameplates. Friendly nameplates must be on (Shift+V).")
    Print("/partyhats or /ph opens the options panel. Every command below works with either.")
    Print("/partyhats on|off  -  toggle hats.  /partyhats status")
    Print("/partyhats scale <n>  -  hat size from 0.2 to 5. 1 matches the name text; default is 4.")
    Print("/partyhats rotate <degrees>  -  clockwise turn from -90 to 90, around the right side of the brim.")
    Print("/partyhats x <n>  -  horizontal screen pixels, -100 to 100. Positive is right.")
    Print("/partyhats y <n>  -  vertical screen pixels, -50 to 100. Positive is up.")
    Print("/partyhats pos reset  -  back to the default spot.")
    Print("/partyhats style party|santa|kitty|pirate|random  -  random rolls once per party.")
    Print("/partyhats leader on|off  -  gold hat for the party or raid leader (default on).")
    Print("/partyhats effects on|off  -  level-up sparkle and join confetti.")
    Print("/partyhats config  -  options panel.")
    Print("/partyhats test  -  hat your target. With leader gold on, that hat is gold.  test levelup  |  test join")
    Print("Debug: /partyhats debug lists nameplates and shows a texture test. debug hide clears it.")
end

local function SetToggle(option, command, label, arg)
    local value
    if arg == "" or arg == "toggle" then
        value = not db[option]
    elseif arg == "on" or arg == "1" then
        value = true
    elseif arg == "off" or arg == "0" then
        value = false
    else
        Print("Usage: /partyhats " .. command .. " on|off")
        return
    end
    db[option] = value
    Print(label .. (value and " on." or " off."))
    RefreshAll()
end

TestEffect = function(kind)
    local problem = TargetPreviewProblem()
    if problem then
        Print(problem)
        return
    end
    local token = FindToken("target")
    local plate = token and GetPlate(token)
    local temporary = not ShouldHat(token)
    if temporary then
        forceHat[token] = true
    end
    local hat = ShowOnPlate(token, plate)
    if not hat then
        forceHat[token] = nil
        Print("Couldn't place a hat on that nameplate.")
        return
    end
    local played
    if kind == "join" then
        played = pcall(PlayJoin, hat)
    else
        played = pcall(PlayLevel, hat)
    end
    if not played then
        Print("That effect isn't available on this client.")
    end
    if temporary then
        After(kind == "join" and 2.2 or 3.3, function()
            forceHat[token] = nil
            if not ShouldHat(token) then
                local current = GetPlate(token)
                if current then
                    ReleasePlate(current)
                end
            end
        end)
    end
end

local function HandleSlash(msg)
    InitDB()
    msg = Trim(msg or ""):lower()
    local cmd, rest = msg:match("^(%S*)%s*(.*)$")
    cmd = cmd or ""
    rest = Trim(rest or "")
    if cmd == "" then
        OpenConfig()
    elseif cmd == "toggle" then
        db.enabled = not db.enabled
        if not db.enabled then
            ReleaseAll()
        end
        Print(StatusText())
        RefreshAll()
    elseif cmd == "on" or cmd == "enable" then
        db.enabled = true
        Print(StatusText())
        RefreshAll()
    elseif cmd == "off" or cmd == "disable" then
        db.enabled = false
        ReleaseAll()
        Print(StatusText())
    elseif cmd == "status" then
        Print(StatusText())
    elseif cmd == "help" then
        PrintHelp()
    elseif cmd == "scale" or cmd == "size" then
        local number = tonumber(rest)
        if not number then
            Print("Hat size is " .. FormatNumber(db.scale) .. ". Default 4. Try /partyhats scale 1")
            return
        end
        db.scale = Clamp(number, 0.2, 5)
        Print("Hat size set to " .. FormatNumber(db.scale) .. ".")
        RefreshAll()
    elseif cmd == "rotate" then
        if rest == "" then
            Print("Rotation is " .. FormatDegrees(db.rotation) .. ". Positive is clockwise, from -90 to 90.")
            Print("Usage: /partyhats rotate <degrees>   or   /partyhats rotate reset")
            return
        end
        if rest == "reset" or rest == "default" then
            db.rotation = 0
            Print("Rotation reset to 0°.")
            RefreshAll()
            return
        end
        local degrees = tonumber(rest)
        if not degrees then
            Print("Usage: /partyhats rotate <degrees>   or   /partyhats rotate reset")
            return
        end
        db.rotation = math.floor(Clamp(degrees, ROTATION_MIN, ROTATION_MAX) + 0.5)
        Print("Rotation set to " .. FormatDegrees(db.rotation) .. ". Positive is clockwise.")
        RefreshAll()
    elseif cmd == "x" or cmd == "y" then
        local axis = cmd == "x" and "offsetX" or "offsetY"
        local lo = cmd == "x" and OFFSET_X_MIN or OFFSET_Y_MIN
        local hi = cmd == "x" and OFFSET_X_MAX or OFFSET_Y_MAX
        local label = cmd == "x" and "Horizontal" or "Vertical"
        local way = cmd == "x" and "Positive is right." or "Positive is up."
        if rest == "" then
            Print(label .. " position is " .. db[axis] .. ". " .. way)
            return
        end
        local number = tonumber(rest)
        if not number then
            Print("Usage: /partyhats " .. cmd .. " <pixels>")
            return
        end
        db[axis] = math.floor(Clamp(number, lo, hi) + 0.5)
        Print(label .. " position set to " .. db[axis] .. ". " .. way)
        RefreshAll()
    elseif cmd == "pos" or cmd == "position" then
        if rest == "reset" then
            db.offsetX = 0
            db.offsetY = 0
            Print("Position reset.")
            RefreshAll()
            return
        end
        Print("Position is " .. db.offsetX .. ", " .. db.offsetY .. ". /partyhats pos reset clears it.")
    elseif cmd == "style" then
        if rest == "" then
            Print(StatusText())
            Print("Styles: party, santa, kitty, pirate, random.")
            return
        end
        local picked = STYLE_ALIASES[rest]
        if not picked then
            Print("Unknown style. Use party, santa, kitty, pirate, or random.")
            return
        end
        ApplyStyle(picked, true)
    elseif cmd == "config" or cmd == "options" or cmd == "settings" then
        OpenConfig()
    elseif cmd == "debug" then
        if rest == "hide" then
            HideTextureTest()
        else
            DebugPlates()
        end
    elseif cmd == "leader" then
        SetToggle("showLeader", "leader", "Leader gold", rest)
    elseif cmd == "effects" or cmd == "effect" then
        SetToggle("effects", "effects", "Effects", rest)
    elseif cmd == "test" then
        if rest == "" or rest == "toggle" then
            db.testMode = not db.testMode
            Print(TestModeMessage(db.testMode))
            RefreshAll()
        elseif rest == "on" then
            db.testMode = true
            Print(TestModeMessage(true))
            RefreshAll()
        elseif rest == "off" then
            db.testMode = false
            Print(TestModeMessage(false))
            RefreshAll()
        elseif rest == "levelup" or rest == "level" then
            TestEffect("levelup")
        elseif rest == "join" or rest == "confetti" then
            TestEffect("join")
        else
            Print("Usage: /partyhats test [on|off|levelup|join]")
        end
    else
        PrintHelp()
    end
end

local function OnEnteringWorld()
    -- Hold join confetti across the load and for a short beat afterwards so a
    -- reload does not treat the current group as a room full of new people.
    suppressUntil = GetTime() + 2
    QuietSnapshot()
    RefreshAll()
    After(0.5, RefreshAll)
    After(1.5, RefreshAll)
    After(2.2, function()
        if db.style == "random" and not PlayerInGroup() then
            db.rolledStyle = nil
            RefreshAll()
        end
    end)
end

local rescanQueued = false
local function QueueRescan()
    if rescanQueued then
        return
    end
    rescanQueued = true
    After(0.2, function()
        rescanQueued = false
        RefreshAll()
        After(0.8, RefreshAll)
    end)
end

local eventFrame = CreateFrame("Frame")
eventFrame:RegisterEvent("ADDON_LOADED")
eventFrame:RegisterEvent("PLAYER_ENTERING_WORLD")
eventFrame:RegisterEvent("GROUP_ROSTER_UPDATE")
eventFrame:RegisterEvent("NAME_PLATE_UNIT_ADDED")
eventFrame:RegisterEvent("NAME_PLATE_UNIT_REMOVED")
eventFrame:RegisterEvent("PARTY_LEADER_CHANGED")
eventFrame:RegisterEvent("PLAYER_TARGET_CHANGED")
eventFrame:RegisterEvent("UNIT_LEVEL")
eventFrame:RegisterEvent("PLAYER_REGEN_ENABLED")
eventFrame:SetScript("OnEvent", function(_, event, arg1)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            InitDB()
            BuildOptions()
        end
        return
    end
    if not ready then
        return
    end
    if event == "PLAYER_ENTERING_WORLD" then
        OnEnteringWorld()
    elseif event == "GROUP_ROSTER_UPDATE" then
        OnRoster()
    elseif event == "NAME_PLATE_UNIT_ADDED" then
        if arg1 then
            -- Cancel a removal queued for this token. Blizzard reuses nameplateN
            -- and can deliver REMOVED after the next ADDED.
            removeSerial[arg1] = (removeSerial[arg1] or 0) + 1
            local plate = GetPlate(arg1)
            if plate and ShouldHat(arg1) then
                ShowOnPlate(arg1, plate)
            end
        end
        QueueRescan()
    elseif event == "NAME_PLATE_UNIT_REMOVED" then
        if arg1 then
            local unit = arg1
            removeSerial[unit] = (removeSerial[unit] or 0) + 1
            local serial = removeSerial[unit]
            local plate = tokenToPlate[unit]
            After(0, function()
                if removeSerial[unit] ~= serial then
                    return
                end
                local live = GetPlate(unit)
                if live and live ~= plate then
                    -- This token was handed to a new frame. Drop the old hat only.
                    if plate and hatsByPlate[plate] then
                        ReleasePlate(plate)
                    end
                    return
                end
                if live and Shown(live) then
                    return
                end
                if plate and hatsByPlate[plate] and tokenByPlate[plate] == unit then
                    ReleasePlate(plate)
                elseif tokenToPlate[unit] == plate then
                    tokenToPlate[unit] = nil
                end
            end)
        end
    elseif event == "PARTY_LEADER_CHANGED" or event == "PLAYER_TARGET_CHANGED" or event == "PLAYER_REGEN_ENABLED" then
        RefreshAll()
    elseif event == "UNIT_LEVEL" then
        OnUnitLevel(arg1, false)
    end
end)

SLASH_PARTYHATS1 = "/partyhats"
SLASH_PARTYHATS2 = "/ph"
SlashCmdList.PARTYHATS = HandleSlash

-- Plates that leave the screen and come back do not always deliver a usable
-- NAME_PLATE_UNIT_ADDED. A short scan puts the hat back without replaying join.
if C_Timer and C_Timer.NewTicker then
    C_Timer.NewTicker(0.5, function()
        RescanPlates()
    end)
else
    local watch = CreateFrame("Frame")
    local elapsed = 0
    watch:SetScript("OnUpdate", function(_, dt)
        elapsed = elapsed + (dt or 0)
        if elapsed < 0.5 then
            return
        end
        elapsed = 0
        RescanPlates()
    end)
end
