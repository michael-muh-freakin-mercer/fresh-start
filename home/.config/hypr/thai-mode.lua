-- Thai mode's lock. Loaded from ~/.config/hypr/hyprland.lua on every reload,
-- but it only locks while ~/.local/bin/thai-mode has a session running.
-- Super+Alt+T, which starts and ends a session, is in bindings.lua.

local command = os.getenv("HOME") .. "/.local/bin/thai-mode"
local runtime = (os.getenv("XDG_RUNTIME_DIR") or "") .. "/thai-mode/"

local function first_line(path)
  local file = io.open(path, "r")
  if not file then return nil end
  local line = file:read("l")
  file:close()
  return line
end

-- After a restart or crash, put the normal desktop back at login.
hl.on("hyprland.start", function()
  hl.exec_cmd(command .. " recover")
end)

local signature = os.getenv("HYPRLAND_INSTANCE_SIGNATURE")
if not signature or first_line(runtime .. "active") ~= signature then return end

-- Study windows and the workspace each belongs on. Same classes as
-- ~/.config/thai-mode/lib/windows.py.
local study = {
  { class = "^chrome%-127%.0%.0%.1__", workspace = "name:thai-home" },
  { class = "^chrome%-learn%.pimsleur%.com__", workspace = "name:thai-study" },
  { class = "^chrome%-login%.pimsleur%.com__", workspace = "name:thai-study" },
  { class = "^anki$", workspace = "name:thai-anki" },
}
local normal_workspace = first_line(runtime .. "workspace") or "1"

hl.config({
  input = {
    kb_layout = "us,th", -- Shortcuts always follow the first layout.
    kb_variant = "",
  },
  misc = { focus_on_activate = false }, -- Other apps can't pull you away.
  decoration = { active_opacity = 1.0, inactive_opacity = 1.0 }, -- Plain paper behind the text.
})

hl.define_submap("thai", function()
  o.bind("SUPER + 1", "Thai home", command .. " show home")
  o.bind("SUPER + 2", "Pimsleur", command .. " show study")
  o.bind("SUPER + 3", "Anki", command .. " show anki")
  o.bind("SUPER + SPACE", "Switch English/Thai typing", "hyprctl switchxkblayout all next")
  o.bind("SUPER + CTRL + L", "Lock system", "omarchy-system-lock")

  -- Volume, microphone, brightness and media keys, as Omarchy sets them.
  dofile((os.getenv("OMARCHY_PATH") or "/usr/share/omarchy") .. "/default/hypr/bindings/media.lua")
  o.bind("switch:on:Lid Switch", nil, "omarchy-system-lid-close", { locked = true })
  o.bind("switch:off:Lid Switch", nil, "omarchy-system-lid-open", { locked = true })
end)

-- Touchpad swipes change workspace (set in input.lua), so drop them.
hl.gesture({ fingers = 3, direction = "horizontal", action = "unset" })

-- Study windows go to their own workspace. Anything else waits for you on the
-- workspace you came from.
hl.on("window.open", function(window)
  if not window then return end
  local target = normal_workspace
  for _, rule in ipairs(study) do
    if (window.class or ""):match(rule.class) then target = rule.workspace end
  end
  hl.dispatch(hl.dsp.window.move({
    workspace = target,
    follow = false,
    window = "address:" .. window.address,
  }))
end)

-- However you end up on another workspace, come straight back.
hl.on("workspace.active", function(workspace)
  if workspace and not (workspace.name or ""):match("^thai%-") then
    hl.dispatch(hl.dsp.focus({ workspace = "name:thai-home" }))
  end
end)

-- A screen plugged in during a session gets an empty workspace.
hl.on("monitor.added", function()
  hl.exec_cmd(command .. " show home")
end)

local function lock()
  hl.dispatch(hl.dsp.submap("thai"))
end

-- Omarchy puts every screen back on its own workspace after a reload, so blank
-- the other screens again. This file loads last, so this runs after that.
local function blank_other_screens()
  local here = hl.get_active_monitor()
  if not here then return end
  local moved = false
  for _, monitor in ipairs(hl.get_monitors()) do
    local blank = "thai-blank-" .. monitor.name
    local showing = monitor.active_workspace and monitor.active_workspace.name
    if monitor.name ~= here.name and showing ~= blank then
      hl.dispatch(hl.dsp.focus({ monitor = monitor.name }))
      hl.dispatch(hl.dsp.focus({ workspace = "name:" .. blank }))
      moved = true
    end
  end
  if moved then hl.dispatch(hl.dsp.focus({ monitor = here.name })) end
end

hl.on("config.reloaded", function()
  lock()
  blank_other_screens()
end)
lock()
