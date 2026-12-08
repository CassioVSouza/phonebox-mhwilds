-- PhoneBox x Monster Hunter Wilds exporter (REFramework script)
-- Install: copy to <MonsterHunterWilds>/reframework/autorun/phonebox_mhw.lua
-- Writes <MonsterHunterWilds>/reframework/data/phonebox_mhw.json 10x/second; the bridge forwards it to PhoneBox.
-- If a game update renames something, that read fails alone: the failure is listed in the file's "warn" field
-- (the widgets show it) and logged once as "[phonebox] <what>: <error>" in the REFramework log.
local DEBUG = false   -- true = also log the field/method names of the game objects we read (for developers)

local OUT = "phonebox_mhw.json"
local INTERVAL = 0.1
local last = 0
local errs = {}
local small_cache, small_last = {}, 0

local enum_cache = {}
local function enum_name(typename, value)
    local m = enum_cache[typename]
    if not m then
        m = {}
        local td = sdk.find_type_definition(typename)
        if td then
            for _, f in ipairs(td:get_fields()) do
                if f:is_static() then
                    local ok, v = pcall(function() return f:get_data(nil) end)
                    if ok and v ~= nil then m[v] = f:get_name() end
                end
            end
        end
        enum_cache[typename] = m
    end
    return m[value]
end


-- a read that keeps failing for ~2 s (20 samples in a row) is reported in the file's "warn" field
local seen_tick, fails, warn_msg = {}, {}, {}
local function note(k, e)
    seen_tick[k] = true
    warn_msg[k] = tostring(e):sub(1, 90)
    if not errs[k] then errs[k] = true; log.info("[phonebox] " .. k .. ": " .. tostring(e)) end
end
local function warn_snapshot()
    local out = {}
    for k in pairs(seen_tick) do fails[k] = (fails[k] or 0) + 1 end
    for k in pairs(fails) do if not seen_tick[k] then fails[k] = nil end end
    seen_tick = {}
    for k, n in pairs(fails) do if n >= 20 then out[k] = warn_msg[k] end end
    return out
end

local function xyz(v) return { v.x, v.y, v.z } end

local function obj_pos(gameobj)
    local tr = gameobj:call("get_Transform")
    local p = tr:call("get_Position")
    local yaw = nil
    local ok, e = pcall(function() return tr:call("get_EulerAngle") end)
    if ok and e then yaw = e.y end
    local fwd = nil
    local okf, az = pcall(function() return tr:call("get_AxisZ") end)
    if okf and az then fwd = { az.x, az.z } end
    return xyz(p), yaw, fwd
end


-- ---- player status (health, stamina, weapon) ----
local function try(f) local ok, v = pcall(f); if ok then return v end return nil end


-- The mantle controller is not reachable from the character, so remember it when the game updates it
-- (same trick public mods use: hook updateMain and keep the one whose hunter is the master player).
local mantle_ctrl = nil
pcall(function()
    local m = sdk.find_type_definition("app.mcActiveSkillController"):get_method("updateMain")
    sdk.hook(m, function(args)
        local o = sdk.to_managed_object(args[2])
        if o and try(function() return o:get_field("_Hunter"):call("get_IsMaster") end) == true then mantle_ctrl = o end
    end)
end)

-- logs fields/methods whose names match, walking up the type hierarchy; runs once per label
local probed = {}
local function probe(label, obj, pats, force)
    if not (DEBUG or force) or probed[label] or obj == nil then return end
    probed[label] = true
    local ok, td = pcall(function() return obj:get_type_definition() end)
    if not ok or not td then return end
    local fl, ml = {}, {}
    local t, depth = td, 0
    while t and depth < 6 do
        pcall(function()
            for _, f in ipairs(t:get_fields()) do
                local n = f:get_name()
                for _, p in ipairs(pats) do if n:lower():find(p) then fl[#fl+1] = t:get_name() .. "." .. n; break end end
            end
            for _, m in ipairs(t:get_methods()) do
                local n = m:get_name()
                for _, p in ipairs(pats) do if n:lower():find(p) then ml[#ml+1] = n; break end end
            end
        end)
        t = try(function() return t:get_parent_type() end); depth = depth + 1
    end
    log.info("[phonebox] probe " .. label .. " type=" .. td:get_full_name() .. " fields=" .. table.concat(fl, ",") .. " methods=" .. table.concat(ml, ","))
end


-- numeric fields of an object (walks parent types); arrays/lists of numbers are returned as arrays
local function num_fields(obj)
    local out = {}
    if obj == nil then return out end
    local ok, td = pcall(function() return obj:get_type_definition() end)
    if not ok or not td then return out end
    local t, depth = td, 0
    while t and depth < 6 do
        pcall(function()
            for _, f in ipairs(t:get_fields()) do
                local n = f:get_name()
                if not f:is_static() then
                    local okv, v = pcall(function() return obj:get_field(n) end)
                    if okv and v ~= nil then
                        local tv = type(v)
                        if tv == "number" or tv == "boolean" then out[n] = v
                        elseif tv == "userdata" then
                            pcall(function()
                                local sz = v:call("get_Count") or v:get_size()
                                if sz and sz > 0 and sz <= 12 then
                                    local arr = {}
                                    for i = 0, sz - 1 do
                                        local el = v:call("get_Item", i)
                                        if type(el) == "number" then arr[#arr+1] = el else arr = nil; break end
                                    end
                                    if arr then out[n] = arr end
                                end
                            end)
                        end
                    end
                end
            end
        end)
        t = try(function() return t:get_parent_type() end); depth = depth + 1
    end
    return out
end

local probe_extras   -- defined further down
local function player_status(pl)
    local ch = pl:call("get_Character")
    local st = ch:call("get_HunterStatus")
    local o = {}
    local health = st:get_field("_Health")
    local hm = health:get_field("<HealthMgr>k__BackingField")
    o.hp = try(function() return hm:call("get_Health") end)
    o.maxhp = try(function() return hm:call("get_MaxHealth") end)
    o.red = try(function() return health:get_field("_RedHealth") end)
    local stam = try(function() return st:get_field("_Stamina") end)
    if stam then
        o.stamina = try(function() return stam:call("get_Stamina") end)
        o.maxstamina = try(function() return stam:call("get_MaxStamina") end)
        probe("stamina", stam, { "stamina" })
    end
    pcall(probe_extras, ch, pl)
    -- slinger ammo
    local sa = try(function() return ch:get_field("_SlingerAmmo") end)
    if sa then
        local at = try(function() return sa:call("get_AmmoType") end)
        local rt = try(function() return sa:call("get_ReserveAmmoType") end)
        o.sl = {
            type = at ~= nil and (enum_name("app.HunterDef.SLINGER_AMMO_TYPE", at) or tostring(at)) or nil,
            num = try(function() return sa:call("get_AmmoNum") end),
            rtype = rt ~= nil and (enum_name("app.HunterDef.SLINGER_AMMO_TYPE", rt) or tostring(rt)) or nil,
        }
    end
    -- mantles
    pcall(function()
        local ctrl = mantle_ctrl
        if ctrl == nil then return end
        local arr = ctrl:get_field("_ActiveSkills")
        o.mantles = {}
        local n = 0
        for _, mt in pairs(arr) do
            n = n + 1
            if n > 4 then break end
            if mt then
                probe("mantle", mt, { "" }, true)
                o.mantles[#o.mantles+1] = {
                    use = try(function() return mt:call("get_IsUse") end),
                    timer = try(function() return mt:call("get_Timer") end),
                    max = try(function() return mt:call("get_MaxEffectiveTime") end),
                    f = num_fields(mt),
                }
            end
        end
    end)
    -- food (meal) bonus
    pcall(function()
        local me = st:get_field("_MealEffect")
        if me == nil then return end
        local inner = try(function() return me:get_field("_MealEffect") end)
        local function both(getter) return try(function() return me:call(getter) end) or (inner and try(function() return inner:call(getter) end)) end
        probe("meal", me, { "" }, true)
        o.meal = {
            active = try(function() return me:get_field("_IsEffectActive") end),
            timer_on = try(function() return me:get_field("_IsTimerActive") end),
            timer = try(function() return me:get_field("_DurationTimer") end) or both("get_DurationTimer"),
            max = try(function() return me:get_field("_TimerMax") end),
            hp = both("get_MaxHealthAdd"), st = both("get_MaxStaminaAdd"), atk = both("get_AttackAdd"), def = both("get_DefenceAdd"),
            guts = (both("get_IsActiveGuts_L") == true) and "L" or ((both("get_IsActiveGuts_S") == true) and "S" or nil),
            coolhot = both("get_IsActiveCoolHot"),
        }
    end)
    -- palico (cat)
    pcall(function()
        local om = sdk.get_managed_singleton("app.OtomoManager")
        local info = try(function() return om:call("getMasterOtomoInfo") end) or try(function() return om:call("getMasterOtomoInfo", 0) end)
        if info then
            probe("otomoinfo", info, { "" })
            local ctx = try(function() return info:get_field("<Context>k__BackingField") end)
            if ctx then probe("otomoctx", ctx, { "" }) end
            local chara = ctx and try(function() return ctx:get_field("_Chara") end)
            local hm = chara and try(function() return chara:call("get_HealthManager") end)
            if hm then
                o.cat = { hp = try(function() return hm:call("get_Health") end), maxhp = try(function() return hm:call("get_MaxHealth") end) }
            end
        end
    end)
    o.hf = num_fields(health)
    if stam then
        o.sf = num_fields(stam)
        o.stotal = try(function() return stam:call("get_StaminaTotal") end)
        o.smaxtotal = try(function() return stam:call("get_MaxStaminaTotal") end)
        o.stough = try(function() return stam:call("get_StaminaTough") end)
        o.smaxtough = try(function() return stam:call("get_MaxStaminaTough") end)
    end
    o.weapon = try(function() return enum_name("app.WeaponDef.TYPE", ch:call("get_WeaponType")) end)
    local wh = try(function() return ch:call("get_WeaponHandling") end)
    local function stat(field, getters)
        local raw = try(function() return st:get_field(field) end)
        if type(raw) == "number" then return raw end
        if raw ~= nil then
            for _, g in ipairs(getters) do
                local x = try(function() return raw:call(g) end)
                if type(x) == "number" then return x end
            end
        end
        return nil
    end
    o.atk = stat("_AttackPower", { "get_CurrentAttackPower", "get_WeaponAttackPower" })
    o.def = stat("_DefencePower", { "get_CurrentDefencePower" })
    o.crit = stat("_CriticalRate", { "get_CurrentCriticalRate", "get_WeaponCritical" })
    local kire = try(function() return wh:get_field("_Kireaji") end)
    if kire then
        probe("kireaji", kire, { "" })
        o.kire = num_fields(kire)
        o.kv = try(function() return kire:call("get_CurrentValue") end)
        o.kt = try(function() return kire:call("get_CurrentType") end)
        o.kmax = try(function() return kire:call("get_MaxKireajiType") end)
        o.krate = try(function() return kire:call("get_CurrentRate") end)
    end
    local ib = try(function() return st:get_field("_ItemBuff") end)
    if ib then
        probe("itembuff", ib, { "" })
        o.buff = num_fields(ib)
    end
    probe("weaponhandling", wh, { "kirea", "sharp", "gauge", "rank", "level", "durab" })
    probe("health", health, { "health", "red", "max" })
    probe("hunterstatus", st, { "attack", "defen", "affin", "crit", "buff" })
    return o
end


-- ---- current quest + target monsters (refreshed once a second) ----
local quest_cache, quest_last, target_addrs, target_count = nil, -10, {}, 0

local function list_items(list, maxn)
    local out = {}
    if list == nil then return out end
    local cnt = try(function() return list:call("get_Count") end)
    if type(cnt) == "number" then
        for i = 0, math.min(cnt, maxn) - 1 do out[#out+1] = try(function() return list:call("get_Item", i) end) end
        return out
    end
    for i = 0, maxn - 1 do
        local v = try(function() return list[i] end)
        if v == nil then break end
        out[#out+1] = v
    end
    return out
end

local function message_text(guid)
    if guid == nil then return nil end
    local msg = sdk.find_type_definition("via.gui.message")
    local get = msg and msg:get_method("get(System.Guid)")
    local v = get and try(function() return get:call(nil, guid) end)
    if v ~= nil then return tostring(v) end
    return nil
end

local function refresh_quest()
    local q = { active = false }
    target_addrs, target_count = {}, 0
    local mm = try(function() return sdk.get_managed_singleton("app.MissionManager") end)
    if mm then
        q.active = try(function() return mm:call("get_IsActiveQuest") end) or false
        local aqd = try(function() return mm:call("get_ActiveQuestData") end)
        if aqd then
            local id = try(function() return aqd:call("getTargetEmId") end)
            if id ~= nil then
                q.target_em = enum_name("app.EnemyDef.ID", id)
                local ed = sdk.find_type_definition("app.EnemyDef")
                local nm = ed and ed:get_method("EnemyName(app.EnemyDef.ID)")
                local guid = nm and try(function() return nm:call(nil, id) end)
                q.name = message_text(guid)
            end
            q.capture = try(function() return aqd:call("isClearConditionCapture") end)
            q.kill = try(function() return aqd:call("isClearConditionKill") end)
            q.lv = try(function() return aqd:call("getQuestLv") end)
            q.limit = try(function() return aqd:call("getTimeLimit") end)
        end
        local dir = try(function() return mm:call("get_QuestDirector") end)
        if dir then q.limit_dir = try(function() return dir:call("getActiveTimeLimit") end) end
    end
    local QU = sdk.find_type_definition("app.QuestUtil")
    if QU then
        local gt = QU:get_method("getTargetText()")
        local t = gt and try(function() return gt:call(nil) end)
        if t ~= nil then q.text = tostring(t) end
        local gl = QU:get_method("getActiveQuestTargetBossList()")
        local keys = gl and try(function() return gl:call(nil) end)
        local Taku = sdk.find_type_definition("app.TargetAccessKeyUtil")
        local ge = Taku and Taku:get_method("getEnemyCharacter(app.TARGET_ACCESS_KEY, System.Boolean)")
        if keys and ge then
            for _, key in ipairs(list_items(keys, 8)) do
                local enemy = try(function() return ge:call(nil, key, true) end)
                local ctx = enemy and try(function() return enemy:get_field("_Context") end)
                local addr = ctx and try(function() return ctx:get_address() end)
                if addr then target_addrs[addr] = true; target_count = target_count + 1 end
            end
        end
    end
    q.targets = target_count
    quest_cache = q
end


-- ---- environment: in-game time and weather (refreshed once a second) ----
local env_cache, env_last = nil, -10
local function refresh_env()
    local e = {}
    local env = try(function() return sdk.get_managed_singleton("app.EnvironmentManager") end)
    if env then
        e.zone = try(function() return env:call("getTimeZone", 0) end)
        e.hour = try(function() return env:call("get_HourCache") end) or try(function() return env:get_field("HourCache") end) or try(function() return env:call("HourCache") end)
        e.minute = try(function() return env:call("get_MinuteCache") end) or try(function() return env:get_field("MinuteCache") end) or try(function() return env:call("MinuteCache") end)
        probe("environment", env, { "hour", "minute", "time", "weather", "zone" })
    end
    local wm = try(function() return sdk.get_managed_singleton("ace.WeatherManager") end)
    if wm then
        e.weather = try(function() return wm:call("get_CurrentWeatherName") end)
        if e.weather ~= nil then e.weather = tostring(e.weather) end
        probe("weathermgr", wm, { "weather", "current" })
    end
    env_cache = e
end

-- one-time probes for the things we have not mapped yet (cat, slinger ammo, mantles)
probe_extras = function(ch, pl)
    probe("character", ch, { "activeskill", "mantle", "slinger", "otomo", "buddy", "palico", "seikret", "ammo" })
    probe("playerinfo", pl, { "otomo", "buddy", "palico", "supportcharacter" })
    local om = try(function() return sdk.get_managed_singleton("app.OtomoManager") end)
    if om then probe("otomomgr", om, { "master", "health", "otomo", "hp", "info" }) end
    local sl = try(function() return ch:get_field("_SlingerAmmo") end)
    if sl then probe("slingerammo", sl, { "" }) end
end

local function sample()
    local out = { t = os.time(), player = nil, monsters = {}, area = nil }
    if os.clock() - quest_last > 1.0 then quest_last = os.clock(); local okq, eq = pcall(refresh_quest); if not okq then note("quest", eq) end end
    out.quest = quest_cache
    out.warn = warn_snapshot()
    if os.clock() - env_last > 1.0 then env_last = os.clock(); local oke, ee = pcall(refresh_env); if not oke then note("env", ee) end end
    out.env = env_cache

    local pm = sdk.get_managed_singleton("app.PlayerManager")
    if pm then
        local ok, err = pcall(function()
            local pl = pm:call("getMasterPlayer")
            if pl == nil then return end
            local go = pl:get_field("<Object>k__BackingField")
            local pos, yaw, fwd = obj_pos(go)
            out.player = { pos = pos, yaw = yaw, fwd = fwd }
            local okS, st = pcall(player_status, pl)
            if okS then out.status = st else note("status", st) end
        end)
        if not ok then note("player", err) end
    end

    pcall(function()
        local cam = sdk.get_primary_camera()
        local az = cam:call("get_GameObject"):call("get_Transform"):call("get_AxisZ")
        out.cam = { axisz = { az.x, az.z } }   -- RE Engine cameras look along -Z; the widget flips the sign
    end)

    pcall(function()
        local mf = sdk.get_managed_singleton("app.MasterFieldManager")
        local st = mf:call("get_CurrentStage")
        out.stage = enum_name("app.FieldDef.STAGE", st) or tostring(st)
    end)

    local em = sdk.get_managed_singleton("app.EnemyManager")
    if em then
        local ok, err = pcall(function()
            local arr = em:get_field("_EnemyList"):get_field("_RawArray")
            out.dbg = out.dbg or {}
            out.dbg.count = arr:get_size()
            local do_small = (os.clock() - small_last) >= 1.0
            if do_small then small_last = os.clock(); small_cache = {} end
            for i = 0, arr:get_size() - 1 do
                local info = arr:get_element(i)
                local holder = info and info:get_field("<Context>k__BackingField")
                local chara = holder and holder:get_field("_Chara")
                if chara then
                    local maxhp, hp
                    pcall(function()
                        local hm = chara:call("get_HealthManager")
                        maxhp = hm:call("get_MaxHealth"); hp = hm:call("get_Health")
                    end)
                    local big = (maxhp == nil) or maxhp > 1000
                    if big or do_small then
                        local m = { id = i, hp = hp, maxhp = maxhp }
                        pcall(function()
                            local eid = holder:get_field("_Em"):call("get_EmID")
                            m.em = enum_name("app.EnemyDef.ID", eid) or tostring(eid)
                        end)
                        local addr = try(function() return holder:get_address() end)
                        if addr and target_addrs[addr] then m.target = true
                        elseif target_count == 0 and quest_cache and quest_cache.target_em and m.em == quest_cache.target_em then m.target = true end
                        local go
                        for _, f in ipairs({
                            function() return chara:call("get_GameObject") end,
                            function() return info:get_field("<Object>k__BackingField") end,
                            function() return info:call("get_GameObject") end,
                        }) do
                            local okg, g = pcall(f)
                            if okg and g then go = g; break end
                        end
                        if go then
                            local okp, perr = pcall(function() m.pos = obj_pos(go) end)
                            if not okp then note("monster_pos", perr) end
                        end
                        if m.pos then
                            if big then table.insert(out.monsters, m)
                            else
                                m.hp = nil; m.maxhp = nil
                                table.insert(small_cache, m)
                            end
                        end
                    end
                end
            end
            -- nearest small ones only (within 350 m, at most 80)
            if out.player then
                local p = out.player.pos
                local near = {}
                for _, m in ipairs(small_cache) do
                    local dx, dz = m.pos[1] - p[1], m.pos[3] - p[3]
                    local d2 = dx*dx + dz*dz
                    if d2 < 350*350 then near[#near+1] = { d2 = d2, m = m } end
                end
                table.sort(near, function(a, b) return a.d2 < b.d2 end)
                out.small = {}
                for i = 1, math.min(80, #near) do out.small[i] = near[i].m end
            end
        end)
        if not ok then note("monsters", err) end
    end
    return out
end

re.on_frame(function()
    local now = os.clock()
    if now - last < INTERVAL then return end
    last = now
    local ok, data = pcall(sample)
    if ok and data then json.dump_file(OUT, data) else note("sample", data) end
end)
