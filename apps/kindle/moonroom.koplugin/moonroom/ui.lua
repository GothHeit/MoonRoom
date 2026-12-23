--[[--
The building blocks of the MoonRoom screens. There is no touch on a Kindle 4: everything is
reached with the five-way pad, so whatever can be chosen is a `Focusable` that draws a thick
outline when it has focus, and every screen shows which keys do what at the bottom.
--]]

local Blitbuffer = require("ffi/blitbuffer")
local CenterContainer = require("ui/widget/container/centercontainer")
local Device = require("device")
local FocusManager = require("ui/widget/focusmanager")
local FrameContainer = require("ui/widget/container/framecontainer")
local Geom = require("ui/geometry")
local HorizontalGroup = require("ui/widget/horizontalgroup")
local HorizontalSpan = require("ui/widget/horizontalspan")
local ImageWidget = require("ui/widget/imagewidget")
local LeftContainer = require("ui/widget/container/leftcontainer")
local LineWidget = require("ui/widget/linewidget")
local OverlapGroup = require("ui/widget/overlapgroup")
local RightContainer = require("ui/widget/container/rightcontainer")
local TextBoxWidget = require("ui/widget/textboxwidget")
local TextWidget = require("ui/widget/textwidget")
local Theme = require("moonroom/theme")
local UIManager = require("ui/uimanager")
local VerticalGroup = require("ui/widget/verticalgroup")
local VerticalSpan = require("ui/widget/verticalspan")
local i18n = require("moonroom/i18n")
local Screen = Device.screen

local Ui = {}

--- Pixels at 600x800, scaled to this screen.
function Ui.px(n)
    return Screen:scaleBySize(n)
end
local px = Ui.px

Ui.GUTTER = 24
Ui.FOCUS = 3

function Ui.width()
    return Screen:getWidth()
end

function Ui.height()
    return Screen:getHeight()
end

--- One line of text. `kind` serif/sans/bold, `color` a palette key.
function Ui.text(text, kind, size, color, max_width)
    local c = Theme.colors()
    return TextWidget:new({
        text = text,
        face = Theme.face(kind or "sans", size or 17),
        fgcolor = c[color or "text"],
        max_width = max_width,
        padding = 0,
    })
end

--- Wrapped text in a fixed width.
function Ui.paragraph(text, kind, size, color, width, alignment)
    local c = Theme.colors()
    return TextBoxWidget:new({
        text = text,
        face = Theme.face(kind or "sans", size or 17),
        fgcolor = c[color or "text"],
        bgcolor = c.bg,
        width = width,
        alignment = alignment or "left",
    })
end

--- Small bold capitals over a section ("CONTINUE READING").
function Ui.heading(text)
    return Ui.text(text:upper(), "bold", 14, "soft")
end

function Ui.vspace(n)
    return VerticalSpan:new({ width = px(n) })
end

function Ui.hspace(n)
    return HorizontalSpan:new({ width = px(n) })
end

--- A thin line: at least one pixel, whatever the screen.
local function thin(n)
    return math.max(1, math.floor(px(n)))
end
Ui.thin = thin

function Ui.hline(width)
    return LineWidget:new({
        dimen = Geom:new({ w = width, h = thin(1) }),
        background = Theme.colors().line,
    })
end

--- A cover picture at w x h screen pixels, or a flat surface while there is none.
function Ui.cover(path, w, h)
    local c = Theme.colors()
    if path then
        local ok, image = pcall(function()
            return ImageWidget:new({
                file = path,
                width = w,
                height = h,
                scale_factor = 0,
                file_do_cache = false,
            })
        end)
        if ok and image then
            return FrameContainer:new({
                bordersize = 0,
                padding = 0,
                radius = px(8),
                background = c.surface,
                width = w,
                height = h,
                CenterContainer:new({ dimen = Geom:new({ w = w, h = h }), image }),
            })
        end
    end
    return FrameContainer:new({
        bordersize = 0,
        padding = 0,
        radius = px(8),
        background = c.surface,
        width = w,
        height = h,
        VerticalSpan:new({ width = h }),
    })
end

--- A pill: "primary" filled, otherwise outlined.
function Ui.pill(text, primary)
    local c = Theme.colors()
    return FrameContainer:new({
        bordersize = primary and 0 or thin(1.5),
        color = c.strong,
        background = primary and c.pill or c.bg,
        radius = px(22),
        padding = 0,
        padding_left = px(22),
        padding_right = px(22),
        padding_top = px(10),
        padding_bottom = px(10),
        Ui.text(text, "bold", 16, primary and "on_pill" or "text"),
    })
end

--- A small outlined pill, like "New".
function Ui.badge(text)
    local c = Theme.colors()
    return FrameContainer:new({
        bordersize = thin(1.5),
        color = c.text,
        background = c.bg,
        radius = px(12),
        padding = 0,
        padding_left = px(10),
        padding_right = px(10),
        padding_top = px(2),
        padding_bottom = px(2),
        Ui.text(text, "bold", 13, "text"),
    })
end

--- Something the five-way pad can land on. It always has a border of the focus width, drawn
--- in the background colour until it has focus, so gaining focus moves nothing.
local Focusable = FrameContainer:extend({
    callback = nil,
})

function Focusable:init()
    local c = Theme.colors()
    self.bordersize = px(Ui.FOCUS)
    self.color = c.bg
    self.radius = self.radius or px(12)
    self.background = self.background or c.bg
    if FrameContainer.init then
        FrameContainer.init(self)
    end
end

function Focusable:onFocus()
    self.color = Theme.colors().focus
    return true
end

function Focusable:onUnfocus()
    self.color = Theme.colors().bg
    return true
end

Ui.Focusable = Focusable

function Ui.focusable(child, callback, opts)
    opts = opts or {}
    return Focusable:new({
        padding = opts.padding or px(4),
        padding_left = opts.padding_left,
        padding_right = opts.padding_right,
        radius = opts.radius,
        width = opts.width,
        callback = callback,
        child,
    })
end

--- The strip at the top: the wordmark, and the time and battery.
function Ui.status_bar()
    local c = Theme.colors()
    local width = Ui.width()
    local right = os.date("%H:%M")
    local ok, battery = pcall(function()
        return Device:getPowerDevice():getCapacity()
    end)
    if ok and battery then
        right = right .. " · " .. i18n.t("status_battery", battery)
    end
    local logo
    local ok_logo, image = pcall(function()
        return ImageWidget:new({
            file = Theme.asset(c.wordmark),
            height = px(17),
            width = px(71),
            scale_factor = 0,
            alpha = true,
        })
    end)
    if ok_logo and image then
        logo = image
    else
        logo = Ui.text("Moonroom", "serif", 17, "text")
    end
    local height = px(34)
    local inner = width - 2 * px(Ui.GUTTER)
    return VerticalGroup:new({
        FrameContainer:new({
            bordersize = 0,
            padding = 0,
            padding_left = px(Ui.GUTTER),
            padding_right = px(Ui.GUTTER),
            background = c.bg,
            OverlapGroup:new({
                dimen = Geom:new({ w = inner, h = height }),
                LeftContainer:new({ dimen = Geom:new({ w = inner, h = height }), logo }),
                RightContainer:new({
                    dimen = Geom:new({ w = inner, h = height }),
                    Ui.text(right, "sans", 13, "muted"),
                }),
            }),
        }),
        Ui.hline(width),
    })
end

--- The strip at the bottom: which keys do what. `hints` is a list of {key, words}.
function Ui.hint_bar(hints)
    local c = Theme.colors()
    local group = HorizontalGroup:new({})
    for i, hint in ipairs(hints) do
        if i > 1 then
            table.insert(group, Ui.hspace(20))
        end
        table.insert(group, Ui.text(hint[1], "bold", 13, "text"))
        table.insert(group, Ui.hspace(5))
        table.insert(group, Ui.text(hint[2], "sans", 13, "muted"))
    end
    local width = Ui.width()
    return VerticalGroup:new({
        Ui.hline(width),
        FrameContainer:new({
            bordersize = 0,
            padding = 0,
            background = c.bg,
            CenterContainer:new({ dimen = Geom:new({ w = width, h = px(40) }), group }),
        }),
    })
end

--- A thin progress bar.
function Ui.progress_bar(width, fraction)
    local c = Theme.colors()
    local done = math.max(0, math.min(1, fraction or 0))
    local h = px(6)
    local bar = OverlapGroup:new({
        dimen = Geom:new({ w = width, h = h }),
        LineWidget:new({ dimen = Geom:new({ w = width, h = h }), background = c.line }),
    })
    if done > 0 then
        table.insert(bar, LineWidget:new({
            dimen = Geom:new({ w = math.max(h, math.floor(width * done)), h = h }),
            background = c.text,
        }))
    end
    return bar
end

-- Screens -----------------------------------------------------------------------------------

--- A full-screen MoonRoom page. Subclasses build `self.body` (a widget) and `self.layout` (the
--- focus grid of Focusables), and `self.hints`.
local Page = FocusManager:extend({
    covers_fullscreen = true,
    is_always_active = false,
})

function Page:init()
    self.dimen = Geom:new({ x = 0, y = 0, w = Ui.width(), h = Ui.height() })
    self.key_events = self.key_events or {}
    self.key_events.Close = { { Device.input.group.Back } }
    self.key_events.ShowMenu = { { "Menu" } }
    self.key_events.Keyboard = { { "Keyboard" } }
    self.key_events.PageNext = { { Device.input.group.PgFwd } }
    self.key_events.PagePrev = { { Device.input.group.PgBack } }
    self.layout = self.layout or {}
    -- Pages that fetch their data first are built once it has arrived.
    if not self.skip_build then
        self:build()
    end
end

--- Lay the page out again (after data arrived or the look changed), keeping the focus.
function Page:build()
    local c = Theme.colors()
    local layout, body, hints = self:render()
    self.layout = layout or {}
    local width, height = Ui.width(), Ui.height()
    local top = Ui.status_bar()
    local bottom = Ui.hint_bar(hints or {})
    local free = height - top:getSize().h - bottom:getSize().h
    self[1] = FrameContainer:new({
        bordersize = 0,
        padding = 0,
        background = c.bg,
        width = width,
        height = height,
        VerticalGroup:new({
            align = "left",
            top,
            FrameContainer:new({
                bordersize = 0,
                padding = 0,
                padding_left = px(Ui.GUTTER),
                padding_right = px(Ui.GUTTER),
                background = c.bg,
                height = free,
                width = width,
                VerticalGroup:new({ align = "left", body }),
            }),
            bottom,
        }),
    })
    local y = math.min(self.selected and self.selected.y or 1, #self.layout)
    local row = self.layout[y]
    if row then
        local x = math.min(self.selected and self.selected.x or 1, #row)
        self.selected = { x = x, y = y }
        self:moveFocusTo(x, y, FocusManager.FORCED_FOCUS)
    end
end

function Page:refresh()
    self:build()
    UIManager:setDirty(self, "ui")
end

function Page:onPress()
    local item = self:getFocusItem()
    if item and item.callback then
        item.callback()
        return true
    end
    return true
end

function Page:onClose()
    UIManager:close(self)
    return true
end

function Page:onShowMenu()
    if self.menu then
        self:menu()
    end
    return true
end

function Page:onKeyboard()
    if self.keyboard then
        self:keyboard()
    end
    return true
end

function Page:onPageNext()
    if self.page_next then
        self:page_next()
    end
    return true
end

function Page:onPagePrev()
    if self.page_prev then
        self:page_prev()
    end
    return true
end

-- Set by main.lua: told when a page goes away, to keep the list of open pages right.
Ui.on_closed = function() end

function Page:onCloseWidget()
    Ui.on_closed(self)
end

function Page:onShow()
    UIManager:setDirty(self, "full")
end

Ui.Page = Page

--- The usual ways a call fails, in words.
function Ui.error_text(err)
    if err == "offline" then
        return i18n.t("offline")
    end
    if type(err) == "string" and err:find("upstream_failed") then
        return i18n.t("source_error")
    end
    return i18n.t("server_error")
end

function Ui.toast(text, timeout)
    local InfoMessage = require("ui/widget/infomessage")
    UIManager:show(InfoMessage:new({ text = text, timeout = timeout or 3 }))
end

--- Run `work` while "Loading…" shows (the Kindle blocks on the network anyway).
function Ui.busy(text, work)
    local InfoMessage = require("ui/widget/infomessage")
    local message = InfoMessage:new({ text = text or i18n.t("loading") })
    UIManager:show(message)
    UIManager:forceRePaint()
    local ok, a, b = pcall(work)
    UIManager:close(message)
    if not ok then
        require("logger").warn("MoonRoom:", a)
        return nil, "crash"
    end
    return a, b
end

return Ui
