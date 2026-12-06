-- watch_capture2.lua  —— 君主/武将状态变化监视（Mesen 2 沙箱安全版）
--
-- 为什么要重写：
--   第一版 watch_capture.lua 用 io.open 写文件，而 Mesen 2 的 Lua 沙箱不提供 io 库，
--   所以 capture_watch.txt 永远不会生成（实测：全盘无此文件）。本版只用 emu.log，
--   并把摘要直接显示在屏幕上，不需要写任何文件。
--
-- 为什么改监视范围：
--   静态已确认全 ROM 没有任何指令写入 $7F:8C40 这张 5 字节表（44 处引用全是读，
--   只有开局一次 MVN 从 $04:C076 整块装载 1119 字节 = 224×5）。
--   真正会变的是 $7E:0800 起的 22 字节记录，本版只记 +0/+1/+2 三个字节
--   （身份 / 归属城 / 保留），避免兵力士气每帧刷屏。
--
-- 用法：Mesen-S/Mesen2 载入补丁版 ROM → 载入本脚本 → 打一场（攻城战、野战都行）
--       → 结束后看「脚本窗口 / Script Window」的文字，或看屏幕上的摘要。

local REC_BASE   = 0x7E0800
local REC_END    = 0x7E16FF          -- 224 × 22 = 4928 → $1340
local TBL_BASE   = 0x7F8C40
local TBL_END    = 0x7F90A5          -- 224 × 5 = 1120
local MAXLOG     = 400

local LOG  = {}                      -- 逐条记录
local N    = 0
local BYPC = {}                      -- PC -> 次数
local BYID = {}                      -- 武将 ID -> 次数

local function log(s)
  emu.log("[cap] " .. s)
end

local function hex(v, n)
  if v == nil then return "??" end
  local s = string.format("%X", v)
  while #s < n do s = "0" .. s end
  return s
end

local function st()
  local ok, s = pcall(function() return emu.getState() end)
  if ok and type(s) == "table" then return s end
  return {}
end

-- 君主表 $7E:1DCC，stride 5，15 项，第 0 字节是君主 ID。
-- 命中时返回据点势力号，否则返回 nil。
local function lordFaction(id)
  for k = 0, 14 do
    local v = emu.read(0x7E1DCC + 5 * k, emu.memType.snesMemory)
    if v ~= nil and v == id then return k end
  end
  return nil
end

-- 记录一次写入
local function record(addr, value, tag)
  N = N + 1
  local s   = st()
  local pc  = s.pc or 0
  local dbr = s.dbr or 0
  BYPC[pc] = (BYPC[pc] or 0) + 1
  if N <= MAXLOG then
    local line
    if tag == "rec" then
      local off   = addr - REC_BASE
      local id    = math.floor(off / 22)
      local field = off % 22
      BYID[id] = (BYID[id] or 0) + 1
      local mark = ""
      if field == 1 then
        local f = lordFaction(id)
        if f ~= nil then
          mark = string.format("  ★君主（势力%d）", f)
        end
      end
      line = string.format("#%d 武将ID=%d 字段+%d  新值=$%s  PC=%02X:%s  DBR=%02X%s",
        N, id, field, hex(value, 2), dbr, hex(pc % 0x10000, 4), dbr, mark)
    else
      line = string.format("#%d 在野表 $%s 新值=$%s  PC=%02X:%s",
        N, hex(addr % 0x10000, 4), hex(value, 2), dbr, hex(pc % 0x10000, 4))
    end
    LOG[#LOG + 1] = line
    log(line)
  end
end

-- 22 字节记录：只关心 +0/+1/+2
local function onRecWrite(addr, value)
  local off = addr - REC_BASE
  if off < 0 then return end
  local field = off % 22
  if field > 2 then return end
  local ok = pcall(record, addr, value, "rec")
  if not ok then log("记录出错 @ " .. hex(addr, 6)) end
end

local function onTblWrite(addr, value)
  local ok = pcall(record, addr, value, "tbl")
  if not ok then log("记录出错 @ " .. hex(addr, 6)) end
end

emu.addMemoryCallback(onRecWrite, emu.memType.snesMemory, REC_BASE, REC_END, emu.callbackType.write)
emu.addMemoryCallback(onTblWrite, emu.memType.snesMemory, TBL_BASE, TBL_END, emu.callbackType.write)

log("开始监视：22字节记录 +0/+1/+2（" .. hex(REC_BASE, 6) .. "-" .. hex(REC_END, 6) ..
    "）与在野表（" .. hex(TBL_BASE, 6) .. "-" .. hex(TBL_END, 6) .. "）")

-- 每 300 帧把当前最热的写入点显示到屏幕上，方便截图
local frame = 0
local shownPc = -1
emu.addEventCallback(function()
  frame = frame + 1
  if frame % 300 ~= 0 then return end
  if N == 0 then
    if frame == 300 then
      log("300 帧内零写入 —— 正常，这些字节只在事件（登场/撤退/死亡/俘虏）时变。")
    end
    return
  end
  local top, topn = -1, 0
  for pc, n in pairs(BYPC) do
    if n > topn then top, topn = pc, n end
  end
  if top ~= shownPc then
    shownPc = top
    local s = st()
    local msg = string.format("写入计数 %d，最多来自 PC=%s（%d 次）",
      N, hex(top, 4), topn)
    log(msg)
    if emu.displayMessage then
      pcall(function() emu.displayMessage(msg, 300) end)
    end
  end
end, emu.eventType.endFrame)

-- 收尾：把按 PC 汇总与按武将汇总打到日志里
local function dump()
  log("===== 按 PC 汇总 =====")
  local ks = {}
  for pc in pairs(BYPC) do ks[#ks + 1] = pc end
  table.sort(ks)
  for _, pc in ipairs(ks) do
    log(string.format("  PC=%s  %d 次", hex(pc, 4), BYPC[pc]))
  end
  log("===== 涉及武将 =====")
  local ids = {}
  for id in pairs(BYID) do ids[#ids + 1] = id end
  table.sort(ids)
  for _, id in ipairs(ids) do
    log(string.format("  ID=%d  %d 次", id, BYID[id]))
  end
end

emu.addEventCallback(function() pcall(dump) end, emu.eventType.scriptEnded)
