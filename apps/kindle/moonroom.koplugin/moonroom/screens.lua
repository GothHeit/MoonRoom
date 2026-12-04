--[[--
The MoonRoom screens on the Kindle, as approved in the mockups (design/kindle/mockups-2026-12-01):
Home, a title with its chapters, search results, the end of a chapter, and signing in.
Each one is a full-screen page driven by the five-way pad.
--]]

local Api = require("moonroom/api")
local Covers = require("moonroom/covers")
local Reading = require("moonroom/reading")
local Store = require("moonroom/store")
local Theme = require("moonroom/theme")
local Ui = require("moonroom/ui")
local FrameContainer = require("ui/widget/container/framecontainer")
local Geom = require("ui/geometry")
local HorizontalGroup = require("ui/widget/horizontalgroup")
local ImageWidget = require("ui/widget/imagewidget")
local LeftContainer = require("ui/widget/container/leftcontainer")
local OverlapGroup = require("ui/widget/overlapgroup")
local RightContainer = require("ui/widget/container/rightcontainer")
local CenterContainer = require("ui/widget/container/centercontainer")
local UIManager = require("ui/uimanager")
local VerticalGroup = require("ui/widget/verticalgroup")
local i18n = require("moonroom/i18n")

local px = Ui.px
local t = i18n.t
local value = Api.value

local Screens = {}

-- Set by main.lua: show a page on top of the others, and go back to Home.
Screens.push = function(page) UIManager:show(page) end
Screens.home = function() end
Screens.signed_out = function() end

local function inner_width()
    return Ui.width() - 2 * px(Ui.GUTTER)
end

--- Report a failed call: sign-in again when the session ended, else a short message.
local function failed(err)
    if err == "signed_out" then
        Screens.signed_out()
    else
        Ui.toast(Ui.error_text(err))
    end
end

--- A row with something on the left that grows and something on the right.
local function spread(width, left, right, height)
    local h = height or math.max(left:getSize().h, right and right:getSize().h or 0)
    local group = OverlapGroup:new({
        dimen = Geom:new({ w = width, h = h }),
        LeftContainer:new({ dimen = Geom:new({ w = width, h = h }), left }),
    })
    if right then
        table.insert(group, RightContainer:new({ dimen = Geom:new({ w = width, h = h }), right }))
    end
    return group
end

local function when(iso)
    if type(iso) ~= "string" then
        return nil
    end
    local y, m, d = iso:match("^(%d+)-(%d+)-(%d+)")
    if not y then
        return nil
    end
    local then_ = os.time({ year = tonumber(y), month = tonumber(m), day = tonumber(d), hour = 12 })
    local now = os.date("*t")
    local today = os.time({ year = now.year, month = now.month, day = now.day, hour = 12 })
    local days = math.floor((today - then_) / 86400 + 0.5)
    if days <= 0 then
        return t("today")
    elseif days == 1 then
        return t("yesterday")
    end
    return t("days_ago", days)
end

local function greeting(name)
    local hour = tonumber(os.date("%H"))
    local key = hour < 12 and "hello_morning" or (hour < 18 and "hello_afternoon" or "hello_evening")
    return t(key, name or "")
end

local function picture_of(card)
    return Covers.path(card)
end

-- Chapters of a title: the source's list, opened by number ---------------------------------

local function fetch_chapters(manga_id, lang)
    return Api.get(string.format("/manga/%d/chapters", manga_id), { lang = lang })
end

--- Open the chapter filed under `key` (from a saved position), at its saved page.
local function resume(card, key, page)
    local listed, err = Ui.busy(nil, function()
        return fetch_chapters(card.id)
    end)
    if not listed then
        return failed(err)
    end
    local chapters = value(listed.chapters) or {}
    for i, chapter in ipairs(chapters) do
        if Reading.key(chapter) == key then
            return Reading.open({
                manga = card,
                source = listed.source,
                lang = value(listed.lang),
                chapter = chapter,
                next = chapters[i + 1],
                page = page,
            })
        end
    end
    -- The chapter isn't listed any more (another language or source): show the title.
    Screens.title(card)
end

-- Home --------------------------------------------------------------------------------------

local Home = Ui.Page:extend({ name = "moonroom_home" })

function Home:load()
    local home, err = Api.get("/manga/home")
    if not home then
        return false, err
    end
    self.continue, self.following = nil, {}
    local cards = {}
    for _, row in ipairs(value(home.rows) or {}) do
        local items = value(row.items) or {}
        for _, it in ipairs(items) do
            cards[it.manga.id] = it.manga
        end
        if row.id == "continue_reading" and items[1] then
            self.continue = items[1]
        elseif row.id == "my_list" then
            for i = 1, math.min(4, #items) do
                table.insert(self.following, items[i].manga)
            end
        end
    end
    self.fresh = {}
    local notes = Api.get("/notifications")
    local seen = {}
    for _, note in ipairs(notes and value(notes.items) or {}) do
        local id = value(note.manga_id)
        if note.kind == "new_chapter" and id and not seen[id] and #self.fresh < 2 then
            seen[id] = true
            table.insert(self.fresh, note)
        end
    end
    -- Covers, fetched now so the page draws in one go.
    if self.continue then
        self.continue_cover = picture_of(self.continue.manga)
    end
    self.covers = {}
    for _, card in ipairs(self.following) do
        self.covers[card.id] = picture_of(card)
    end
    for _, note in ipairs(self.fresh) do
        self.covers[note.manga_id] = self.covers[note.manga_id]
            or picture_of(cards[note.manga_id] or { id = note.manga_id })
    end
    return true
end

function Home:render()
    local width = inner_width()
    local layout = {}
    local body = VerticalGroup:new({ align = "left" })
    local user = Store.user() or {}
    table.insert(body, Ui.vspace(18))
    table.insert(body, Ui.text(greeting(value(user.username)), "serif", 40, "text", width))

    -- Continue reading
    table.insert(body, Ui.vspace(12))
    table.insert(body, Ui.heading(t("continue_reading")))
    table.insert(body, Ui.vspace(6))
    local item = self.continue
    if item then
        local card, progress = item.manga, value(item.progress) or {}
        local text_w = width - px(96 + 16 + 24 + 14)
        local page, pages = (value(progress.page) or 0) + 1, value(progress.pages) or 1
        local info = VerticalGroup:new({
            align = "left",
            Ui.text(value(card.title) or "", "serif", 30, "text", text_w),
            Ui.vspace(6),
            Ui.text(t("chapter_page", value(progress.chapter) or "", page, pages), "sans", 15, "soft", text_w),
            Ui.vspace(10),
            Ui.progress_bar(text_w, page / math.max(1, pages)),
        })
        local box = FrameContainer:new({
            bordersize = Ui.thin(1),
            color = Theme.colors().strong,
            radius = px(12),
            padding = px(12),
            background = Theme.colors().bg,
            width = width - px(2 * (Ui.FOCUS + 4)),
            HorizontalGroup:new({
                align = "center",
                Ui.cover(self.continue_cover, px(96), px(136)),
                Ui.hspace(16),
                info,
            }),
        })
        table.insert(layout, {
            Ui.focusable(box, function()
                resume(card, value(progress.chapter), value(progress.page))
            end),
        })
        table.insert(body, layout[#layout][1])
    else
        local empty = VerticalGroup:new({
            align = "left",
            Ui.text(t("nothing_yet"), "serif", 26),
            Ui.vspace(4),
            Ui.text(t("nothing_yet_body"), "sans", 15, "soft"),
            Ui.vspace(10),
            Ui.pill(t("search"), true),
        })
        local target = Ui.focusable(empty, function()
            Screens.search()
        end)
        table.insert(layout, { target })
        table.insert(body, target)
    end

    -- New chapters of followed titles
    if #self.fresh > 0 then
        table.insert(body, Ui.vspace(14))
        table.insert(body, Ui.heading(t("new_chapters")))
        table.insert(body, Ui.vspace(4))
        local row_w = width - px(2 * (Ui.FOCUS + 4))
        for _, note in ipairs(self.fresh) do
            local text_w = row_w - px(44 + 14 + 70)
            local label = t("chapter_n", value(note.chapter) or "")
            local ago = when(value(note.created_at))
            local left = HorizontalGroup:new({
                align = "center",
                Ui.cover(self.covers[note.manga_id], px(44), px(62)),
                Ui.hspace(14),
                VerticalGroup:new({
                    align = "left",
                    Ui.text(value(note.title) or "", "bold", 17, "text", text_w),
                    Ui.text(ago and (label .. " · " .. ago) or label, "sans", 14, "muted", text_w),
                }),
            })
            local row = Ui.focusable(spread(row_w, left, Ui.badge(t("new"))), function()
                Screens.title({ id = note.manga_id, title = note.title }, value(note.chapter))
            end, { padding = px(4) })
            table.insert(layout, { row })
            table.insert(body, row)
        end
    end

    -- Following (the user's MyAnimeList reading and plan-to-read titles)
    if #self.following > 0 then
        table.insert(body, Ui.vspace(14))
        table.insert(body, Ui.heading(t("following")))
        table.insert(body, Ui.vspace(4))
        local count = #self.following
        local gap = 8
        local slot = math.floor((width - px(gap * 3)) / 4)
        local poster_w = slot - px(2 * (Ui.FOCUS + 2))
        local poster_h = math.floor(poster_w * 1.42)
        local posters = HorizontalGroup:new({ align = "top" })
        local row = {}
        for i = 1, count do
            local card = self.following[i]
            if i > 1 then
                table.insert(posters, Ui.hspace(gap))
            end
            local cell = Ui.focusable(Ui.cover(self.covers[card.id], poster_w, poster_h), function()
                Screens.title(card)
            end, { padding = px(2), radius = px(10) })
            table.insert(row, cell)
            table.insert(posters, cell)
        end
        table.insert(layout, row)
        table.insert(body, posters)
    end

    local hints = {
        { "◀ ▶ ▲ ▼", t("hint_move") },
        { "●", t("hint_open") },
        { t("key_menu"), t("hint_menu") },
    }
    return layout, body, hints
end

function Home:menu()
    Screens.menu(self)
end

function Home:keyboard()
    Screens.search()
end

function Screens.open_home()
    local page = Home:new({ continue = nil, following = {}, fresh = {}, covers = {} })
    local ok, err = Ui.busy(nil, function()
        Reading.flush_pending()
        return page:load()
    end)
    if not ok and err == "signed_out" then
        return Screens.signed_out()
    end
    if not ok then
        Ui.toast(Ui.error_text(err))
    end
    page:build()
    Screens.push(page)
    return page
end

-- A title and its chapters ---------------------------------------------------------------

local ROWS = 7
local RANGE = 100

local Title = Ui.Page:extend({ name = "moonroom_title" })

function Title:load()
    local id = self.card.id
    local details = Api.get(string.format("/manga/%d", id))
    if type(details) == "table" then
        self.card = details
    end
    local listed, err = fetch_chapters(id)
    if not listed then
        return false, err
    end
    self.listed = listed
    self.chapters = value(listed.chapters) or {}
    self.progress = value(listed.progress) or {}
    local entry = Api.get(string.format("/me/mangalist/%d", id))
    self.list_entry = type(entry) == "table" and entry or nil
    self.cover = picture_of(self.card)
    -- Start on the chapter being read (or asked for), else the first unread one.
    local target = self.want
    if not target then
        for i = #self.chapters, 1, -1 do
            local p = self.progress[Reading.key(self.chapters[i])]
            if type(p) == "table" then
                target = Reading.key(self.chapters[i])
                if value(p.completed) and self.chapters[i + 1] then
                    target = Reading.key(self.chapters[i + 1])
                end
                break
            end
        end
    end
    self.current = 1
    for i, chapter in ipairs(self.chapters) do
        if target and Reading.key(chapter) == target then
            self.current = i
            break
        end
    end
    self.range = math.floor((self.current - 1) / RANGE)
    self.first = self.current - ((self.current - 1) % ROWS)
    self.first = math.max(self.range * RANGE + 1, self.first)
    return true
end

function Title:open_chapter(i)
    local chapter = self.chapters[i]
    if not chapter then
        return
    end
    local saved = self.progress[Reading.key(chapter)]
    local page = type(saved) == "table" and not value(saved.completed) and value(saved.page) or nil
    Reading.open({
        manga = self.card,
        source = self.listed.source,
        lang = value(self.listed.lang),
        chapter = chapter,
        next = self.chapters[i + 1],
        page = page,
    })
end

function Title:follow()
    local entry = self.list_entry
    if not entry or not value(entry.linked) or value(entry.status) then
        return
    end
    local ok, err = Ui.busy(nil, function()
        return Api.patch(string.format("/me/mangalist/%d", self.card.id), { status = "plan_to_read" })
    end)
    if not ok then
        return failed(err)
    end
    entry.status = "plan_to_read"
    self:refresh()
end

function Title:range_count()
    return math.max(1, math.ceil(#self.chapters / RANGE))
end

function Title:range_label(r)
    local a = self.chapters[r * RANGE + 1]
    local b = self.chapters[math.min(#self.chapters, (r + 1) * RANGE)]
    local na, nb = a and value(a.number), b and value(b.number)
    if na and nb and na ~= "" and nb ~= "" then
        return na == nb and na or (na .. "–" .. nb)
    end
    return tostring(r * RANGE + 1) .. "–" .. tostring(math.min(#self.chapters, (r + 1) * RANGE))
end

function Title:render()
    local width = inner_width()
    local c = Theme.colors()
    local layout = {}
    local body = VerticalGroup:new({ align = "left" })
    local card = self.card
    local text_w = width - px(150 + 18)

    -- Header: cover, title, what is being read, and the two actions.
    local meta = {}
    local authors = value(card.authors)
    if type(authors) == "table" and authors[1] then
        local a = authors[1]
        local name = (value(a.first_name) or "") .. " " .. (value(a.last_name) or "")
        table.insert(meta, (name:gsub("^%s+", ""):gsub("%s+$", "")))
    end
    if #self.chapters > 0 then
        table.insert(meta, t("chapters_count", #self.chapters))
    end
    local header = VerticalGroup:new({
        align = "left",
        Ui.paragraph(value(card.title) or "", "serif", 40, "text", text_w),
        Ui.vspace(6),
        Ui.text(table.concat(meta, " · "), "sans", 15, "soft", text_w),
    })
    if self.listed then
        table.insert(header, Ui.vspace(4))
        table.insert(header, Ui.text(t("reading_in", i18n.language_name(value(self.listed.lang)),
            value(self.listed.source) or ""), "sans", 14, "muted", text_w))
    end
    table.insert(header, Ui.vspace(12))
    local actions = {}
    local current = self.chapters[self.current]
    if current then
        local saved = self.progress[Reading.key(current)]
        local label = type(saved) == "table" and t("continue_chapter", value(current.number) or "")
            or t("start_reading", value(current.number) or "")
        local cont = Ui.focusable(Ui.pill(label, true), function()
            self:open_chapter(self.current)
        end, { padding = px(2), radius = px(26) })
        table.insert(actions, cont)
        table.insert(header, cont)
    end
    local entry = self.list_entry
    if entry and value(entry.linked) then
        table.insert(header, Ui.vspace(6))
        local following = value(entry.status) ~= nil
        local follow = Ui.focusable(Ui.pill(following and t("follow_yes") or t("follow_no"), false), function()
            self:follow()
        end, { padding = px(2), radius = px(26) })
        table.insert(actions, follow)
        table.insert(header, follow)
    end
    for _, a in ipairs(actions) do
        table.insert(layout, { a })
    end
    table.insert(body, Ui.vspace(14))
    table.insert(body, HorizontalGroup:new({
        align = "top",
        Ui.cover(self.cover, px(150), px(212)),
        Ui.hspace(18),
        header,
    }))

    -- Chapters, in ranges of 100, a screenful at a time.
    table.insert(body, Ui.vspace(12))
    table.insert(body, Ui.heading(t("chapters")))
    table.insert(body, Ui.vspace(6))
    if #self.chapters == 0 then
        table.insert(body, Ui.paragraph(t("no_chapters"), "sans", 16, "soft", width))
    else
        if self:range_count() > 1 then
            local tabs = HorizontalGroup:new({ align = "center" })
            local first = math.max(0, math.min(self.range - 1, self:range_count() - 4))
            for r = first, math.min(self:range_count() - 1, first + 3) do
                local on = r == self.range
                local tab = FrameContainer:new({
                    bordersize = on and 0 or Ui.thin(1.5),
                    color = c.line,
                    background = on and c.pill or c.bg,
                    radius = px(16),
                    padding = 0,
                    padding_left = px(12),
                    padding_right = px(12),
                    padding_top = px(4),
                    padding_bottom = px(4),
                    Ui.text(self:range_label(r), on and "bold" or "sans", 14, on and "on_pill" or "text"),
                })
                table.insert(tabs, tab)
                table.insert(tabs, Ui.hspace(8))
            end
            table.insert(body, tabs)
            table.insert(body, Ui.vspace(6))
        end
        local row_w = width - px(2 * (Ui.FOCUS + 4))
        local last = math.min(#self.chapters, self.first + ROWS - 1, (self.range + 1) * RANGE)
        for i = self.first, last do
            local chapter = self.chapters[i]
            local saved = self.progress[Reading.key(chapter)]
            local done = type(saved) == "table" and value(saved.completed)
            local reading = type(saved) == "table" and not done
            local tone = done and "muted" or "text"
            local name = value(chapter.title) or Reading.label(chapter)
            local number = value(chapter.number)
            local left = HorizontalGroup:new({
                align = "center",
                FrameContainer:new({
                    bordersize = 0,
                    padding = 0,
                    width = px(64),
                    Ui.text((number and number ~= "") and number or "·", "serif", 24, i == self.current and "text" or "numeral"),
                }),
                Ui.text(name, (i == self.current) and "bold" or "sans", 16, tone, row_w - px(64 + 90)),
            })
            local right
            if done then
                right = Ui.text("✓", "sans", 15, "muted")
            elseif reading then
                right = Ui.text(t("page_n", (value(saved.page) or 0) + 1), "bold", 14, "muted")
            end
            local row = Ui.focusable(spread(row_w, left, right, px(30)), function()
                self:open_chapter(i)
            end, { padding = px(6), padding_left = px(8), padding_right = px(8) })
            row.chapter_index = i
            table.insert(layout, { row })
            table.insert(body, row)
        end
    end

    local hints = {
        { "◀ ▶", t("hint_range") },
        { "▲ ▼", t("hint_chapter") },
        { "●", t("hint_read") },
        { t("key_back"), t("hint_back_home") },
    }
    return layout, body, hints
end

--- Show another screenful (or range) of chapters, with the focus on `focus_index`.
function Title:show_window(first, focus_index)
    if #self.chapters == 0 then
        return
    end
    self.range = math.floor((first - 1) / RANGE)
    self.first = first
    self:build()
    for y, row in ipairs(self.layout) do
        if row[1].chapter_index == focus_index then
            self:moveFocusTo(1, y, require("ui/widget/focusmanager").FORCED_FOCUS)
            break
        end
    end
    UIManager:setDirty(self, "ui")
end

function Title:onFocusMove(args)
    local dx, dy = args[1], args[2]
    local item = self:getFocusItem()
    local index = item and item.chapter_index
    if index and dx ~= 0 then
        -- Left and right on the chapter list switch ranges.
        local r = math.max(0, math.min(self:range_count() - 1, self.range + dx))
        if r ~= self.range then
            local first = r * RANGE + 1
            self:show_window(first, first)
        end
        return true
    end
    if index and dy > 0 and self.layout[self.selected.y + 1] == nil and index < #self.chapters then
        self:show_window(index + 1, index + 1)
        return true
    end
    if index and dy < 0 and index == self.first and index > 1 then
        local first = math.max(1, index - ROWS)
        if math.floor((first - 1) / RANGE) ~= math.floor((index - 1) / RANGE) then
            first = math.floor((index - 2) / RANGE) * RANGE + 1
            first = math.max(first, index - 1 - ((index - 2) % ROWS))
        end
        self:show_window(first, index - 1)
        return true
    end
    return Ui.Page.onFocusMove(self, args)
end

function Title:page_next()
    local next_first = self.first + ROWS
    if next_first <= #self.chapters then
        self:show_window(next_first, next_first)
    end
end

function Title:page_prev()
    if self.first > 1 then
        local first = math.max(1, self.first - ROWS)
        self:show_window(first, first)
    end
end

function Title:menu()
    Screens.menu(self)
end

--- Show a title. `want` is a chapter number to put the focus on (from a new-chapter note).
function Screens.title(card, want)
    local page = Title:new({ card = card, want = want, chapters = {}, progress = {}, current = 1,
        range = 0, first = 1, skip_build = true })
    local ok, err = Ui.busy(nil, function()
        return page:load()
    end)
    if not ok then
        return failed(err)
    end
    page:build()
    -- The pad starts on the chapter being read, as in the chapter list on the site.
    for y, row in ipairs(page.layout) do
        if row[1].chapter_index == page.current then
            page:moveFocusTo(1, y, require("ui/widget/focusmanager").FORCED_FOCUS)
            break
        end
    end
    Screens.push(page)
end

-- Search ----------------------------------------------------------------------------------

local Results = Ui.Page:extend({ name = "moonroom_results" })

local PER_PAGE = 5

function Results:render()
    local width = inner_width()
    local c = Theme.colors()
    local layout = {}
    local body = VerticalGroup:new({ align = "left" })
    table.insert(body, Ui.vspace(18))
    table.insert(body, Ui.text(t("search"), "serif", 40))
    table.insert(body, Ui.vspace(12))
    table.insert(body, FrameContainer:new({
        bordersize = Ui.thin(1.5),
        color = c.text,
        background = c.bg,
        radius = px(24),
        padding = 0,
        padding_left = px(20),
        padding_right = px(20),
        width = width,
        height = px(48),
        LeftContainer:new({
            dimen = Geom:new({ w = width - px(40), h = px(48) - 2 * Ui.thin(1.5) }),
            Ui.text(self.query, "sans", 18, "text", width - px(40)),
        }),
    }))
    table.insert(body, Ui.vspace(16))
    if #self.items == 0 then
        table.insert(body, Ui.paragraph(t("no_results"), "sans", 16, "soft", width))
    else
        table.insert(body, Ui.heading(t("results", #self.items)))
        table.insert(body, Ui.vspace(6))
        local row_w = width - px(2 * (Ui.FOCUS + 4))
        for i = self.offset + 1, math.min(#self.items, self.offset + PER_PAGE) do
            local card = self.items[i]
            local meta = {}
            if value(card.num_chapters) and card.num_chapters > 0 then
                table.insert(meta, t("chapters_count", card.num_chapters))
            end
            local year = type(value(card.start_date)) == "string" and card.start_date:sub(1, 4)
            if year then
                table.insert(meta, year)
            end
            local text_w = row_w - px(66 + 14)
            local row = Ui.focusable(HorizontalGroup:new({
                align = "center",
                Ui.cover(self.covers[card.id] or nil, px(66), px(94)),
                Ui.hspace(14),
                VerticalGroup:new({
                    align = "left",
                    Ui.text(value(card.title) or "", "bold", 18, "text", text_w),
                    Ui.text(table.concat(meta, " · "), "sans", 14, "muted", text_w),
                }),
            }), function()
                Screens.title(card)
            end, { width = width })
            table.insert(layout, { row })
            table.insert(body, row)
        end
    end
    local hints = {
        { t("key_keyboard"), t("hint_type") },
        { "▲ ▼", t("hint_result") },
        { "●", t("hint_open") },
    }
    return layout, body, hints
end

function Results:page_next()
    if self.offset + PER_PAGE < #self.items then
        self.offset = self.offset + PER_PAGE
        self:load_covers()
        self.selected = { x = 1, y = 1 }
        self:refresh()
    end
end

function Results:page_prev()
    if self.offset > 0 then
        self.offset = math.max(0, self.offset - PER_PAGE)
        self.selected = { x = 1, y = 1 }
        self:refresh()
    end
end

function Results:onFocusMove(args)
    local dy = args[2]
    if dy > 0 and self.layout[self.selected.y + 1] == nil and self.offset + PER_PAGE < #self.items then
        self:page_next()
        return true
    end
    if dy < 0 and self.selected.y == 1 and self.offset > 0 then
        self:page_prev()
        self:moveFocusTo(1, #self.layout, require("ui/widget/focusmanager").FORCED_FOCUS)
        return true
    end
    return Ui.Page.onFocusMove(self, args)
end

function Results:load_covers()
    for i = self.offset + 1, math.min(#self.items, self.offset + PER_PAGE) do
        local card = self.items[i]
        if self.covers[card.id] == nil then
            self.covers[card.id] = picture_of(card) or false
        end
    end
end

function Results:keyboard()
    UIManager:close(self)
    Screens.search(self.query)
end

function Results:menu()
    Screens.menu(self)
end

local function run_search(query)
    query = (query or ""):gsub("^%s+", ""):gsub("%s+$", "")
    if #query < 3 then
        return
    end
    local page = Results:new({ query = query, items = {}, covers = {}, offset = 0, skip_build = true })
    local found, err = Ui.busy(nil, function()
        local data, why = Api.get("/manga/search", { q = query })
        if not data then
            return nil, why
        end
        page.items = value(data.data) or {}
        page:load_covers()
        return true
    end)
    if not found then
        return failed(err)
    end
    page:build()
    Screens.push(page)
end

--- Ask for a title with KOReader's keyboard, then list what MoonRoom finds.
function Screens.search(previous)
    local InputDialog = require("ui/widget/inputdialog")
    local dialog
    dialog = InputDialog:new({
        title = t("search"),
        input = previous or "",
        input_hint = t("search_hint"),
        buttons = {
            {
                {
                    text = t("close"),
                    id = "close",
                    callback = function()
                        UIManager:close(dialog)
                    end,
                },
                {
                    text = t("search"),
                    is_enter_default = true,
                    callback = function()
                        local query = dialog:getInputText()
                        UIManager:close(dialog)
                        run_search(query)
                    end,
                },
            },
        },
    })
    UIManager:show(dialog)
    dialog:onShowKeyboard()
end

-- End of a chapter ------------------------------------------------------------------------

local Ending = Ui.Page:extend({ name = "moonroom_end" })

function Ending:render()
    local width = inner_width()
    local info = self.info
    local layout = {}
    local body = VerticalGroup:new({ align = "center" })
    local function centered(widget)
        return CenterContainer:new({
            dimen = Geom:new({ w = width, h = widget:getSize().h }),
            widget,
        })
    end
    table.insert(body, Ui.vspace(60))
    local moon_ok, moon = pcall(function()
        return ImageWidget:new({
            file = Theme.asset(Theme.colors().moon),
            width = px(56),
            height = px(56),
            alpha = true,
        })
    end)
    if moon_ok and moon then
        table.insert(body, centered(moon))
    end
    table.insert(body, Ui.vspace(20))
    table.insert(body, centered(Ui.text(t("end_of_chapter"):upper(), "bold", 14, "muted")))
    table.insert(body, Ui.vspace(6))
    table.insert(body, centered(Ui.text(Reading.label({ number = info.number, id = info.chapter_id }),
        "serif", 46, "text", width)))
    table.insert(body, Ui.vspace(8))
    table.insert(body, centered(Ui.text(self.saved and t("saved") or t("saved_offline"), "sans", 15, "soft", width)))
    table.insert(body, Ui.vspace(40))

    local nxt = info.next
    if nxt then
        local card_w = width - px(2 * (Ui.FOCUS + 4))
        local text_w = card_w - px(72 + 16 + 26)
        local box = FrameContainer:new({
            bordersize = Ui.thin(1),
            color = Theme.colors().strong,
            radius = px(12),
            padding = px(12),
            width = card_w,
            HorizontalGroup:new({
                align = "center",
                Ui.cover(self.cover, px(72), px(102)),
                Ui.hspace(16),
                VerticalGroup:new({
                    align = "left",
                    Ui.text(t("next_press"), "sans", 14, "muted", text_w),
                    Ui.text(Reading.label(nxt), "serif", 28, "text", text_w),
                    value(nxt.pages) and Ui.text(t("pages_n", nxt.pages), "sans", 15, "soft", text_w)
                        or Ui.vspace(0),
                }),
            }),
        })
        local target = Ui.focusable(box, function()
            self:read_next()
        end)
        table.insert(layout, { target })
        table.insert(body, target)
    else
        table.insert(body, centered(Ui.text(t("last_chapter"), "serif", 28, "text", width)))
        table.insert(body, Ui.vspace(6))
        table.insert(body, centered(Ui.paragraph(t("last_chapter_body"), "sans", 15, "soft", width - px(40), "center")))
    end
    table.insert(body, Ui.vspace(20))
    local list = Ui.focusable(Ui.pill(t("chapter_list"), false), function()
        UIManager:close(self)
        Screens.title({ id = info.manga_id, title = info.title, main_picture = info.picture })
    end, { padding = px(2), radius = px(26) })
    local home = Ui.focusable(Ui.pill(t("home"), false), function()
        UIManager:close(self)
        Screens.home()
    end, { padding = px(2), radius = px(26) })
    table.insert(layout, { list, home })
    table.insert(body, centered(HorizontalGroup:new({ list, Ui.hspace(12), home })))
    local hints = {
        { "●", t("hint_next_chapter") },
        { t("key_back"), t("hint_back_list") },
    }
    return layout, body, hints
end

function Ending:read_next()
    local info, nxt = self.info, self.info.next
    if not nxt then
        return
    end
    -- The chapter after the next one, so its end screen can offer it too.
    local listed = Ui.busy(nil, function()
        return fetch_chapters(info.manga_id, info.lang)
    end)
    local after
    for i, chapter in ipairs(listed and value(listed.chapters) or {}) do
        if chapter.id == nxt.id then
            after = listed.chapters[i + 1]
            break
        end
    end
    Reading.open({
        manga = { id = info.manga_id, title = info.title, media_type = info.media_type,
            main_picture = info.picture },
        source = info.source,
        lang = info.lang,
        chapter = nxt,
        next = after,
    })
end

function Ending:onClose()
    UIManager:close(self)
    local info = self.info
    Screens.title({ id = info.manga_id, title = info.title, main_picture = info.picture })
    return true
end

function Screens.ending(info, saved)
    local page = Ending:new({
        info = info,
        saved = saved,
        cover = picture_of({ id = info.manga_id, main_picture = info.picture }),
        skip_build = true,
    })
    page:build()
    Screens.push(page)
end

-- Signing in --------------------------------------------------------------------------------

local SignIn = Ui.Page:extend({ name = "moonroom_sign_in" })

function SignIn:render()
    local width = inner_width()
    local layout = {}
    local body = VerticalGroup:new({ align = "left" })
    local link = Store.server():gsub("^https?://", "") .. "/link"
    table.insert(body, Ui.vspace(40))
    table.insert(body, Ui.paragraph(t("sign_in_title"), "serif", 40, "text", width))
    table.insert(body, Ui.vspace(16))
    table.insert(body, Ui.paragraph(t("sign_in_body", link), "sans", 17, "soft", width))
    table.insert(body, Ui.vspace(24))
    local code = self.code or "····-····"
    table.insert(body, CenterContainer:new({
        dimen = Geom:new({ w = width, h = px(90) }),
        FrameContainer:new({
            bordersize = Ui.thin(1.5),
            color = Theme.colors().strong,
            radius = px(12),
            padding = 0,
            padding_left = px(24),
            padding_right = px(24),
            padding_top = px(10),
            padding_bottom = px(10),
            Ui.text((code:gsub("(.)", "%1 "):gsub(" $", "")), "bold", 40, "text"),
        }),
    }))
    table.insert(body, Ui.vspace(20))
    table.insert(body, Ui.paragraph(self.status or t("sign_in_wait"), "sans", 15, "muted", width))
    table.insert(body, Ui.vspace(20))
    local again = Ui.focusable(Ui.pill(t("refresh"), false), function()
        self:start()
    end, { padding = px(2), radius = px(26) })
    table.insert(layout, { again })
    table.insert(body, again)
    return layout, body, { { "●", t("refresh") }, { t("key_back"), t("close") } }
end

function SignIn:start()
    self:stop()
    local data, err = Ui.busy(nil, function()
        return Api.start_sign_in()
    end)
    if not data then
        self.code, self.status = nil, Ui.error_text(err)
        return self:refresh()
    end
    self.code, self.status = value(data.user_code), nil
    self.device_token = value(data.device_token)
    self.deadline = os.time() + (value(data.expires_in) or 600)
    local interval = math.max(5, value(data.interval) or 5)
    self.poller = function()
        self:poll(interval)
    end
    UIManager:scheduleIn(interval, self.poller)
    self:refresh()
end

function SignIn:poll(interval)
    self.poller = nil
    if os.time() > (self.deadline or 0) then
        self.code, self.status = nil, t("sign_in_expired")
        return self:refresh()
    end
    local result, err = Api.poll_sign_in(self.device_token)
    if result == true then
        local me = Api.get("/me")
        if type(me) == "table" then
            Store.set_user({ username = value(me.username) })
        end
        UIManager:close(self)
        Ui.toast(t("signed_in", type(me) == "table" and value(me.username) or ""), 2)
        Screens.home()
        return
    end
    if result == nil and err and (err:find("device_login_denied") or err:find("device_login_expired")) then
        self.code = nil
        self.status = err:find("denied") and t("sign_in_declined") or t("sign_in_expired")
        return self:refresh()
    end
    -- Pending, or a network blip: ask again.
    self.poller = function()
        self:poll(interval)
    end
    UIManager:scheduleIn(interval, self.poller)
end

function SignIn:stop()
    if self.poller then
        UIManager:unschedule(self.poller)
        self.poller = nil
    end
end

function SignIn:onClose()
    self:stop()
    UIManager:close(self)
    return true
end

function SignIn:onCloseWidget()
    self:stop()
    Ui.Page.onCloseWidget(self)
end

function Screens.sign_in()
    local page = SignIn:new({ skip_build = true })
    page:build()
    Screens.push(page)
    page:start()
end

-- The Menu key: search, the look, refresh, settings ----------------------------------------

function Screens.menu(page)
    local ButtonDialog = require("ui/widget/buttondialog")
    local dialog
    local function item(text, callback)
        return { {
            text = text,
            callback = function()
                UIManager:close(dialog)
                callback()
            end,
        } }
    end
    local paper = Store.theme() == "paper"
    dialog = ButtonDialog:new({
        title = "MoonRoom",
        buttons = {
            item(t("search"), function()
                Screens.search()
            end),
            item(t("theme") .. ": " .. (paper and t("theme_dark") or t("theme_paper")), function()
                Store.set_theme(paper and "dark" or "paper")
                Screens.restyle()
            end),
            item(t("refresh"), function()
                Screens.home()
            end),
            item(t("server"), function()
                Screens.ask_server()
            end),
            item(t("sign_out"), function()
                Screens.confirm_sign_out()
            end),
            item(t("close"), function() end),
        },
    })
    UIManager:show(dialog)
end

Screens.restyle = function() end

function Screens.ask_server()
    local InputDialog = require("ui/widget/inputdialog")
    local dialog
    dialog = InputDialog:new({
        title = t("server"),
        input = Store.server(),
        buttons = { {
            { text = t("close"), id = "close", callback = function() UIManager:close(dialog) end },
            {
                text = "OK",
                is_enter_default = true,
                callback = function()
                    local text = dialog:getInputText():gsub("%s", "")
                    UIManager:close(dialog)
                    if text:match("^https://[%w%.%-]+[%w/%-]*$") then
                        Store.set_server(text)
                    end
                end,
            },
        } },
    })
    UIManager:show(dialog)
    dialog:onShowKeyboard()
end

function Screens.confirm_sign_out()
    local ConfirmBox = require("ui/widget/confirmbox")
    UIManager:show(ConfirmBox:new({
        text = t("sign_out_confirm"),
        ok_text = t("sign_out"),
        ok_callback = function()
            Ui.busy(nil, function()
                Api.sign_out()
            end)
            Screens.signed_out()
        end,
    }))
end

return Screens
