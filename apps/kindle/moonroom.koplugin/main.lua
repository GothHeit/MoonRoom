--[[--
MoonRoom for KOReader: read MoonRoom's manga on a Kindle (built for the Kindle 4: 600x800, no
touch, five-way pad), in MoonRoom's look. MoonRoom does the heavy work (finding chapters,
turning pages grey and screen-sized); KOReader shows them; this add-on is the MoonRoom part in
between: signing in, Home, titles and chapters, search, and saving where you are.

@module koplugin.MoonRoom
--]]

local Dispatcher = require("dispatcher")
local Event = require("ui/event")
local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")

-- KOReader only looks in this folder while loading main.lua, so every module is loaded here.
local Api = require("moonroom/api") -- luacheck: ignore
local Reading = require("moonroom/reading")
local Screens = require("moonroom/screens")
local Store = require("moonroom/store")
local Theme = require("moonroom/theme")
local Ui = require("moonroom/ui")
local i18n = require("moonroom/i18n")
require("moonroom/covers")

local MoonRoom = WidgetContainer:extend({
    name = "moonroom",
    is_doc_only = false,
})

-- The MoonRoom pages on screen, oldest first. Shared by the file browser's and the reader's
-- copies of the add-on.
local pages = {}
local opened_at_start = false

local function close_all()
    local open = pages
    pages = {}
    for i = #open, 1, -1 do
        UIManager:close(open[i])
    end
end

Screens.push = function(page)
    table.insert(pages, page)
    UIManager:show(page)
end

Ui.on_closed = function(page)
    for i = #pages, 1, -1 do
        if pages[i] == page then
            table.remove(pages, i)
        end
    end
end

Screens.home = function()
    close_all()
    if Store.tokens() then
        Screens.open_home()
    else
        Screens.sign_in()
    end
end

Screens.signed_out = function()
    Store.sign_out()
    close_all()
    Screens.sign_in()
end

Screens.restyle = function()
    for _, page in ipairs(pages) do
        page:build()
    end
    UIManager:setDirty("all", "full")
end

Reading.close_pages = close_all
Reading.on_signed_out = Screens.signed_out

function MoonRoom:init()
    Theme.set_plugin_dir(self.path)
    Dispatcher:registerAction("moonroom_home", {
        category = "none",
        event = "MoonRoomHome",
        title = "MoonRoom",
        general = true,
    })
    if self.ui and self.ui.menu then
        self.ui.menu:registerToMainMenu(self)
    end
    if not (self.ui and self.ui.document) and Store.open_at_start() and not opened_at_start then
        opened_at_start = true
        UIManager:nextTick(Screens.home)
    end
end

function MoonRoom:addToMainMenu(menu_items)
    menu_items.moonroom = {
        text = i18n.t("menu_open"),
        sorting_hint = "tools",
        sub_item_table = {
            {
                text = i18n.t("menu_open"),
                callback = function()
                    Screens.home()
                end,
            },
            {
                text = i18n.t("menu_open_at_start"),
                checked_func = function()
                    return Store.open_at_start()
                end,
                callback = function()
                    Store.set_open_at_start(not Store.open_at_start())
                end,
            },
        },
    }
end

function MoonRoom:onMoonRoomHome()
    if self.ui and self.ui.document then
        -- From inside a book: leave it first.
        self.ui:onClose()
        UIManager:nextTick(Screens.home)
    else
        Screens.home()
    end
    return true
end

-- Inside the reader: only for chapters this add-on downloaded ------------------------------

function MoonRoom:onReaderReady()
    local document = self.ui and self.ui.document
    local info = document and Store.chapter_of(document.file)
    if not info then
        return
    end
    self.tracker = Reading.tracker(self.ui, info)
    local first = self.tracker:first_page()
    local current = self.ui.paging and self.ui.paging.current_page
    if first and (not current or current <= 1) then
        self.ui:handleEvent(Event:new("GotoPage", first))
    end
    -- Only once: the next time this chapter opens, KOReader's own last page wins.
    if info.goto_page then
        info.goto_page = nil
        Store.remember_chapter(document.file, info)
    end
end

function MoonRoom:onPageUpdate(pageno)
    if self.tracker and pageno then
        self.tracker:page_turned(pageno)
    end
end

function MoonRoom:onEndOfBook()
    local tracker = self.tracker
    if not tracker then
        return
    end
    self.ending = true
    local saved = tracker:save(true)
    local info = tracker.info
    UIManager:nextTick(function()
        -- KOReader's own end-of-book choices are replaced by MoonRoom's end screen.
        local top = UIManager:getTopmostVisibleWidget()
        if top and top.name == "end_document" then
            UIManager:close(top)
        end
        self.ui:onClose()
        UIManager:scheduleIn(0.3, function()
            Screens.ending(info, saved)
        end)
    end)
    return true
end

function MoonRoom:onCloseDocument()
    local tracker = self.tracker
    if not tracker then
        return
    end
    tracker:save()
    if not self.ending then
        -- Leaving a chapter part-way: back to its title's chapter list.
        local info = tracker.info
        UIManager:scheduleIn(0.3, function()
            Screens.title({ id = info.manga_id, title = info.title, main_picture = info.picture },
                info.number)
        end)
    end
    self.tracker = nil
end

return MoonRoom
