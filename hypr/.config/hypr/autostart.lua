-- ==============================================================================
-- Başlangıç Servisleri (Autostart)
-- ==============================================================================

hl.on("hyprland.start", function()
    -- Wayland oturum ortamını systemd --user ve D-Bus servislerine aktar (portallar, hatirlatici-check.service)
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE")

    -- Polkit (GUI yetki pencereleri için)
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")

    -- Duvar kağıdı motoru (awww) ve son duvar kağıdını geri yükleme
    hl.exec_cmd("awww-daemon")
    hl.exec_cmd("sleep 0.5 && awww restore || true")

    -- Güç/ekran profili (AC/Pil + hypridle) uygulandıktan hemen sonra Waybar'ı başlat (monitör mode-set yarışı yok)
    hl.exec_cmd("sh -c 'rm -f \"${XDG_RUNTIME_DIR:-/tmp}/waybar-hidden\"; \"$HOME/.local/bin/power-mode\" auto || true; exec waybar'")
    hl.exec_cmd("swaync")

    -- Gece Işığı
    hl.exec_cmd("hyprsunset")

    -- Pano Geçmişi (Metin ve görsel)
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")

    -- Hatırlatıcı: açılışta kaçırılanları kontrol et ve sıradaki zamanlayıcıyı kur
    hl.exec_cmd("sleep 3 && ~/.local/bin/hatirlatici check")
end)
