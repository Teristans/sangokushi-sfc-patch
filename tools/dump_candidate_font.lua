-- dump_candidate_font.lua
-- 精确抓取「离间候选界面」的字库数据，用于定位「政」「治」图块索引
--
-- 关键改进：
--   1. 通过检测标签表副本($7E:0700 起 138 字节) 是否含 0x1AA/0x1AB 等特征值，
--      自动判断当前是否真的停在「离间候选界面」(例程 C 已把 $18:98C2 复制到 $7E:0700)
--   2. 只有确认在候选界面时才抓取，否则提示你先进入候选界面
--   3. 抓取 PPU 状态 + VRAM(64KB) + CGRAM(512B) + 标签表副本 + 字库 DMA 缓冲
--
-- 用法：
--   1. Mesen-S 载入 ROM，进入「策略 → 离间」，停在选择施法武将的候选列表界面
--   2. 暂停(可暂停也可不暂停，脚本会检测状态)
--   3. 调试 → 脚本窗口 → 打开本脚本 → 运行

local OUT = "D:/Games/SFC/"

-- ========== 辅助函数 ==========
local function readByte(memType, addr)
  local ok, v = pcall(function() return emu.read(addr, memType) end)
  return ok and v or 0
end

local function readByteAt(addr)  -- 默认 workRam
  return readByte(emu.memType.workRam, addr)
end

local function saveRange(name, memType, start, finish)
  local t = {}
  for a = start, finish do
    t[#t + 1] = readByte(memType, a)
  end
  local fo = assert(io.open(OUT .. name, "wb"))
  for i = 1, #t do fo:write(string.char(t[i])) end
  fo:close()
  emu.log("[cand] saved " .. name .. " (" .. #t .. " bytes)")
end

-- ========== 1) 检测当前是否在候选界面 ==========
-- 例程 C ($709E) 把 $18:98C2 的 69 个 word 复制到 $7E:0700
-- 标签表特征: $0700+4*2 = 0x1AA, 0x1AB (体力), $0700+45*2 = 0x16B (兵法第一字)
-- 检测 $7E:0708 = 0xAA 0x01 (little-endian 0x01AA 的"体力"第一字索引)
local w = readByteAt(0x0708) + readByteAt(0x0709) * 256
local w2 = readByteAt(0x075A) + readByteAt(0x075B) * 256  -- 字段45 = 0x0700+90 = 0x075A

emu.log("[cand] $7E:0708 word = 0x" .. string.format("%04X", w))
emu.log("[cand] $7E:075A word = 0x" .. string.format("%04X", w2))

if w ~= 0x01AA and w ~= 0x012B and w ~= 0x01AA then
  -- 体力第一字索引: 日文 0x1AA, 但若已是繁中或改过可能不同
  -- 更宽松: 检查 $0700 区是否含多个 0x01xx 特征值
end

-- 宽松判定: $7E:0700 起 138 字节里, 0x01xx 特征 word 的个数
-- 标签表索引集中在 0x16A~0x1BC 段(含兵法 0x16B/0x18C/0x16A), 故检测范围放宽到 0x016A~0x01BC
local featureCount = 0
for i = 0, 68 do
  local lo = readByteAt(0x0700 + i * 2)
  local hi = readByteAt(0x0700 + i * 2 + 1)
  if hi == 0x01 and lo >= 0x6A and lo <= 0xBC then
    featureCount = featureCount + 1
  end
end

emu.log("[cand] 标签表特征 word 数 = " .. featureCount)

if featureCount < 10 then
  emu.log("")
  emu.log("!!! 检测失败: 当前不是离间候选界面 !!!")
  emu.log("当前 $7E:0700 区没有标签表数据(特征值不足10个)")
  emu.log("请先: 策略 -> 离间 -> 进入选择施法武将的列表界面, 再运行本脚本")
  emu.log("(如果你已在候选界面仍报此错, 请暂停后再运行一次)")
  emu.log("")
  emu.displayMessage("Script", "不是候选界面，请进入离间选将界面再运行")
  return
end

emu.log("[cand] 已确认在候选界面，开始抓取...")

-- ========== 2) 抓取 PPU 状态 ==========
local ppu = emu.getState()
local f = assert(io.open(OUT .. "cand_ppu.txt", "w"))
f:write("bgMode = " .. tostring(ppu.ppu.bgMode) .. "\n")
f:write("oamMode = " .. tostring(ppu.ppu.oamMode) .. "\n")
f:write("screenInterlace = " .. tostring(ppu.ppu.screenInterlace) .. "\n")
f:write("frameCount = " .. tostring(ppu.ppu.frameCount) .. "\n")
f:write("\n--- layers ---\n")
for i = 0, 3 do
  local l = ppu.ppu.layers[i]
  if l then
    f:write(string.format("layer %d: tilemapAddress=%d chrAddress=%d\n",
      i, l.tilemapAddress or -1, l.chrAddress or -1))
  end
end
f:close()
emu.log("[cand] saved cand_ppu.txt")

-- ========== 3) 抓取 VRAM + CGRAM ==========
saveRange("cand_vram.bin", emu.memType.vram, 0, 65535)
saveRange("cand_cgram.bin", emu.memType.cgram, 0, 511)

-- ========== 4) 抓取标签表副本 + 字库 DMA 缓冲 ==========
-- 标签表副本 $7E:0700 起 138 字节 (69 word)
saveRange("cand_label_copy.bin", emu.memType.workRam, 0x0700, 0x0700 + 137)

-- 字库可能解压到 $7E:6000 附近(之前结论), 抓 $7E:5000~$7E:7FFF 共 12KB
saveRange("cand_wram_5000.bin", emu.memType.workRam, 0x5000, 0x7FFF)

-- 也抓 $7E:0800 起的武将表(确认当前选中的武将ID, 用于核对)
saveRange("cand_wram_0800.bin", emu.memType.workRam, 0x0800, 0x0800 + 225*22 - 1)

-- ========== 5) 截图 ==========
emu.takeScreenshot(OUT .. "cand_screen.png")
emu.log("[cand] saved cand_screen.png")

emu.log("[cand] ALL DONE")
emu.displayMessage("Script", "候选界面抓取完成")
