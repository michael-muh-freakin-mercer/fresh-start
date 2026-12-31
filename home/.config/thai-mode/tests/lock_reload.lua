-- Runs hypr/thai-mode.lua against a pretend Hyprland with two screens.
-- arg[1] is the file to test. Prints what each screen shows after a reload.
local handlers, focused = {}, "eDP-1"
local shows = { ["eDP-1"] = "thai-home", ["DP-1"] = "11" }
local order = { "eDP-1", "DP-1" }

local function screen(name)
  return { name = name, focused = name == focused, active_workspace = { name = shows[name] } }
end
local anything = setmetatable({}, { __index = function() return function() end end })
o = { bind = function() end }
hl = setmetatable({
  on = function(event, run) handlers[event] = handlers[event] or {}; table.insert(handlers[event], run) end,
  define_submap = function(_, run) run() end,
  get_monitors = function() return { screen(order[1]), screen(order[2]) } end,
  get_active_monitor = function() return screen(focused) end,
  dispatch = function(action) if action then action() end end,
  dsp = setmetatable({
    focus = function(to)
      return function()
        if to.monitor then focused = to.monitor end
        if to.workspace then shows[focused] = to.workspace:gsub("^name:", "") end
      end
    end,
    window = anything,
  }, { __index = function() return function() end end }),
}, { __index = function() return function() end end })
local real_dofile = dofile
dofile = function(path) if path == arg[1] then return real_dofile(path) end end

-- Omarchy's handler, registered first: each screen goes back to its own number.
hl.on("config.reloaded", function() shows["DP-1"] = "11" end)
dofile(arg[1])
for _, run in ipairs(handlers["config.reloaded"]) do run() end
print(shows["eDP-1"], shows["DP-1"], focused)
