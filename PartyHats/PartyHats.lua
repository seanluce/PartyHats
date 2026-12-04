-- PartyHats: a cone or Santa hat on each party nameplate.
--
-- The Blizzard plate is never resized, restacked, or shown/hidden. This addon
-- only parents its own frame to the plate and reads a few child widgets to
-- find the left edge. Forbidden plates (friendly nameplates inside instances)
-- are skipped.

local ADDON = "PartyHats"
local MEDIA = "Interface\\AddOns\\PartyHats\\media\\"

-- Scale 1 draws the hat about as tall as the name text. The saved default is
-- 0.75, which is 25% smaller. VISIBLE is the opaque fraction of hat_*.tga
-- (tools/generate_hats.py). BOTTOM_INSET tucks the transparent footer so the
-- brim sits on the nameplate corner.
local VISIBLE = 0.90
local BOTTOM_INSET = 0.08
local TILT_NUDGE = 0.12

-- Styles are a registry. Add a key, point it at textures in media/, and
-- /partyhats style random will pick it up. "random" is a mode, not an entry.
local STYLES = {
    party = {
        label = "Party",
        hats = {
            MEDIA .. "party_red_gold",
            MEDIA .. "party_teal_white",
            MEDIA .. "party_purple_orange",
            MEDIA .. "party_green_yellow",
        },
    },
    christmas = {
        label = "Christmas",
        hats = {
            MEDIA .. "xmas_red_white",
            MEDIA .. "xmas_green_white",
            MEDIA .. "xmas_elf",
            MEDIA .. "xmas_gold_white",
        },
    },
}

local LEADER_TEXTURE = MEDIA .. "leader_overlay"
local SPARKLE_TEXTURE = MEDIA .. "sparkle"
local CONFETTI_TEXTURE = MEDIA .. "confetti"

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
    random = "random",
    roll = "random",
}

local DEFAULTS = {
    enabled = true,
    scale = 0.75,
    testMode = false,
    style = "party",
    showLeader = true,
    effects = true,
    showSelf = true,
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
local pool = {}

local function Print(msg)
    if DEFAULT_CHAT_FRAME then
        DEFAULT_CHAT_FRAME:AddMessage("|cff7ec8ffPartyHats|r: " .. msg)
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

local function IsLeader(unit)
    if not db.showLeader then
        return false
    end
    local fn = UnitIsGroupLeader or UnitIsPartyLeader
    if not fn then
        return false
    end
    local ok, result = pcall(fn, unit)
    if not ok or Secret(result) then
        return false
    end
    return result and true or false
end

local function ShouldHat(unit)
    if not Exists(unit) then
        return false
    end
    if SafeIsUnit(unit, "player") then
        if not db.showSelf then
            return false
        end
        if not db.enabled then
            return forceHat[unit] and true or false
        end
        return true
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
    return PartySlot(unit) ~= nil
end

local function VariantIndex(unit)
    local style = STYLES[ResolvedStyle()]
    local count = style and #style.hats or 1
    if count < 1 then
        return 1
    end
    local slot = PartySlot(unit)
    if not slot then
        return 1
    end
    return ((slot - 1) % count) + 1
end

local function GetPlate(unit)
    if not C_NamePlate or not C_NamePlate.GetNamePlateForUnit then
        return nil
    end
    local ok, plate = pcall(C_NamePlate.GetNamePlateForUnit, unit)
    if not ok or not plate then
        return nil
    end
    if plate.IsForbidden then
        local allowed, forbidden = pcall(plate.IsForbidden, plate)
        if not allowed or forbidden then
            return nil
        end
    end
    return plate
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

local function AnchorOf(plate)
    local unitFrame = UnitFrameOf(plate)
    if not unitFrame then
        return plate
    end
    local bar = unitFrame.healthBar
    if Shown(bar) and WidgetWidth(bar) > 1 then
        return bar
    end
    if Shown(unitFrame.HealthBarsContainer) then
        return unitFrame.HealthBarsContainer
    end
    if Shown(unitFrame.name) then
        return unitFrame.name
    end
    return unitFrame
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
    if (unit:match("^nameplate%d+$") or unit == "player") and GetPlate(unit) then
        return unit
    end
    for i = 1, 40 do
        local token = "nameplate" .. i
        if Exists(token) and SafeIsUnit(token, unit) then
            return token
        end
    end
    if SafeIsUnit(unit, "player") and GetPlate("player") then
        return "player"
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

local function CreateHat()
    local outer = CreateFrame("Frame", nil, UIParent)
    outer:SetSize(24, 24)
    local inner = CreateFrame("Frame", nil, outer)
    inner:SetAllPoints(outer)
    local icon = inner:CreateTexture(nil, "ARTWORK")
    icon:SetAllPoints(inner)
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

local function Acquire(plate)
    local hat = table.remove(pool)
    if not hat then
        hat = CreateHat()
    end
    local ok = pcall(hat.outer.SetParent, hat.outer, plate)
    if not ok then
        pool[#pool + 1] = hat
        return nil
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
    tokenByPlate[plate] = nil
    hat.token = nil
    hat.plate = nil
    Bump(hat)
    ResetInner(hat)
    StopFX(hat)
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

local function PlaceHat(hat, plate)
    local anchor = AnchorOf(plate)
    local size = HatSize(plate)
    hat.outer:SetSize(size, size)
    hat.outer:ClearAllPoints()
    local x = size * TILT_NUDGE
    local y = -size * BOTTOM_INSET
    local ok = pcall(hat.outer.SetPoint, hat.outer, "BOTTOM", anchor, "TOPLEFT", x, y)
    if not ok then
        pcall(hat.outer.SetPoint, hat.outer, "BOTTOM", plate, "TOPLEFT", x, y)
    end
    local levelOK, level = pcall(plate.GetFrameLevel, plate)
    if levelOK and type(level) == "number" and not Secret(level) then
        pcall(hat.outer.SetFrameLevel, hat.outer, level + 6)
    end
end

local function ApplyLook(hat, unit)
    local style = STYLES[ResolvedStyle()]
    local index = VariantIndex(unit)
    hat.icon:SetTexture(style.hats[index] or style.hats[1])
    if IsLeader(unit) then
        hat.leader:Show()
    else
        hat.leader:Hide()
    end
end

local function ShowOnPlate(unit, plate)
    Bind(unit, plate)
    local hat = hatsByPlate[plate]
    local fresh = false
    if not hat then
        hat = Acquire(plate)
        if not hat then
            return nil
        end
        hatsByPlate[plate] = hat
        fresh = true
    end
    hat.token = unit
    hat.plate = plate
    PlaceHat(hat, plate)
    ApplyLook(hat, unit)
    hat.outer:Show()
    local guid = PlainGUID(unit)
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

local function RefreshAll()
    if not ready then
        return
    end
    local seen = {}
    for i = 1, 40 do
        local token = "nameplate" .. i
        if Exists(token) then
            local plate = GetPlate(token)
            if plate then
                seen[plate] = true
                if ShouldHat(token) then
                    ShowOnPlate(token, plate)
                else
                    ReleasePlate(plate)
                end
            end
        end
    end
    local playerPlate = GetPlate("player")
    if playerPlate then
        seen[playerPlate] = true
        if ShouldHat("player") then
            ShowOnPlate("player", playerPlate)
        else
            ReleasePlate(playerPlate)
        end
    end
    local stale = {}
    for plate in pairs(hatsByPlate) do
        if not seen[plate] then
            stale[#stale + 1] = plate
        end
    end
    for i = 1, #stale do
        ReleasePlate(stale[i])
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
    if SafeIsUnit(unit, "player") and not db.showSelf then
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
    for key, value in pairs(DEFAULTS) do
        if PartyHatsDB[key] == nil then
            PartyHatsDB[key] = value
        end
    end
    if type(PartyHatsDB.scale) ~= "number" then
        PartyHatsDB.scale = DEFAULTS.scale
    end
    PartyHatsDB.scale = Clamp(PartyHatsDB.scale, 0.2, 3)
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
        "%s. Style: %s%s. Scale: %s. Leader mark: %s. Effects: %s. Self: %s. Test mode: %s.",
        db.enabled and "On" or "Off",
        style,
        detail,
        FormatNumber(db.scale),
        db.showLeader and "on" or "off",
        db.effects and "on" or "off",
        db.showSelf and "on" or "off",
        db.testMode and "on" or "off"
    )
end

local function PrintHelp()
    Print("Hats on party nameplates. Friendly nameplates must be on (Shift+V).")
    Print("/partyhats on|off  -  toggle hats.  /partyhats status")
    Print("/partyhats scale <n>  -  size. 1 matches the name text; default is 0.75.")
    Print("/partyhats style party|christmas|random  -  random rolls once per party.")
    Print("/partyhats leader on|off  -  gold star on the group leader (default on).")
    Print("/partyhats effects on|off  -  level-up sparkle and join confetti.")
    Print("/partyhats self on|off  -  your own nameplate (default on).")
    Print("/partyhats test  -  also hat your target.  test levelup  |  test join")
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

local function TestEffect(kind)
    if not Exists("target") then
        Print("Target a unit with a visible nameplate first.")
        return
    end
    if SafeIsUnit("target", "player") and not db.showSelf then
        Print("Self hats are off. /partyhats self on to hat yourself.")
        return
    end
    local token = FindToken("target")
    if not token then
        Print("No nameplate on your target. Turn nameplates on with Shift+V.")
        return
    end
    local plate = GetPlate(token)
    if not plate then
        Print("That nameplate can't be decorated. Instances block friendly plates.")
        return
    end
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
    if cmd == "" or cmd == "toggle" then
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
            Print("Scale is " .. FormatNumber(db.scale) .. ". Default 0.75. Try /partyhats scale 1")
            return
        end
        db.scale = Clamp(number, 0.2, 3)
        Print("Scale set to " .. FormatNumber(db.scale) .. ".")
        RefreshAll()
    elseif cmd == "style" then
        if rest == "" then
            Print(StatusText())
            Print("Styles: party, christmas, random.")
            return
        end
        local picked = STYLE_ALIASES[rest]
        if not picked then
            Print("Unknown style. Use party, christmas, or random.")
            return
        end
        db.style = picked
        if picked == "random" then
            if PlayerInGroup() then
                db.rolledStyle = RollStyle()
                AnnounceRoll()
            else
                db.rolledStyle = nil
                Print("Random style. A hat is picked the next time a party forms.")
            end
        else
            Print("Style set to " .. STYLES[picked].label .. ".")
        end
        RefreshAll()
    elseif cmd == "leader" then
        SetToggle("showLeader", "leader", "Leader mark", rest)
    elseif cmd == "effects" or cmd == "effect" then
        SetToggle("effects", "effects", "Effects", rest)
    elseif cmd == "self" then
        SetToggle("showSelf", "self", "Self hat", rest)
    elseif cmd == "test" then
        if rest == "" or rest == "toggle" then
            db.testMode = not db.testMode
            Print("Test mode " .. (db.testMode and "on. Your target gets a hat." or "off."))
            RefreshAll()
        elseif rest == "on" then
            db.testMode = true
            Print("Test mode on. Your target gets a hat.")
            RefreshAll()
        elseif rest == "off" then
            db.testMode = false
            Print("Test mode off.")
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
    After(2.2, function()
        if db.style == "random" and not PlayerInGroup() then
            db.rolledStyle = nil
            RefreshAll()
        end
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
eventFrame:RegisterEvent("PLAYER_LEVEL_UP")
eventFrame:RegisterEvent("PLAYER_REGEN_ENABLED")
eventFrame:SetScript("OnEvent", function(_, event, arg1)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            InitDB()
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
        if arg1 and ShouldHat(arg1) then
            local plate = GetPlate(arg1)
            if plate then
                ShowOnPlate(arg1, plate)
            end
        end
    elseif event == "NAME_PLATE_UNIT_REMOVED" then
        if arg1 then
            local plate = tokenToPlate[arg1]
            tokenToPlate[arg1] = nil
            if plate and tokenByPlate[plate] == arg1 then
                ReleasePlate(plate)
            end
        end
    elseif event == "PARTY_LEADER_CHANGED" or event == "PLAYER_TARGET_CHANGED" or event == "PLAYER_REGEN_ENABLED" then
        RefreshAll()
    elseif event == "UNIT_LEVEL" then
        OnUnitLevel(arg1, false)
    elseif event == "PLAYER_LEVEL_UP" then
        OnUnitLevel("player", true)
    end
end)

SLASH_PARTYHATS1 = "/partyhats"
SlashCmdList.PARTYHATS = HandleSlash
