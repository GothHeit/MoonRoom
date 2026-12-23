--[[--
Talking to MoonRoom. The Kindle has no browser, so it can't use the website's cookies: it signs
in with a code approved on a phone (like the TV) and then sends a bearer token. The server only
lets it reach the routes it needs, under /kindle/api.

Every call returns `data, err`: `err` is nil, "offline", "signed_out", or "http_<status>" with
the server's error code when it sent one.
--]]

local Store = require("moonroom/store")
local http = require("socket.http")
local json = require("json")
local logger = require("logger")
local ltn12 = require("ltn12")
local socket = require("socket")
local socketutil = require("socketutil")

local USER_AGENT = "MoonRoom-KOReader/1.0 (Kindle)"
-- Answers that mean "the access token is no good", the only 401s a refresh can fix.
local AUTH_CODES = { not_authenticated = true, invalid_token = true }

local Api = {}

local function base()
    return Store.server() .. "/kindle/api"
end

--- JSON nulls arrive as a special value: anything that isn't plain data counts as nothing.
function Api.value(v)
    local kind = type(v)
    if kind == "string" or kind == "number" or kind == "boolean" or kind == "table" then
        return v
    end
    return nil
end

--- Percent-encode one part of a URL (a path segment or a query value).
function Api.escape(value)
    return (tostring(value):gsub("[^%w%-%._~]", function(c)
        return string.format("%%%02X", string.byte(c))
    end))
end

local function encode_query(params)
    if not params then
        return ""
    end
    local parts = {}
    for k, v in pairs(params) do
        if v ~= nil then
            table.insert(parts, k .. "=" .. Api.escape(v))
        end
    end
    table.sort(parts)
    return #parts > 0 and ("?" .. table.concat(parts, "&")) or ""
end

--- One HTTP exchange. `sink` is where the body goes; returns the status code (a number), or
--- nil and a reason when the network failed.
local function exchange(method, url, body, token, sink, large)
    local headers = {
        ["User-Agent"] = USER_AGENT,
        ["Accept"] = "application/json",
        ["Accept-Encoding"] = "identity",
    }
    if token then
        headers["Authorization"] = "Bearer " .. token
    end
    local source
    if body ~= nil then
        local text = json.encode(body)
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = tostring(#text)
        source = ltn12.source.string(text)
    elseif method ~= "GET" then
        headers["Content-Length"] = "0"
    end
    if large then
        socketutil:set_timeout(socketutil.FILE_BLOCK_TIMEOUT, socketutil.FILE_TOTAL_TIMEOUT)
    else
        socketutil:set_timeout(socketutil.LARGE_BLOCK_TIMEOUT, socketutil.LARGE_TOTAL_TIMEOUT)
    end
    local code, _, status = socket.skip(1, http.request({
        url = url,
        method = method,
        headers = headers,
        source = source,
        sink = sink,
    }))
    socketutil:reset_timeout()
    if type(code) ~= "number" then
        logger.warn("MoonRoom: request failed", method, url, code, status)
        return nil, "offline"
    end
    return code
end

local function decode(chunks)
    local text = table.concat(chunks)
    if text == "" then
        return nil
    end
    local ok, data = pcall(json.decode, text)
    return ok and data or nil
end

local function error_code(data)
    local err = type(data) == "table" and Api.value(data.error)
    return type(err) == "table" and Api.value(err.code) or nil
end

--- Swap the refresh token for a new pair. False when the session is over.
function Api.refresh()
    local tokens = Store.tokens()
    if not tokens or not tokens.refresh_token then
        return false, "signed_out"
    end
    local chunks = {}
    local code, err = exchange("POST", base() .. "/auth/refresh",
        { refresh_token = tokens.refresh_token }, nil, ltn12.sink.table(chunks))
    if not code then
        return false, err
    end
    local data = decode(chunks)
    if code == 200 and type(data) == "table" and Api.value(data.access_token) then
        -- Saved before anything else: the old refresh token is spent now.
        Store.set_tokens(data)
        return true
    end
    if code == 401 then
        Store.sign_out()
        return false, "signed_out"
    end
    return false, "http_" .. code
end

--- A signed-in call, refreshing the session once if the access token ran out.
local function authed(method, path, body, sink_for, large)
    for attempt = 1, 2 do
        local tokens = Store.tokens()
        if not tokens then
            return nil, "signed_out"
        end
        local chunks = {}
        local sink, finish = sink_for(chunks)
        local code, err = exchange(method, base() .. path, body, tokens.access_token, sink, large)
        if not code then
            return nil, err
        end
        if code == 401 and attempt == 1 then
            local data = decode(chunks)
            local reason = error_code(data)
            if reason == nil or AUTH_CODES[reason] then
                local ok, why = Api.refresh()
                if not ok then
                    return nil, why
                end
            else
                return nil, "http_401"
            end
        elseif code >= 200 and code < 300 then
            return finish(chunks, code)
        else
            local reason = error_code(decode(chunks))
            return nil, "http_" .. code .. (reason and (":" .. reason) or "")
        end
    end
    return nil, "signed_out"
end

local function json_sink(chunks)
    return ltn12.sink.table(chunks), function(c, code)
        if code == 204 then
            return true
        end
        return decode(c) or true
    end
end

function Api.get(path, params)
    return authed("GET", path .. encode_query(params), nil, json_sink)
end

function Api.put(path, body)
    return authed("PUT", path, body, json_sink)
end

function Api.post(path, body)
    return authed("POST", path, body, json_sink)
end

function Api.patch(path, body)
    return authed("PATCH", path, body, json_sink)
end

--- Download a file (a chapter) to `dest`. It lands under a temporary name and is moved into
--- place only when complete, so a dropped connection never leaves half a chapter.
function Api.download(path, params, dest)
    local part = dest .. ".part"
    local data, err = authed("GET", path .. encode_query(params), nil, function(chunks)
        local file = io.open(part, "wb")
        if not file then
            return ltn12.sink.table(chunks), function()
                return nil
            end
        end
        -- Error answers are small JSON: they go to the file too, and are read back from it.
        return ltn12.sink.file(file), function()
            return true
        end
    end, true)
    if not data then
        -- The error body (if any) went to the file: read the reason from it.
        local file = io.open(part, "rb")
        if file then
            local text = file:read("*a")
            file:close()
            local ok, body = pcall(json.decode, text or "")
            local reason = ok and error_code(body)
            if reason and err and not err:find(":") then
                err = err .. ":" .. reason
            end
        end
        os.remove(part)
        return nil, err
    end
    os.remove(dest)
    local ok = os.rename(part, dest)
    if not ok then
        return nil, "disk"
    end
    return true
end

-- Signing in with a code (no session yet) ---------------------------------------------------

local function anonymous(path, body)
    local chunks = {}
    local code, err = exchange("POST", base() .. path, body, nil, ltn12.sink.table(chunks))
    if not code then
        return nil, err
    end
    local data = decode(chunks)
    if code >= 200 and code < 300 then
        return data or true
    end
    local reason = error_code(data)
    return nil, "http_" .. code .. (reason and (":" .. reason) or "")
end

--- Ask for a sign-in code: {device_token, user_code, expires_in, interval}.
function Api.start_sign_in()
    return anonymous("/auth/device", { kind = "kindle" })
end

--- "pending", or true once approved (the session is then saved), or nil and a reason.
function Api.poll_sign_in(device_token)
    local data, err = anonymous("/auth/device/token", { device_token = device_token })
    if not data then
        return nil, err
    end
    if Api.value(data.status) == "approved" and type(Api.value(data.tokens)) == "table" then
        Store.set_tokens(data.tokens)
        return true
    end
    return "pending"
end

function Api.sign_out()
    local tokens = Store.tokens()
    if tokens and tokens.refresh_token then
        anonymous("/auth/logout", { refresh_token = tokens.refresh_token })
    end
    Store.sign_out(true)
end

--- Plain GET of a public file (a cover picture), no session sent. True when saved.
function Api.fetch_public(url, dest)
    local part = dest .. ".part"
    local file = io.open(part, "wb")
    if not file then
        return false
    end
    local code = exchange("GET", url, nil, nil, ltn12.sink.file(file))
    if code ~= 200 then
        os.remove(part)
        return false
    end
    os.remove(dest)
    return os.rename(part, dest) and true or false
end

return Api
