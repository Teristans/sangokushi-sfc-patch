-- dump_ppu_politics.lua —— 政略/内政界面 PPU 状态 + 屏幕截图
-- 用法：Mesen-S 载入 ROM，进入政略/内政界面（能看到「政治」二字），暂停，运行本脚本
local OUT = "D:/Games/SFC/"

-- 1) PPU 状态（BG 模式、各层 tilemap/chr 地址、bpp）
local ppu = emu.getState()
local f = assert(io.open(OUT .. "ppu_politics.txt", "w"))
f:write("bgMode = " .. tostring(ppu.ppu.bgMode) .. "\n")
f:write("screenInterlace = " .. tostring(ppu.ppu.screenInterlace) .. "\n")
f:write("oamMode = " .. tostring(ppu.ppu.oamMode) .. "\n")
f:write("mode7 = " .. tostring(ppu.ppu.mode7) .. "\n")
f:write("\n--- layers ---\n")
-- layers 是数组/table
for i = 0, 3 do
  local l = ppu.ppu.layers[i]
  if l then
    f:write(string.format("layer %d: tilemapAddress=%d chrAddress=%d\n",
      i, l.tilemapAddress or -1, l.chrAddress or -1))
  end
end
f:close()
emu.log("[politics] saved ppu_politics.txt")

-- 2) 全量 VRAM + CGRAM
local function saveRange(name, memType, start, finish)
  local t = {}
  for a = start, finish do
    local ok, v = pcall(function() return emu.read(a, memType) end)
    t[#t+1] = ok and v or 0
  end
  local fo = assert(io.open(OUT .. name, "wb"))
  for i = 1, #t do fo:write(string.char(t[i])) end
  fo:close()
end
saveRange("politics_vram.bin", emu.memType.vram, 0, 65535)
saveRange("politics_cgram.bin", emu.memType.cgram, 0, 511)
emu.log("[politics] saved politics_vram.bin / politics_cgram.bin")

-- 3) 屏幕截图（当前帧）
emu.takeScreenshot(OUT .. "politics_screen.png")
emu.log("[politics] saved politics_screen.png")
emu.log("[politics] ALL DONE")
