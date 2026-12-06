-- probe_lord.lua
-- 用途：确认「势力 → 君主ID」对照表，并把每位君主当前的 $7E:0800 记录头（身份/城/等级）打出来。
--       用于判断君主被击败后到底走了「俘虏」还是「灭亡」分支。
-- 用法：Mesen-S 载入打过补丁的 ROM，进游戏到任意画面，载入本脚本并运行。
--       脚本在第 120 帧打印一次，之后停止，不产生开销。
-- 产物：同目录 probe_lord.txt（若不可写则只输出到脚本窗口）

local frame = 0
local done = false
local LOGPATH = "C:/Users/Smart/WorkBuddy/2026-12-06-09-11-09/probe_lord.txt"

local function log(msg)
  emu.log("[lord] " .. msg)
  local f = io.open(LOGPATH, "a")
  if f then
    f:write(msg .. "\n")
    f:close()
  end
end

local M = emu.memType.snesMemory

local function rd(addr)
  local v = emu.read(addr, M)
  if v == nil then return 0 end
  return v
end

local function find_table()
  -- 日文版 0x027598 -> CPU $04:F598；繁中版 0x027594 -> $04:F594
  -- 判别特征：势力0 的君主 ID 是 6，势力1 是 8
  if rd(0x04F598) == 0x06 and rd(0x04F599) == 0x08 then
    return 0x04F598, "日文原版"
  elseif rd(0x04F594) == 0x06 and rd(0x04F595) == 0x08 then
    return 0x04F594, "繁中版"
  end
  return nil, nil
end

local function probe()
  local base, ver = find_table()
  log("=== 君主表探查 ===")
  if not base then
    log("!! 未在 $04:F598 / $04:F594 找到君主表，ROM 版本可能不符")
    return
  end
  log(string.format("识别为 %s，表址 $04:%04X", ver, base - 0x040000))
  log("")

  log("势力 君主ID | +0(身份) +1(城) +4体力 +5攻击 +3等级  判定")
  for k = 0, 14 do
    local id = rd(base + k)
    if id == 0xFF then
      log(string.format("%4d   ----  | （空势力）", k))
    elseif id > 224 then
      log(string.format("%4d   %4d  | (超出 0..224)", k, id))
    else
      local r = 0x7E0800 + 22 * id
      local b0, b1, lv = rd(r), rd(r + 1), rd(r + 3)
      local hp, atk = rd(r + 4), rd(r + 5)
      -- 解身份字节：bit7=登场 bit6=死亡 低4位=势力
      local bit7 = math.floor(b0 / 0x80) % 2
      local bit6 = math.floor(b0 / 0x40) % 2
      local fac  = b0 % 16
      local st = string.format("%s%s 势力=%d",
        (bit7 == 1) and "登场 " or "未登场 ",
        (bit6 == 1) and "死亡 " or "",
        fac)
      log(string.format("%4d  %4d |   %02X     %02X     %3d    %3d     %d    %s",
        k, id, b0, b1, hp, atk, lv, st))
    end
  end

  log("")
  log("RAM 副本 $7E:1DCC（stride 5，仅第 0 字节）:")
  local s = "  "
  for k = 0, 14 do
    s = s .. string.format("%02X ", rd(0x7E1DCC + 5 * k))
  end
  log(s)

  log("")
  log(string.format("玩家势力号 $0450 = %02X", rd(0x00450)))
  log(string.format("$0448 = %02X   $047A = %02X   $6D = %02X",
    rd(0x00448), rd(0x0047A), rd(0x0006D)))
  log("")
  log("判读方法：击败某君主后重跑本脚本，看该君主那一行的 +0：")
  log("  C0 -> 已按死亡处理（走了灭亡分支，需改战斗结算）")
  log("  00 -> 未登场（可能已进俘虏表，需改登用筛选）")
  log("  其他 -> 新状态值，先解含义")
end

emu.addEventCallback(function()
  if done then return end
  frame = frame + 1
  if frame == 120 then
    done = true
    local ok, err = pcall(probe)
    if not ok then log("探查出错: " .. tostring(err)) end
    log("已完成")
  end
end, emu.eventType.endFrame)
