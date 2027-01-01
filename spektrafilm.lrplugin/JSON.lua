--[[ Minimal JSON encoder/decoder for the spektrafilm plugin (no third-party code). ]]

local JSON = {}

local escapes = { ['"'] = '\\"', ['\\'] = '\\\\', ['\b'] = '\\b', ['\f'] = '\\f',
                  ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }

local function isArray(t)
    local n = 0
    for k in pairs(t) do
        if type(k) ~= 'number' or k < 1 or k % 1 ~= 0 then return false end
        n = n + 1
    end
    for i = 1, n do
        if t[i] == nil then return false end
    end
    return true, n
end

local encodeValue

local function encodeString(s)
    -- Explicit byte range: '%c' also matches 0x80-0x9F on some C runtimes and breaks UTF-8.
    return '"' .. s:gsub('[%z\1-\31"\\]', function(c)
        return escapes[c] or string.format('\\u%04x', c:byte())
    end) .. '"'
end

encodeValue = function(v, indent, depth)
    local t = type(v)
    if v == nil or v == JSON.null then
        return 'null'
    elseif t == 'boolean' then
        return tostring(v)
    elseif t == 'number' then
        if v ~= v or v == math.huge or v == -math.huge then return 'null' end
        if v % 1 == 0 and math.abs(v) < 1e15 then return string.format('%d', v) end
        return string.format('%.10g', v)
    elseif t == 'string' then
        return encodeString(v)
    elseif t == 'table' then
        local nl, pad, pad2 = '', '', ''
        if indent then
            nl = '\n'
            pad = string.rep(indent, depth)
            pad2 = string.rep(indent, depth + 1)
        end
        local arr, n = isArray(v)
        local parts = {}
        if arr and (n > 0 or getmetatable(v) ~= JSON.objectMeta) then
            if n == 0 then return '[]' end
            for i = 1, n do parts[i] = pad2 .. encodeValue(v[i], indent, depth + 1) end
            return '[' .. nl .. table.concat(parts, ',' .. nl) .. nl .. pad .. ']'
        end
        local keys = {}
        for k in pairs(v) do keys[#keys + 1] = tostring(k) end
        table.sort(keys)
        if #keys == 0 then return '{}' end
        for i, k in ipairs(keys) do
            local val = v[k]
            if val == nil then val = v[tonumber(k)] end
            parts[i] = pad2 .. encodeString(k) .. ':' .. (indent and ' ' or '') .. encodeValue(val, indent, depth + 1)
        end
        return '{' .. nl .. table.concat(parts, ',' .. nl) .. nl .. pad .. '}'
    end
    error('JSON: cannot encode value of type ' .. t)
end

JSON.null = setmetatable({}, { __tostring = function() return 'null' end })
JSON.objectMeta = {}

-- Mark a (possibly empty) table so that it is encoded as {} instead of [].
function JSON.object(t)
    return setmetatable(t or {}, JSON.objectMeta)
end

function JSON.encode(v, pretty)
    return encodeValue(v, pretty and '  ' or nil, 0)
end

-- Decoder -------------------------------------------------------------------

local function decodeError(str, pos, msg)
    error(string.format('JSON: %s at position %d near %q', msg, pos, str:sub(pos, pos + 20)), 0)
end

local function skip(str, pos)
    return str:find('[^ \t\r\n]', pos) or #str + 1
end

local function utf8char(cp)
    if cp < 0x80 then return string.char(cp) end
    if cp < 0x800 then return string.char(0xC0 + math.floor(cp / 0x40), 0x80 + cp % 0x40) end
    if cp < 0x10000 then
        return string.char(0xE0 + math.floor(cp / 0x1000), 0x80 + math.floor(cp / 0x40) % 0x40, 0x80 + cp % 0x40)
    end
    return string.char(0xF0 + math.floor(cp / 0x40000), 0x80 + math.floor(cp / 0x1000) % 0x40,
        0x80 + math.floor(cp / 0x40) % 0x40, 0x80 + cp % 0x40)
end

local decodeValue

local function decodeString(str, pos)
    local buf, i = {}, pos + 1
    while true do
        local c = str:sub(i, i)
        if c == '' then decodeError(str, pos, 'unterminated string') end
        if c == '"' then return table.concat(buf), i + 1 end
        if c == '\\' then
            local e = str:sub(i + 1, i + 1)
            local map = { b = '\b', f = '\f', n = '\n', r = '\r', t = '\t', ['"'] = '"', ['\\'] = '\\', ['/'] = '/' }
            if map[e] then
                buf[#buf + 1] = map[e]
                i = i + 2
            elseif e == 'u' then
                local cp = tonumber(str:sub(i + 2, i + 5), 16)
                if not cp then decodeError(str, i, 'bad unicode escape') end
                i = i + 6
                if cp >= 0xD800 and cp <= 0xDBFF and str:sub(i, i + 1) == '\\u' then
                    local lo = tonumber(str:sub(i + 2, i + 5), 16)
                    if lo and lo >= 0xDC00 and lo <= 0xDFFF then
                        cp = 0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00)
                        i = i + 6
                    end
                end
                buf[#buf + 1] = utf8char(cp)
            else
                decodeError(str, i, 'bad escape')
            end
        else
            local j = str:find('["\\]', i)
            if not j then decodeError(str, pos, 'unterminated string') end
            buf[#buf + 1] = str:sub(i, j - 1)
            i = j
        end
    end
end

decodeValue = function(str, pos)
    pos = skip(str, pos)
    local c = str:sub(pos, pos)
    if c == '{' then
        local obj = {}
        pos = skip(str, pos + 1)
        if str:sub(pos, pos) == '}' then return obj, pos + 1 end
        while true do
            pos = skip(str, pos)
            if str:sub(pos, pos) ~= '"' then decodeError(str, pos, 'expected string key') end
            local key
            key, pos = decodeString(str, pos)
            pos = skip(str, pos)
            if str:sub(pos, pos) ~= ':' then decodeError(str, pos, "expected ':'") end
            obj[key], pos = decodeValue(str, pos + 1)
            pos = skip(str, pos)
            local d = str:sub(pos, pos)
            if d == '}' then return obj, pos + 1 end
            if d ~= ',' then decodeError(str, pos, "expected ',' or '}'") end
            pos = pos + 1
        end
    elseif c == '[' then
        local arr, n = {}, 0
        pos = skip(str, pos + 1)
        if str:sub(pos, pos) == ']' then return arr, pos + 1 end
        while true do
            n = n + 1
            arr[n], pos = decodeValue(str, pos)
            pos = skip(str, pos)
            local d = str:sub(pos, pos)
            if d == ']' then return arr, pos + 1 end
            if d ~= ',' then decodeError(str, pos, "expected ',' or ']'") end
            pos = pos + 1
        end
    elseif c == '"' then
        return decodeString(str, pos)
    elseif str:sub(pos, pos + 3) == 'true' then
        return true, pos + 4
    elseif str:sub(pos, pos + 4) == 'false' then
        return false, pos + 5
    elseif str:sub(pos, pos + 3) == 'null' then
        return nil, pos + 4
    else
        local num = str:match('^-?%d+%.?%d*[eE]?[-+]?%d*', pos)
        if not num or num == '' then decodeError(str, pos, 'unexpected character') end
        return tonumber(num), pos + #num
    end
end

function JSON.decode(str)
    if type(str) ~= 'string' then error('JSON: expected a string') end
    str = str:gsub('^\239\187\191', '')
    local value, pos = decodeValue(str, 1)
    pos = skip(str, pos)
    if pos <= #str then decodeError(str, pos, 'trailing garbage') end
    return value
end

return JSON
