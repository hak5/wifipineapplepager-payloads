#!/usr/bin/env lua
-- jbdraw.lua - fast single-process framebuffer compositor for Pager Jukebox.
-- Does in-memory what the bash fallback does with hundreds of dd forks: stamps
-- the glyph-atlas title/counter/times and the progress fill into base.raw and
-- writes one full 222x480 RGB565 frame. Produces byte-identical output to the
-- computer-side reference (tools/gen_ui.py), so correctness is preserved.
--
-- usage: lua jbdraw.lua <frames_dir> <out> <mode> <title> <counter> <elapsed> <total>
--   out    : /dev/fb0 (or a file, for verification)
--   mode   : play | pause
--   elapsed: seconds (integer)
--   total  : seconds (<=0 or empty = unknown; no proportional fill)

local dir     = arg[1]
local outpath = arg[2]
local mode    = arg[3] or "play"
local title   = arg[4] or ""
local counter = arg[5] or ""
local elapsed = tonumber(arg[6]) or 0
local total   = tonumber(arg[7]); if total and total <= 0 then total = nil end

local L = dofile(dir .. "/frames/layout.lua")

local function readfile(p)
  local f = io.open(p, "rb"); if not f then return nil end
  local d = f:read("*a"); f:close(); return d
end

local base = readfile(dir .. "/frames/base.raw")
if not base then os.exit(1) end
local rows = {}
for i = 0, L.FB_H - 1 do rows[i] = base:sub(i * L.STRIDE + 1, (i + 1) * L.STRIDE) end

-- overlay a pre-rotated tile (CW rows x CH cols) at landscape (lx, ly)
local function stamp(bytes, CW, CH, lx, ly)
  local coloff = (L.FB_W - ly - CH) * 2
  local rowlen = CH * 2
  for r = 0, CW - 1 do
    local ri = lx + r
    local seg = bytes:sub(r * rowlen + 1, r * rowlen + rowlen)
    local row = rows[ri]
    rows[ri] = row:sub(1, coloff) .. seg .. row:sub(coloff + rowlen + 1)
  end
end

local cache = {}
local function tile(prefix, code)
  local key = prefix .. code
  local v = cache[key]
  if v == nil then
    v = readfile(dir .. "/frames/glyphs/" .. prefix .. "_" .. string.format("%02X", code) .. ".raw") or false
    cache[key] = v
  end
  return v
end

local function stamp_string(s, prefix, cell, lx, ly, max, right)
  s = s:upper()
  if #s > max then s = s:sub(1, max) end
  if right then lx = lx + (max - #s) * cell.CW end
  for i = 1, #s do
    local t = tile(prefix, s:byte(i)) or tile(prefix, 32)
    if t then stamp(t, cell.CW, cell.CH, lx + (i - 1) * cell.CW, ly) end
  end
end

local function fill_rows(n)
  local P = L.P
  if n > P.W then n = P.W end
  if n < 0 then n = 0 end
  local fb = readfile(dir .. "/frames/fill.raw")
  local coloff = (L.FB_W - P.LY - P.TH) * 2
  local rowlen = P.TH * 2
  for r = 0, n - 1 do
    local ri = P.LX + r
    local seg = fb:sub(r * rowlen + 1, r * rowlen + rowlen)
    local row = rows[ri]
    rows[ri] = row:sub(1, coloff) .. seg .. row:sub(coloff + rowlen + 1)
  end
end

local function mmss(s)
  if not s or s < 0 then return "--:--" end
  return string.format("%02d:%02d", math.floor(s / 60), s % 60)
end

stamp_string(counter, "S", L.S, L.C.LX, L.C.LY, L.C.MAX)
stamp_string(title,   "B", L.B, L.T.LX, L.T.LY, L.T.MAX)
stamp_string(mmss(total),   "S", L.S, L.TT.LX, L.TT.LY, L.TT.MAX, true)
stamp_string(mmss(elapsed), "S", L.S, L.TE.LX, L.TE.LY, L.TE.MAX)
if total then fill_rows(math.floor(L.P.W * elapsed / total)) end

if mode == "pause" then
  local pb = readfile(dir .. "/frames/paused.raw")
  if pb then stamp(pb, L.PB.W, L.PB.CH, L.PB.LX, L.PB.LY) end
end

local out = io.open(outpath, "wb")
if not out then os.exit(1) end
out:write(table.concat(rows, "", 0, L.FB_H - 1))
out:close()
