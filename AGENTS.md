# AGENTS.md — AI Assistant Guide for This Dotfiles Repository

You are helping a user inspect, adapt, selectively borrow from, or install this **Hyprland 0.57+ (Lua) + GNU Stow** dotfiles repository on **their** machine.

- Respond in the user's language and respect their preferences (apps, distro, workflow).
- Treat the author's defaults (AMD Ryzen laptop without NVIDIA, `eDP-1` 2560×1440 @ 240 Hz, `tr` keyboard/locale, CachyOS + Windows dual-boot) as a **reference setup**, never as assumptions about the user's machine.
- Never run `install.sh` or `sudo system/apply-system.sh` blindly; always inspect hardware and explain impacts first.

---

## 1. Choose the User's Goal First

Ask or clarify which workflow the user wants:
1. **Machine-aware full installation:** Inspect the user's machine, adapt hardware/locale/app settings, then stow and install only what fits.
2. **Selective adoption:** Extract or adapt one or more standalone modules (e.g., Waybar, Ghostty, theme scripts, SDDM theme) without adopting the whole stack.

---

## 2. Workflow A: Full Setup

### Step 1 — Inspect the User's System (Read-Only)
Before modifying configs or running installers, gather the user's actual hardware and environment (or ask if you cannot run commands):

- **Distro & package manager:** `cat /etc/os-release` — `install.sh` targets Arch/CachyOS (`pacman` + `paru` + AUR packages). On other distros, map package names manually instead of running `install.sh`.
- **GPU(s):** `lspci | grep -iE 'vga|3d|display'` — Reference setup is pure AMD iGPU. NVIDIA or hybrid laptops need NVIDIA Wayland env vars in `hypr/.config/hypr/hyprland.lua` and careful testing of `vrr = 2` / hardware cursors.
- **Displays:** `hyprctl monitors` (or `wlr-randr`) — connector name (`eDP-1`, `DP-1`, `HDMI-A-1`, etc.), native resolution, refresh rates, preferred scale.
- **Form factor & power supplies:** `ls /sys/class/power_supply/` — desktop vs. laptop, plus exact AC (`ACAD`, `AC`, `AC0`, `ADP1`, …) and battery (`BAT0`, `BAT1`, …) names.
- **Locale & keyboard:** `localectl status` — keyboard layout (`kb_layout`), Waybar clock locale, and whether Turkish labels/prompts in Waybar and `scripts/` should be localized.
- **Dual-boot:** Ask if Windows dual-boot is present. `install.sh` runs `timedatectl set-local-rtc 0` to keep the hardware clock in UTC; on Windows dual-boot, configure `RealTimeIsUniversal=1` in Windows to prevent clock drift.
- **Existing configs & preferred apps:** Check `~/.config/{hypr,waybar,rofi,swaync,ghostty,btop,micro,paru,gtk-3.0,gtk-4.0,matugen,qt6ct}` for conflicts and ask which default apps (browser, terminal, file manager, music player) the user prefers.

### Step 2 — Files to Adapt

| Area to Adapt | File(s) | What to Check / Change |
| :--- | :--- | :--- |
| Monitor, scale, refresh rate | `hypr/.config/hypr/hyprland.lua`, `scripts/.local/bin/power-mode` | Replace `eDP-1`, `2560x1440@240` / `@60`, and `scale = 1.25` with the user's outputs. |
| GPU env vars (NVIDIA / Intel) | `hypr/.config/hypr/hyprland.lua` | Add NVIDIA/Intel Wayland env vars if applicable; verify `misc.vrr` and cursor settings. |
| Keyboard layout & touchpad | `hypr/.config/hypr/hyprland.lua`, `hypr/.config/hypr/hypridle*.conf` | Change `kb_layout = "tr"` in both `hyprland.lua` and `after_sleep_cmd` inside `hypridle*.conf`, and adjust touchpad preferences (`natural_scroll`, `tap_to_click`). |
| Default apps & keybinds | `hypr/.config/hypr/keybinds.lua`, `hypr/.config/hypr/windowrules.lua` | Swap `zen-browser`, `ghostty`, `nautilus`, `spotify-launch`, `gnome-calculator`, etc. |
| Locale & Waybar modules | `waybar/.config/waybar/config.jsonc`, `hypr/.config/hypr/hyprlock.conf` | Change or remove `"locale": "tr_TR.UTF-8"`, localize Turkish labels (`hyprlock.conf` `placeholder_text`, Waybar, `scripts/`), drop `battery` / `custom/power-profile` on desktops, update click targets (`overskride`, `pwvucontrol`, `nm-connection-editor`). |
| AC / battery names, idle & power tuning | `scripts/.local/bin/power-mode`, `system/power-mode-sys`, `hypr/.config/hypr/autostart.lua`, `hypr/.config/hypr/hypridle.conf` | Update `/sys/class/power_supply/ACAD` and `BAT0` to match the machine. Desktop users should skip `power-mode`, launch `hypridle` directly in `autostart.lua` (since `power-mode auto` normally starts `hypridle`), remove the `brightnessctl` backlight-dim listener from `hypridle.conf`, and confirm whether auto-suspend is wanted. |
| System services & SDDM | `system/apply-system.sh`, `system/scx_loader.toml` | `apply-system.sh` installs `scx_lavd` (and disables `ananicy-cpp`), laptop power udev/systemd/sudoers rules, AND the `hypr-minimal` SDDM theme. Skip hardware/scheduler sections on non-compatible kernels or desktops; install only the SDDM section if desired. |
| Packages & dual-boot RTC | `install.sh` | Review package list (`spotify-launcher`, `spicetify-cli`, `awww`, `matugen`, `zen-browser-bin`, `overskride-bin`, `pwvucontrol`, `maplemono-nf`), note that `timedatectl set-local-rtc 0` keeps the RTC in UTC (use `RealTimeIsUniversal=1` on Windows dual-boot), and note `qt6ct/` and `spotify/` are stowed as well. |

### Step 3 — Safe Installation Protocol
1. Present a short summary of the planned edits (adapted to the user's machine) before editing.
2. Back up any existing non-symlink directories under `~/.config/` before running `stow`.
3. Never run `sudo system/apply-system.sh` without explicit user approval and a clear breakdown of which `/etc` and `/usr` files it touches.
4. After stowing Hyprland, verify with `hyprctl configerrors`.

---

## 3. Workflow B: Selective Adoption

Every top-level app directory is a standalone GNU Stow package mirroring `$HOME` (`stow --target="$HOME" <pkg>`):

- **Static single-app configs** (`ghostty`, `waybar`, `rofi`, `swaync`, `btop`, `micro`, `gtk`, `qt6ct`, `paru`): Load directly because default generated color/font files (`colors.*`, `font.*`, `theme`) are committed in the repo. Just watch for click handlers in `waybar/config.jsonc` that call `~/.local/bin/*` scripts.
- **Live theme & font switching:** Requires `scripts/` (`theme-menu`, `theme-apply`, `font-apply`), `themes/`, and `matugen/`, plus the `awww` and `matugen` binaries.
- **SDDM theme only (`system/sddm/`):** Copy `system/sddm/themes/hypr-minimal` to `/usr/share/sddm/themes/hypr-minimal`, install `system/sddm/10-theme.conf` to `/etc/sddm.conf.d/`, create `/var/lib/sddm-hypr-theme` (owned by `<user>:sddm`, symlinked to `theme.conf.user` — see step `[2/6]` of `system/apply-system.sh`), and optionally use `scripts/.local/bin/sddm-theme-sync`.
- **AC/Battery power automation only:** Combine `scripts/.local/bin/power-mode`, `hypr/.config/hypr/hypridle*.conf`, and the power files in `system/` (`power-mode-sys`, `99-power-mode.rules`, `power-mode-sync.service`, `sudoers-power-mode`), adapting `ACAD`/`BAT0` and monitor modes first.

---

## 4. Architecture Notes

### GNU Stow Layout vs. `system/`
- User packages (`hypr`, `waybar`, `rofi`, `swaync`, `ghostty`, `btop`, `micro`, `paru`, `gtk`, `qt6ct`, `matugen`, `themes`, `scripts`, `spotify`) mirror `$HOME` and are linked via `stow --restow --target="$HOME" <pkg>`.
- `system/` is never stowed; it contains templates installed into `/etc`, `/usr/local/bin`, and `/usr/share/sddm/themes`.

### Hyprland 0.57+ Lua API vs. `.conf` Tools
- `hypr/.config/hypr/{hyprland,colors,autostart,keybinds,windowrules,workspaces}.lua` use the Hyprland 0.57+ Lua API (`hl.config`, `hl.monitor`, `hl.env`, `hl.bind`, `hl.dsp.*`, `hl.on`, `hl.gesture`, `hl.window_rule`, `hl.curve`, `hl.animation`). Do not write legacy `hyprland.conf` syntax into `.lua` files.
- `hyprland.lua` clears `package.loaded[mod]` before `require()` so `hyprctl reload` picks up edits to child Lua files; follow the same pattern for new Lua modules.
- Companion tools (`hyprlock.conf`, `hypridle.conf`, `hypridle-battery.conf`, `hyprsunset.conf`) still use standard `.conf` syntax and read `hypr/.config/hypr/colors.conf`.

### Theme & Font Pipeline (`--skip-worktree`)
- Do not edit generated color/font files directly for permanent changes. `theme-apply` and `font-apply` overwrite them, and `install.sh` marks them with `git update-index --skip-worktree` so `git status` stays clean across theme switches (see `GENERATED_FILES` in `install.sh` and outputs in `matugen/.config/matugen/config.toml`).
- **Sources of truth:**
  - Preset palettes: `themes/.local/share/my-themes/<name>/palette.env` + `scripts/.local/bin/theme-apply`
  - Wallpaper-derived colors (`matugen --type scheme-fidelity`): `matugen/.config/matugen/config.toml` + `matugen/.config/matugen/templates/*`
  - Fonts: `scripts/.local/bin/font-apply` (state saved in `~/.local/state/my-theme/fonts.env`)
- `theme-apply` also generates tinted Adwaita folder icons (`~/.local/share/icons/MyTheme-Adwaita`), styles Spotify (`~/.config/spicetify/Themes/Comfy/color.ini`), and runs `sddm-theme-sync` (runtime sync requires no `sudo`).
- `btop` (TTY mode) and `micro` (`my-theme.micro`, ANSI-16) inherit Ghostty's palette without separate color files.

### Portable User Paths
- Scripts resolve media folders via `xdg-user-dir PICTURES` (falling back to `$HOME/Pictures`) so non-English locales work without hardcoded `~/Pictures`. Keep this convention when editing scripts.

### Live Reload Commands
- **Hyprland:** `hyprctl reload` (verify with `hyprctl configerrors`)
- **Waybar:** `pkill -SIGUSR2 waybar` (toggle visibility: `pkill -SIGUSR1 waybar`)
- **SwayNC:** `swaync-client -rs`
- **Ghostty:** `pkill -SIGUSR2 ghostty`
- **New/moved files in a package:** `stow --restow --target="$HOME" <pkg>`

---

## 5. Common Edits

- **Add a Waybar module:**
  1. Put the script in `scripts/.local/bin/<name>`, run `chmod +x`, and `stow --restow --target="$HOME" scripts`.
  2. Register `custom/<name>` in `waybar/.config/waybar/config.jsonc` (`return-type: "json"` recommended).
  3. Style it in `waybar/.config/waybar/style.css` using theme variables (`@bg`, `@surface`, `@fg`, `@accent`, `@urgent`) so it stays synced across theme switches.
  4. Reload with `pkill -SIGUSR2 waybar`.
- **Add a preset palette:**
  1. Copy an existing directory under `themes/.local/share/my-themes/` (e.g., `everforest`) and edit `palette.env` (`THEME_NAME`, `BG`, `BG_ALT`, `SIDEBAR`, `SURFACE`, `FG`, `FG_MUTED`, `ACCENT`, `ACCENT_ALT`, `ACCENT_FG`, `URGENT`, `BORDER_INACTIVE`, `TERM_0`..`TERM_8`, `TERM_15`).
  2. Apply with `theme-apply --preset <dir-name>` (and register in `scripts/.local/bin/theme-menu` if you want it in the Rofi menu).
- **Add a new app to theme sync:**
  1. Add a Matugen template in `matugen/.config/matugen/templates/` and map it in `matugen/.config/matugen/config.toml`.
  2. Add matching preset generation in `scripts/.local/bin/theme-apply` so both `--preset` and `--wallpaper` modes update the app.
- **Edit keybinds or window rules:**
  - Update `hypr/.config/hypr/keybinds.lua` or `hypr/.config/hypr/windowrules.lua` using the 0.57+ Lua API, then run `hyprctl reload` and `hyprctl configerrors`.
