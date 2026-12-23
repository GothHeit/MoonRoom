--[[--
Cover pictures, kept on the Kindle once fetched. MyAnimeList's small covers (about 225x320) are
already the right size for a 600x800 screen, so they are fetched as they are.
--]]

local Api = require("moonroom/api")
local Store = require("moonroom/store")
local lfs = require("libs/libkoreader-lfs")

local Covers = {}

local function dir()
    local path = Store.download_dir() .. "/covers"
    if lfs.attributes(path, "mode") ~= "directory" then
        lfs.mkdir(path)
    end
    return path
end

--- The local file of a title's cover, fetching it the first time; nil when there is none.
function Covers.path(card)
    if type(card) ~= "table" or not Api.value(card.id) then
        return nil
    end
    local file = dir() .. "/" .. tostring(card.id) .. ".jpg"
    if lfs.attributes(file, "mode") == "file" then
        return file
    end
    local picture = Api.value(card.main_picture)
    local url = type(picture) == "table" and (Api.value(picture.medium) or Api.value(picture.large))
    -- Only https pictures from MyAnimeList's image host.
    if type(url) ~= "string" or not url:match("^https://cdn%.myanimelist%.net/") then
        return nil
    end
    if Api.fetch_public(url, file) then
        return file
    end
    return nil
end

return Covers
