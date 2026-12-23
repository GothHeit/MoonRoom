--[[--
Getting a chapter onto the Kindle and following the reading. A chapter is downloaded once, as a
CBZ the server already turned grey and fitted to this screen, and opened in KOReader's own
reader (page keys, zoom and all). Every page turn is saved to MoonRoom a few seconds later;
when the Kindle is offline the position waits on the Kindle and goes out the next time.
--]]

local Api = require("moonroom/api")
local Store = require("moonroom/store")
local Ui = require("moonroom/ui")
local UIManager = require("ui/uimanager")
local i18n = require("moonroom/i18n")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")

local Reading = {}

-- A page turn is sent this long after the last one, so flicking through sends one request.
local SAVE_DELAY = 4

--- What MoonRoom files progress under: the chapter number, or its id when it has none.
function Reading.key(chapter)
    local key = Api.value(chapter.number)
    if not key or key == "" then
        key = tostring(chapter.id)
    end
    return key:sub(1, 16)
end

local function safe(text)
    return (tostring(text):gsub("[^%w%.%-]", "-")):sub(1, 40)
end

--- Chapter label for the screen: "Chapter 12", or "One-shot".
function Reading.label(chapter)
    local number = chapter and Api.value(chapter.number)
    if number and number ~= "" then
        return i18n.t("chapter_n", number)
    end
    return i18n.t("chapter_one_shot")
end

--- Download (if needed) and open one chapter.
--- `ctx` = {manga = card, source, lang, chapter, next = chapter or nil, page = 0-based or nil}
function Reading.open(ctx)
    local manga, chapter = ctx.manga, ctx.chapter
    -- The language is part of the name: chapter 12 in English is another file than in Portuguese.
    local lang = ctx.lang or Api.value(chapter.lang) or "any"
    local path = string.format("%s/%s-%s-%s-%s.cbz", Store.download_dir(), tostring(manga.id),
        safe(ctx.source), safe(Reading.key(chapter)), safe(lang))
    if lfs.attributes(path, "mode") ~= "file" then
        local ok, err = Ui.busy(i18n.t("downloading", Api.value(chapter.number) or ""), function()
            return Api.download(
                string.format("/manga/%d/read/%s/%s/eink.cbz", manga.id, Api.escape(ctx.source),
                    Api.escape(chapter.id)),
                { width = Ui.width(), height = Ui.height(), lang = ctx.lang },
                path
            )
        end)
        if not ok then
            if err == "signed_out" then
                Reading.on_signed_out()
            else
                Ui.toast(Ui.error_text(err))
            end
            return false
        end
    end
    Store.remember_chapter(path, {
        manga_id = manga.id,
        title = Api.value(manga.title),
        media_type = Api.value(manga.media_type),
        picture = Api.value(manga.main_picture),
        source = ctx.source,
        lang = ctx.lang,
        chapter_id = chapter.id,
        number = Api.value(chapter.number),
        key = Reading.key(chapter),
        next = ctx.next and {
            id = ctx.next.id,
            number = Api.value(ctx.next.number),
            pages = Api.value(ctx.next.pages),
            lang = Api.value(ctx.next.lang),
        } or nil,
        goto_page = ctx.page,
    })
    Reading.close_pages()
    local ReaderUI = require("apps/reader/readerui")
    ReaderUI:showReader(path)
    return true
end

-- Set by main.lua: close every MoonRoom page, and show sign-in when the session ended.
Reading.close_pages = function() end
Reading.on_signed_out = function() end

--- Send one position, or keep it for later when offline.
local function send(manga_id, key, body)
    local data, err = Api.put(string.format("/manga/%d/progress/%s", manga_id, Api.escape(key)), body)
    if data then
        return true
    end
    if err == "offline" or err == "signed_out" then
        Store.queue_progress(manga_id, key, body)
    else
        logger.warn("MoonRoom: progress not saved", err)
    end
    return false
end

--- Positions saved while offline, sent now. Quietly gives up on the first network failure.
function Reading.flush_pending()
    for id, item in pairs(Store.pending()) do
        local data, err = Api.put(string.format("/manga/%d/progress/%s", item.manga_id, Api.escape(item.chapter)),
            item.body)
        if data then
            Store.clear_progress(id)
        elseif err == "offline" or err == "signed_out"
            or (err or ""):match("^http_429") or (err or ""):match("^http_5%d%d") then
            -- Try again later: no network, no session, or the server is busy or failing.
            return
        else
            -- The server refused it for good (the chapter is gone, a limit): drop it.
            Store.clear_progress(id)
        end
    end
end

--- Follows a reader showing one of our chapters. Built by main.lua inside ReaderUI.
local Tracker = {}
Tracker.__index = Tracker

function Reading.tracker(ui, info)
    return setmetatable({ ui = ui, info = info, pending = nil }, Tracker)
end

function Tracker:pages()
    local ok, count = pcall(function()
        return self.ui.document:getPageCount()
    end)
    return ok and count or nil
end

function Tracker:page_turned(pageno)
    local total = self:pages()
    if not total or total < 1 then
        return
    end
    self.pending = { page = math.max(0, pageno - 1), pages = total }
    if not self.scheduled then
        self.scheduled = function()
            self.scheduled = nil
            self:save()
        end
        UIManager:scheduleIn(SAVE_DELAY, self.scheduled)
    end
end

function Tracker:save(completed)
    local body = self.pending
    if completed then
        local total = self:pages() or 1
        body = { page = total - 1, pages = total, completed = true }
    end
    if not body then
        return true
    end
    self.pending = nil
    if self.scheduled then
        UIManager:unschedule(self.scheduled)
        self.scheduled = nil
    end
    local sent = send(self.info.manga_id, self.info.key, body)
    return sent
end

--- Where the reader should start in a chapter opened from a saved position.
function Tracker:first_page()
    local page = self.info.goto_page
    if page and page > 0 then
        return page + 1
    end
    return nil
end

Reading.Tracker = Tracker

return Reading
