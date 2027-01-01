-- Keep only your personal keybinding overrides here. Add new bindings or
-- unbind defaults before replacing them.

-- See current bindings and descriptions:
--   omarchy menu keybindings --print

-- To disable every Omarchy default binding, set this in
-- ~/.config/hypr/hyprland.lua before require("default.hypr.omarchy"), then add
-- only the bindings you want below:
--   omarchy_default_bindings = false

-- To disable all preinstalled app/webapp bindings, set:
--   omarchy_preinstalled_bindings = false

-- Add a new binding.
-- o.bind("SUPER + SHIFT + R", "SSH", "alacritty -e ssh your-server")
o.bind("SUPER + SHIFT + Q", "Power menu", "omarchy-menu toggle system")
hl.unbind("SUPER + SHIFT + P")
o.bind("SUPER + SHIFT + P", "Power overlay", "omarchy-shell shell toggle michael.power-menu")

-- Change an existing binding by unbinding it first, then binding the key again.
-- This example changes SUPER+SPACE from the launcher to the Omarchy root menu.
-- hl.unbind("SUPER + SPACE")
-- o.bind("SUPER + SPACE", "Omarchy menu", "omarchy-menu toggle root")

-- Disable a default binding without replacing it.
-- hl.unbind("SUPER + SHIFT + B")

-- Replace SUPER+CTRL+RETURN (was: Herdr in a terminal) with the Herdr desktop app.
o.rebind("SUPER + CTRL + RETURN", "Herdr app", { launch = "herdr-app" })

-- Debloat 2026-12-05: these apps were uninstalled.
hl.unbind("SUPER + SHIFT + O")       -- Obsidian
hl.unbind("SUPER + SHIFT + ALT + M") -- cliamp music TUI

-- Logitech MX Keys examples:
-- o.bind("SUPER + SHIFT + S", nil, "omarchy-capture-screenshot")
-- o.bind("SUPER + H", nil, "voxtype record toggle")
-- o.bind("SUPER + PERIOD", nil, "omarchy-shell shell toggle omarchy.emojis")

-- Relay Stage 1B: bare PrtSc is viewer input; screenshots move to Shift+PrtSc.
hl.unbind("PRINT")
o.bind("SHIFT + PRINT", "Screenshot", "omarchy-capture-screenshot")

-- >>> omaprompt >>>
-- Added by omaprompt install.sh; uninstall.sh removes this block.
o.bind("SUPER + ALT + P", "OmaPrompt", "omaprompt")
-- <<< omaprompt <<<

-- Thai mode: the same key starts and ends it (see thai-mode.lua).
o.bind("SUPER + ALT + T", "Thai mode", os.getenv("HOME") .. "/.local/bin/thai-mode toggle", { submap_universal = true })

-- Sticky notes: write one on this workspace, or tuck them all away and back.
o.bind("SUPER + ALT + N", "New sticky note", "omarchy-shell michael.sticky-notes write")
o.bind("SUPER + SHIFT + ALT + N", "Hide or show sticky notes", "omarchy-shell michael.sticky-notes toggle")
