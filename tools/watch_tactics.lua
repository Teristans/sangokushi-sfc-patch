-- watch_tactics.lua —— 计策判定探针（Mesen 2 沙箱安全版，不写文件）
--
-- 目的：回答「离间计到底读不读兵法、读的是哪一段、算出的效果是多少」。
-- 采样点选在读取与结果写入处，不在例程入口 —— 入口读到的往往是上一条指令的残留值。
--
-- 监视三处：
--   1) $7E:0806  兵法字段（实时状态 22 字节记录的 +6）被【读】时的 PC
--   2) $7E:1B50  判定结果数组被【写】时的值 —— B89A 例程的输出
--   3) $7E:0808  忠诚字段被【写】时的值 —— 离间若改变忠诚，这里会动
--
-- 用法：
--   Mesen2 载入 v7.1 ROM → 载入本脚本 → 先让吕蒙升到能看出差别的等级
--   → 执行离间计 → 看 Script Window 的 [tact] 日志
--   → 结束时日志会按 PC 汇总，告诉你这次操作到底碰了哪几条读取路径
--
-- 本次专门标注三人的兵法读取与忠诚写入：
--   ID=0 伊籍 / ID=221 呂蒙 / ID=222 魯粛
--
-- 判读：
--   * 若出现 PC=01:B8B9 / B8E5 / B97A 读兵法，且随后 $1B50 被写 —— 走的是 B89A 判定
--   * 若全程没有任何 $0806 读取 —— 这条指令根本不看兵法（那改兵法对它无效是设计如此）
--   * 若 $0806 读到的是 79/82/85 而不是 92/105 —— 你用的不是 v7.1，或存档未重算
--   * "判定结果紧邻" 行会打印触发 $1B50 写入前最后一次读兵法的人/值 —— 这就是施法者兵法的实测值

local REC_BASE  = 0x7E0800           -- 实时状态记录起点
local REC_STRIDE = 22                -- 每人 22 字节
local REC_END   = 0x7E1340           -- 224 × 22
local RESULT    = 0x7E1B50           -- 判定结果（独立于武将记录）
local MAXLOG    = 250

-- 注意：$7E:0806 只是 ID=0 的兵法。吕蒙 ID=221，他的兵法在
--       0x7E0800 + 221×22 + 6 = 0x7E1B04。必须监视整段记录再按 (addr-base)%22==6 过滤，
--       否则探针只抓到 ID=0，对吕蒙的测量全是假阴性。

local LOG = {}
local N = 0
local BYPC = {}                      -- 读兵法的 PC -> 次数
local READVAL = {}                   -- 读到的值 -> 次数
local RESULT_N = 0
local LAST_READ = nil                -- 最近一次读兵法：{id, value, pc}，用于关联 $1B50 判定

local NAMES = { [0]="伊籍", [221]="呂蒙", [222]="魯粛" }
local function nm(id) return NAMES[id] or ("ID"..id) end

local function log(s)
  emu.log("[tact] " .. s)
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

local function emit(line)
  LOG[#LOG + 1] = line
  log(line)
end

-- 字段读取：+6 兵法 / +7 政治 / +9 仁德。
-- 0x2EBF 调用的 $01:B579 是降忠诚判定，主体吃双方政治 + 施法方仁德，不吃兵法。
local FIELD = { [6]="兵法", [7]="政治", [9]="仁德" }
local BYFIELD = { [6]={}, [7]={}, [9]={} }       -- 字段偏移 -> PC -> 次数

local function onTactRead(addr, value)
  local off = addr - REC_BASE
  if off < 0 or off >= (224 * REC_STRIDE) then return end
  local fo = off % REC_STRIDE
  local fname = FIELD[fo]
  if not fname then return end
  local id = math.floor(off / REC_STRIDE)
  local s = st()
  local pc = s.pc or 0
  local key = string.format("%02X:%04X", s.dbr or 0, pc % 0x10000)
  local pc16 = pc % 0x10000
  BYPC[key] = (BYPC[key] or 0) + 1
  BYFIELD[fo][key] = (BYFIELD[fo][key] or 0) + 1
  READVAL[value] = (READVAL[value] or 0) + 1
  N = N + 1
  LAST_READ = { id = id, value = value, pc = key, field = fname }
  -- 判定例程关键 PC 永远逐条打：B5A1/B5C0 政治、B5C8 仁德、B516 兵法
  local hot = (pc16 == 0xB5A1 or pc16 == 0xB5C0 or pc16 == 0xB5C8 or
               pc16 == 0xB8B9 or pc16 == 0xB8E5 or pc16 == 0xB97A)
  if N <= 40 or hot or NAMES[id] then
    local tag = NAMES[id] and (" ★"..NAMES[id]) or ""
    emit(string.format("#%d 读%s %s(ID=%d)=%d  PC=%s%s", N, fname, nm(id), id, value, key, tag))
  end
end

-- 判定结果写入。$1B50 全 ROM 只有两处写（0xB9AE / 0xD169），非常干净。
local function onResultWrite(addr, value)
  RESULT_N = RESULT_N + 1
  local s = st()
  emit(string.format("★判定结果 $1B50=$%s (%d)  PC=%02X:%04X",
    hex(value, 4), value, s.dbr or 0, (s.pc or 0) % 0x10000))
  if LAST_READ then
    emit(string.format("   └ 紧邻读%s：%s(ID=%d)=%d  PC=%s",
      LAST_READ.field or "?", nm(LAST_READ.id), LAST_READ.id,
      LAST_READ.value, LAST_READ.pc))
  else
    emit("   └ 紧邻读字段：无")
  end
end

-- 忠诚写入（+8）。离间若真的影响忠诚，这里会动。
-- 同样按 stride 22 过滤，否则只抓得到 ID=0。
local function onLoyaltyWrite(addr, value)
  local off = addr - REC_BASE
  if off < 0 or off >= (224 * REC_STRIDE) then return end
  if off % REC_STRIDE ~= 8 then return end
  local id = math.floor(off / REC_STRIDE)
  local s = st()
  emit(string.format("忠诚写入 %s(ID=%d) = %d  PC=%02X:%04X%s",
    nm(id), id, value, s.dbr or 0, (s.pc or 0) % 0x10000,
    NAMES[id] and (" ★"..NAMES[id]) or ""))
end

local ok1, e1 = pcall(function()
  emu.addMemoryCallback(onTactRead, emu.memType.snesMemory,
    REC_BASE, REC_END, emu.callbackType.read)
end)
local ok2, e2 = pcall(function()
  emu.addMemoryCallback(onResultWrite, emu.memType.snesMemory,
    RESULT, RESULT + 1, emu.callbackType.write)
end)
local ok3, e3 = pcall(function()
  emu.addMemoryCallback(onLoyaltyWrite, emu.memType.snesMemory,
    REC_BASE + 8, REC_END, emu.callbackType.write)
end)

if not (ok1 and ok2 and ok3) then
  log("回调注册失败：" .. tostring(e1) .. " / " .. tostring(e2) .. " / " .. tostring(e3))
end

log("开始监视：兵法读取 PC / $1B50 判定结果 / 忠诚写入")
log("提示：若读到的兵法值是 79/82/85 而非 92/105，先换 v7.1 或用游戏自带存档重算。")

-- 每 240 帧把汇总打到屏幕上，方便截图
local frame = 0
emu.addEventCallback(function()
  frame = frame + 1
  if frame % 240 ~= 0 then return end
  if N == 0 then
    log("240 帧内零读取 —— 现在不在需要兵法的界面。")
    return
  end
  local msg = string.format("兵法读取 %d 次，判定结果写入 %d 次", N, RESULT_N)
  log(msg)
  if emu.displayMessage then
    pcall(function() emu.displayMessage(msg, 240) end)
  end
end, emu.eventType.endFrame)

-- 结束时按 PC / 读到值汇总
local function dump()
  log("===== 兵法读取按 PC 汇总 =====")
  local ks = {}
  for k in pairs(BYPC) do ks[#ks + 1] = k end
  table.sort(ks)
  for _, k in ipairs(ks) do
    log(string.format("  PC=%s  %d 次", k, BYPC[k]))
  end
  log("===== 按字段的读取 PC =====")
  for _, fo in ipairs({6, 7, 9}) do
    log("  -- " .. FIELD[fo] .. " --")
    local ks = {}
    for k in pairs(BYFIELD[fo]) do ks[#ks + 1] = k end
    table.sort(ks)
    for _, k in ipairs(ks) do
      log(string.format("    PC=%s  %d 次", k, BYFIELD[fo][k]))
    end
  end
  log(string.format("===== 判定结果写入 %d 次 =====", RESULT_N))
end

emu.addEventCallback(function() pcall(dump) end, emu.eventType.scriptEnded)
