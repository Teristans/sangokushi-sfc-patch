-- watch_capture.lua
-- 用途：抓「谁把武将写进俘虏表 $7F:8C40」——把写入指令的 PC 和寄存器打出来。
--       静态已经确认：全 ROM 只有 4 处直接读这张表（BF 40 8C 7F），
--       没有任何一条直接写（9D/99/8D/9F 40 8C 均不存在），所以写入必然走指针，
--       只能靠运行时写监视定位。
-- 用法：Mesen-S 载入打过补丁的 ROM → 载入本脚本 → 打一场能产生俘虏的战斗
--       （最省事：攻城取胜，或野战后抓住敌将）→ 战后看 watchers 输出。
-- 产物：同目录 capture_watch.txt（若不可写则只进脚本窗口），按 PC 汇总。

local MAXLOG = 600            -- 最多记 600 行，避免刷屏
local LOGPATH = "C:/Users/Smart/WorkBuddy/2026-12-06-09-11-09/capture_watch.txt"

local BASE, END_ = 0x7F8C40, 0x7F90A6    -- 5 字节 × 225 条的整段
local BYPC = {}               -- PC -> 命中次数
local n = 0

local function log(msg)
  emu.log("[cap] " .. msg)
  local f = io.open(LOGPATH, "a")
  if f then f:write(msg .. "\n"); f:close() end
end

local function st()
  local ok, s = pcall(function() return emu.getState() end)
  if ok and type(s) == "table" then return s end
  return nil
end

local function hex(v)
  if v == nil then return "??" end
  return string.format("%04X", v)
end

local function onWrite()
  n = n + 1
  local s = st()
  local pc = s and s.pc or -1
  local key = pc
  BYPC[key] = (BYPC[key] or 0) + 1
  if n <= MAXLOG then
    local a = s and s.a or 0
    local x = s and s.x or 0
    local y = s and s.y or 0
    local dbr = s and s.dbr or 0
    local d = s and s.d or 0
    local k = s and s.k or nil          -- Mesen 2 的 K（程序 bank），没有就留空
    log(string.format("#%d  PC=%06X K=%s  A=%s X=%s Y=%s DBR=%02X D=%02X  $6D=%02X $0450=%02X $0448=%02X",
      n, pc, k and string.format("%02X", k) or "??", hex(a), hex(x), hex(y), dbr, d,
      emu.read(0x6D, emu.memType.snesMemory), emu.read(0x450, emu.memType.snesMemory),
      emu.read(0x448, emu.memType.snesMemory)))
  end
end

local function report()
  log("=== 写入来源汇总（PC -> 次数）===")
  local keys = {}
  for k in pairs(BYPC) do keys[#keys + 1] = k end
  table.sort(keys)
  for _, k in ipairs(keys) do
    log(string.format("  PC=%06X  %d 次", k, BYPC[k]))
  end
  log("判读：出现次数最多、且不在 0x00D5xx（初始化）里的那个 PC 就是战斗结算的写俘虏代码。")
  log("下一步：把该 PC 附近 60 字节发我，我据此定位君主特判。")
end

emu.addMemoryCallback(onWrite, emu.memType.snesMemory, BASE, END_, emu.callbackType.write)
log(string.format("开始监视 $7F:%04X-$7F:%04X 写入（%s）", BASE % 0x10000, END_ % 0x10000, os.date()))

local frame, lastDone = 0, false
emu.addEventCallback(function()
  frame = frame + 1
  if frame % 600 == 0 and n > 0 then
    local ok = pcall(report)
    lastDone = ok
  end
  if frame == 600 and n == 0 then
    log("600 帧内没有任何写入：俘虏表这 600 帧没被碰过，正常（只在战斗结算时写）。")
  end
end, emu.eventType.endFrame)
