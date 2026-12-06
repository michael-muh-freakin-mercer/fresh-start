-- Layer rules for the GitHub contributions calendar (ezer.github-wallpaper plugin).
-- Loaded from ~/.config/hypr/hyprland.lua
-- blur + ignore_alpha: only the calendar's tinted glass panel (alpha 0.35) is
-- frosted; fully transparent parts of the layer leave the wallpaper sharp.
hl.layer_rule({
  match = { namespace = "^github-wallpaper$" },
  no_anim = true,
  animation = "none",
  blur = true,
  ignore_alpha = 0.2,
})
