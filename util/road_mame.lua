-- Shows the scenes of util/road_test.py in MAME, with the road_test page of testroms running, and saves
-- a snapshot of each. ROAD_SCENES is the path of scenes.lua. The snapshots are numbered in the order of
-- the scenes.
local scenes = dofile(os.getenv("ROAD_SCENES"))
local m = manager.machine
local frame, index, wait = 0, 0, 0
emu.register_frame_done(function()
    frame = frame + 1
    if frame < 300 then return end
    if wait > 0 then
        wait = wait - 1
        if wait == 0 then m.video:snapshot() end
        return
    end
    index = index + 1
    local s = scenes[index]
    if not s then m:exit() return end
    local sub = m.devices[":sub"].spaces["program"]
    local main = m.devices[":maincpu"].spaces["program"]
    for _, w in ipairs(s.sub) do sub:write_u16(w[1], w[2]) end
    for _, w in ipairs(s.main) do main:write_u16(w[1], w[2]) end
    wait = 4
end)
