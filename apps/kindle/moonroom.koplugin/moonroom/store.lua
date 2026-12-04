--[[--
What the add-on keeps on the Kindle: the session, the look, the server, which downloaded file
is which chapter, and reading positions not yet sent. One settings file, written right away
on every change (a Kindle may lose power at any moment, and a session token that was replaced
on the server but not saved here would sign the Kindle out).
--]]

local DataStorage = require("datastorage")
local ffiUtil = require("ffi/util")
local LuaSettings = require("luasettings")
local lfs = require("libs/libkoreader-lfs")

local DEFAULT_SERVER = "https://moonroom.stream"
-- Chapters kept on the Kindle; older ones are deleted to save the little space it has.
local KEEP_CHAPTERS = 30

local Store = {}

local settings

local function open()
    if not settings then
        settings = LuaSettings:open(DataStorage:getSettingsDir() .. "/moonroom.lua")
    end
    return settings
end

local function save(key, value)
    local s = open()
    if value == nil then
        s:delSetting(key)
    else
        s:saveSetting(key, value)
    end
    s:flush()
end

function Store.server()
    local value = open():readSetting("server") or DEFAULT_SERVER
    return (value:gsub("/+$", ""))
end

function Store.set_server(value)
    save("server", value ~= "" and value or nil)
end

function Store.tokens()
    return open():readSetting("tokens")
end

function Store.set_tokens(tokens)
    save("tokens", tokens and {
        access_token = tokens.access_token,
        refresh_token = tokens.refresh_token,
    } or nil)
end

function Store.user()
    return open():readSetting("user")
end

--- Save who is signed in ({id, username}, or nil when /me couldn't be read). Reading left
--- by someone else on this Kindle (queued positions, downloaded chapters) is forgotten, so it
--- never reaches the new person's account.
function Store.set_user(user)
    local before = Store.user()
    if not user or not before or before.id ~= user.id then
        Store.forget_reading()
    end
    save("user", user)
end

--- "dark" (the default, like the site) or "paper".
function Store.theme()
    return open():readSetting("theme") == "paper" and "paper" or "dark"
end

function Store.set_theme(name)
    save("theme", name == "paper" and "paper" or nil)
end

function Store.open_at_start()
    return open():isTrue("open_at_start")
end

function Store.set_open_at_start(on)
    save("open_at_start", on and true or nil)
end

-- Downloads ---------------------------------------------------------------------------------

function Store.download_dir()
    local dir = DataStorage:getDataDir() .. "/moonroom"
    if lfs.attributes(dir, "mode") ~= "directory" then
        lfs.mkdir(dir)
    end
    return dir
end

local function remove_chapter(path)
    os.remove(path)
    -- KOReader's own notes on the file (last page, settings) live in a folder beside it.
    local sidecar = path:gsub("%.cbz$", ".sdr")
    if lfs.attributes(sidecar, "mode") == "directory" then
        pcall(ffiUtil.purgeDir, sidecar)
    end
end

--- What a downloaded file is: {manga_id, title, source, chapter_id, number, lang, pages,
--- next = {id, number} or nil}.
function Store.chapter_of(path)
    local files = open():readSetting("files") or {}
    return files[path]
end

function Store.remember_chapter(path, info)
    local files = open():readSetting("files") or {}
    info.saved_at = os.time()
    files[path] = info
    -- Forget (and delete) the oldest chapters past the limit.
    local paths = {}
    for p in pairs(files) do
        table.insert(paths, p)
    end
    table.sort(paths, function(a, b)
        return (files[a].saved_at or 0) > (files[b].saved_at or 0)
    end)
    for i = KEEP_CHAPTERS + 1, #paths do
        remove_chapter(paths[i])
        files[paths[i]] = nil
    end
    save("files", files)
end

-- Reading positions the server hasn't got yet (the Kindle was offline) ----------------------

function Store.pending()
    return open():readSetting("pending") or {}
end

function Store.queue_progress(manga_id, chapter, body)
    local pending = Store.pending()
    pending[tostring(manga_id) .. "/" .. chapter] = {
        manga_id = manga_id,
        chapter = chapter,
        body = body,
    }
    save("pending", pending)
end

function Store.clear_progress(key)
    local pending = Store.pending()
    pending[key] = nil
    save("pending", next(pending) and pending or nil)
end

--- Drop queued positions and downloaded chapters (they belong to whoever was signed in).
function Store.forget_reading()
    for path in pairs(open():readSetting("files") or {}) do
        remove_chapter(path)
    end
    save("files", nil)
    save("pending", nil)
end

--- End the session. `forget` (the person chose to sign out) also drops who it was and their
--- reading; when the session merely ran out they are kept, so the same person signing in
--- again loses nothing, and someone else signing in clears them (see set_user).
function Store.sign_out(forget)
    save("tokens", nil)
    if forget then
        save("user", nil)
        Store.forget_reading()
    end
end

return Store
