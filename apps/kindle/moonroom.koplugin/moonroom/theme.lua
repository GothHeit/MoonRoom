--[[--
MoonRoom's look on e-ink. The site is dark plum with lilac; an e-ink screen has 16 greys, so the
tokens keep their roles and turn grey: "dark" (the default, like the site) and "paper" (black on
white, the classic e-reader look). Fonts are the site's: Instrument Serif for headings and
Manrope for everything else, with KOReader's Noto fonts when they aren't installed.
--]]

local Blitbuffer = require("ffi/blitbuffer")
local Font = require("ui/font")
local Store = require("moonroom/store")

local Theme = {}

local PALETTES = {
    dark = {
        bg = Blitbuffer.COLOR_BLACK,
        surface = Blitbuffer.gray(0.87), -- #222
        line = Blitbuffer.gray(0.73), -- #444
        strong = Blitbuffer.gray(0.53), -- #777
        text = Blitbuffer.COLOR_WHITE,
        soft = Blitbuffer.COLOR_LIGHT_GRAY,
        muted = Blitbuffer.COLOR_GRAY,
        numeral = Blitbuffer.gray(0.6),
        pill = Blitbuffer.COLOR_WHITE,
        on_pill = Blitbuffer.COLOR_BLACK,
        focus = Blitbuffer.COLOR_WHITE,
        moon = "moon-white.svg",
        wordmark = "wordmark-white.svg",
    },
    paper = {
        bg = Blitbuffer.COLOR_WHITE,
        surface = Blitbuffer.COLOR_GRAY_E,
        line = Blitbuffer.COLOR_GRAY_B,
        strong = Blitbuffer.gray(0.53),
        text = Blitbuffer.COLOR_BLACK,
        soft = Blitbuffer.gray(0.8),
        muted = Blitbuffer.gray(0.67),
        numeral = Blitbuffer.COLOR_GRAY_9,
        pill = Blitbuffer.COLOR_BLACK,
        on_pill = Blitbuffer.COLOR_WHITE,
        focus = Blitbuffer.COLOR_BLACK,
        moon = "moon-black.svg",
        wordmark = "wordmark-black.svg",
    },
}

local FONTS = {
    serif = { "InstrumentSerif-Regular.ttf", "NotoSerif-Regular.ttf" },
    sans = { "Manrope-Regular.ttf", "NotoSans-Regular.ttf" },
    bold = { "Manrope-Bold.ttf", "NotoSans-Bold.ttf" },
}

local plugin_dir

function Theme.set_plugin_dir(dir)
    plugin_dir = dir
end

function Theme.asset(name)
    return plugin_dir .. "/" .. name
end

function Theme.colors()
    return PALETTES[Store.theme()]
end

--- A font face: kind is "serif", "sans" or "bold"; size in pixels at 600x800.
function Theme.face(kind, size)
    for _, name in ipairs(FONTS[kind]) do
        local ok, face = pcall(Font.getFace, Font, name, size)
        if ok and face then
            return face
        end
    end
    return Font:getFace("cfont", size)
end

return Theme
