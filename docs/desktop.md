# Desktop setup

My [Omarchy](https://omarchy.org/) desktop setup (Arch Linux + Hyprland) on a
ThinkPad T480, kept here so I can rebuild it on any machine.

These files live in `home/.config/` in this repo, and `bootstrap.sh` links
them into `~/.config`. (They used to be their own repo, omarchy-config.)

## What's in here

| Path | What it is |
|---|---|
| `omarchy/shell.json` | Bar layout and shell settings (which widgets sit where, idle and lock timing) |
| `omarchy/plugins/michael.*` | My own bar widgets, mostly customized copies of Omarchy's built-in ones (see below) |
| `omarchy/plugins/ezer.github-wallpaper` | GitHub contributions calendar on frosted glass over the wallpaper (see below) |
| `omarchy/themes/` | Custom themes: `switch-swirl-wallpaper`, `github-green` |
| `omarchy/lock-designs/`, `boot-designs/` | Lock screen and boot screen designs |
| `omarchy/hooks/` | Scripts that run on system events (after boot, after updates, on theme change) |
| `omarchy/extensions/`, `branding/`, `defaults/` | Custom menu entries, About/screensaver text, default coding agent |
| `hypr/` | Hyprland: keybindings, window rules, look and feel |
| `thai-mode/` | Thai mode: home screen, letters, phrases and tests (see below) |
| `foot/`, `starship.toml` | Terminal and shell prompt |
| `herdr/`, `mise/` | Agent runner and tool-version config |
| `AGENTS.md` | Ground rules for AI assistants editing this setup |

## My bar widgets

| Widget | Based on | What I changed |
|---|---|---|
| `michael.power` | Omarchy power | Battery shown as a number with a thin gauge line, combining both T480 batteries; the line pulses while charging. A CPU temperature readout appears beside it only when the CPU runs warm (75°C+), red at 85°C+ |
| `michael.agents` | Omarchy agents | One atom icon with a ring showing Claude session usage; live agent status and launcher ([details](../home/.config/omarchy/plugins/michael.agents/README.md)) |
| `michael.network` | Omarchy network | Wi-Fi icon in the theme's accent color |
| `michael.indicators` | Omarchy indicators | Stay-awake (coffee cup) icon in the accent color |
| `michael.lock` | Omarchy lock | Custom lock screen with separate password and fingerprint flows |
| `michael.power-menu` | (new) | See-through suspend / shut down / restart overlay |
| `michael.omaprompt` | (new) | Magic wand icon that runs the `omaprompt` command. The command itself is a separate project (`~/projects/oma/omaprompt`); run its `install.sh` to get it |

The copies don't pick up Omarchy's future updates to the originals. To go
back to a stock widget, change its id in `omarchy/shell.json` from
`michael.<name>` to `omarchy.<name>` and run `omarchy restart shell`.

## GitHub calendar on the desktop

`ezer.github-wallpaper` draws my GitHub contributions over every theme's
wallpaper. It started from [ezerfrlux/github-wallpaper-interactive](https://github.com/ezerfrlux/github-wallpaper-interactive);
my changes are on the `glass-overlay-3-months` branch of my clone.

| File | What it is |
|---|---|
| `github-wallpaper/widget.json` | Settings: `months` shown (3), `glass` panel, layout |
| `hypr/github-wallpaper.lua` | Blurs the wallpaper behind the glass panel |
| `omarchy/hooks/theme-set.d/github-wallpaper` | Theme-change hook |
| `systemd/user/github-wallpaper.{service,timer}` | Refreshes the data every 30 min |

After a fresh install: create `~/.config/github-wallpaper/.env` (`chmod 600`)
with `GH_USERNAME=` and `GH_TOKEN=`, then re-run `bootstrap.sh`. It turns the
timer on.

Third-party widgets (workspaces-jap, lock-explorer, screen-time, omaplug,
dual-battery) aren't stored here. They live in their own GitHub repos, and
`bootstrap.sh` clones them.

## Outside ~/.config

| In this repo | Goes to | What it is |
|---|---|---|
| `home/.local/bin/battery-status-combined` | `~/.local/bin` | Both T480 batteries as one number (michael.power reads it) |
| `home/.local/bin/omarchy-agent-usage-*` | `~/.local/bin` | Usage numbers for the agents ring |
| `home/.local/share/github-wallpaper/` | `~/.local/share/github-wallpaper` | Fetches the GitHub calendar data the wallpaper plugin draws |
| `system/etc/systemd/...` | `/etc/systemd/...` | Lid closed = suspend, then hibernate after 90 min (bootstrap asks for sudo) |
| `seed/.config/omarchy/screen-time/history.json` | copied once | Screen-time history; copied, not linked, because the plugin rewrites it |

Hibernation also needs swap and a resume setting: `omarchy hibernation setup`,
reboot, then test once with `systemctl hibernate`.

## Not in this repo, on purpose

- **GitHub token** for the calendar (`~/.config/github-wallpaper/.env` is ignored).
- **API keys** for the agents widget (`omarchy/agents/` is ignored). Re-enter them in the agents panel.
- **Backup copies** (`*.bak`, `*.before-*`). Git history covers that.
- **The Plymouth boot animation.** Its source is its own project (`designDen/plymouth`).
- **Lock screen avatar photo**, which lives in `~/Pictures`.

## Applying changes

| After editing | Run |
|---|---|
| `omarchy/shell.json` | Nothing, it reloads on save |
| A plugin in `omarchy/plugins/` | `omarchy restart shell` |
| `hypr/` | Reloads on save; check with `hyprctl configerrors` |
| Terminal config | `omarchy restart terminal` |

## Thai mode

**Super+Alt+T** turns the desktop into a light, locked Thai study room. The
same keys turn it back.

| Key | What it does during a session |
|---|---|
| Super+1 / 2 / 3 | Home screen / Pimsleur / Anki |
| Super+Space | Switch between English and Thai typing |
| Super+Ctrl+L | Lock the screen |

| File | What it is |
|---|---|
| `~/.local/bin/thai-mode` | The command (`thai-mode --help`) |
| `thai-mode/lib/` | Switching, study windows, study record, home screen server, Anki cards |
| `thai-mode/content/` | Phrases, letters, typing words, video playlists |
| `hypr/thai-mode.lua` | The lock. Does nothing unless a session is running |
| `system/etc/chromium/policies/managed/thai-mode.json` | The sites Chromium may open, in and out of Thai mode |

The study record, Anki cards and Pimsleur login are in
`~/.local/share/thai-mode` and are **not** saved to GitHub.

- **Stuck?** Restart, or press Ctrl+Alt+F3, log in, and run `thai-mode leave --force`.
- **Allow another site:** add it to `URLAllowlist` in the policy file, copy that to `/etc` with sudo, and restart Chromium.
- **Fix a phrase:** edit `thai-mode/content/phrases.json`. Anki picks it up the next time it opens in Thai mode.
- **Picked the wrong ครับ/ค่ะ?** Open Use it and click "Change ครับ / ค่ะ".
- **Test it:** `python3 -m unittest discover -s ~/.config/thai-mode/tests`
- **Remove it:** delete the last block of `hypr/hyprland.lua` and of `hypr/bindings.lua`, then `sudo rm /etc/chromium/policies/managed/thai-mode.json`.
