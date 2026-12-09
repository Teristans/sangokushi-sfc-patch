-- dump_statpage.lua —— 属性页（武将面板）VRAM/CGRAM/WRAM 抓取
--
-- 目的：属性页同时显示「政治力」「兵法力」，其中「政」「治」二字是 2bpp 图块。
-- 抓下属性页的 VRAM + CGRAM + WRAM 字库缓冲，确认「政」「治」字形与字库布局，
-- 为把候选界面「兵法」标签改成「政治」评估可行性。
--
-- 用法：
--   1. Mesen-S 载入 ROM，进入「属性页」（打开某武将的详细面板，看到政治力/兵法力两行）
--   2. 暂停游戏（或保持停在该界面）
--   3. 调试 → 脚本窗口 → 打开本 .lua → 点「运行」
--   4. 完成后 D:\Games\SFC\ 下生成三个文件：
--        cap_statpage_vram.bin    (65536 字节)
--        cap_statpage_cgram.bin   (512 字节)
--        cap_statpage_wram.bin    (16384 字节，$7E:6000 ~ $7E:A000)

local OUT = "D:/Games/SFC/"

local function readRange(start, finish, memType)
  local t = {}
  for a = start, finish do
    local ok, v = pcall(function() return emu.read(a, memType) end)
    t[#t + 1] = ok and v or 0
  end
  return t
end

local function saveBytes(fname, t)
  local f = assert(io.open(OUT .. fname, "wb"))
  for i = 1, #t do
    f:write(string.char(t[i]))
  end
  f:close()
end

local function log(s) emu.log("[statpage] " .. s) end

log("开始抓取属性页 VRAM / CGRAM / WRAM ...")

-- 1) VRAM 全量 64KB
local ok1, vram = pcall(function() return readRange(0, 65535, emu.memType.vram) end)
if ok1 then saveBytes("cap_statpage_vram.bin", vram); log("saved cap_statpage_vram.bin (65536)") end

-- 2) CGRAM 512 字节（256 色 × 2B）
local ok2, cgram = pcall(function() return readRange(0, 511, emu.memType.cgram) end)
if ok2 then saveBytes("cap_statpage_cgram.bin", cgram); log("saved cap_statpage_cgram.bin (512)") end

-- 3) WRAM $7E:6000 ~ $7E:A000（字库解压缓冲，16384 字节）
local ok3, wram = pcall(function() return readRange(0x6000, 0x9FFF, emu.memType.workRam) end)
if ok3 then saveBytes("cap_statpage_wram.bin", wram); log("saved cap_statpage_wram.bin (16384)") end

-- 4) 额外抓 WRAM $7E:0000 ~ $7E:2000（文本缓冲），备查
local ok4, wram2 = pcall(function() return readRange(0x0000, 0x1FFF, emu.memType.workRam) end)
if ok4 then saveBytes("cap_statpage_wram0.bin", wram2); log("saved cap_statpage_wram0.bin (8192)") end

if ok1 and ok2 and ok3 then
  log("ALL DONE —— 三个文件已写入 " .. OUT)
else
  log("部分失败：vram=" .. tostring(ok1) .. " cgram=" .. tostring(ok2) .. " wram=" .. tostring(ok3))
end
