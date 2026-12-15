# The machine the full kit runs on in CI: Arch Linux with systemd, set up like a desktop that runs the shell.
# Started by .github/scripts/kit-machine.sh. Packages come from one Arch Linux Archive day, so a run does not change
# when Arch does; moving the day is a deliberate change, made together with the versions kit-machine.sh checks.
FROM archlinux:base
ARG ARCHIVE_DAY KIT_UID
# The package lists come from the archive (Server). The packages come from a normal mirror first (CacheServer), and from
# the archive only when the mirror no longer has that version: the archive often stalls on large files, and its file of
# aml 1.0.0-1 is an older build than its list names. Pacman checks every signature either way.
RUN printf '%s\n' 'CacheServer = https://geo.mirror.pkgbuild.com/$repo/os/$arch' \
      "Server = https://archive.archlinux.org/repos/$ARCHIVE_DAY/\$repo/os/\$arch" >/etc/pacman.d/mirrorlist \
 # the image leaves out locales; a desktop has them
 && sed -i '/^NoExtract/d' /etc/pacman.conf \
 && pacman -Syyuu --noconfirm \
 && pacman -S --noconfirm glibc \
 && echo 'en_US.UTF-8 UTF-8' >/etc/locale.gen && locale-gen
# 1: the shell and what it uses. 2: Qt and drawing. 3: fonts and icons. 4: what the kit itself needs.
RUN pacman -S --noconfirm --needed \
      quickshell hyprland hypridle matugen imagemagick polkit pipewire wireplumber networkmanager upower \
      glib2 xdg-utils libnotify wl-clipboard pciutils python \
      qt6-base qt6-declarative qt6-svg qt6-wayland qt6-multimedia qt6-shadertools qt6-imageformats mesa gtk3 \
      ttf-jetbrains-mono-nerd noto-fonts noto-fonts-cjk noto-fonts-emoji hicolor-icon-theme adwaita-icon-theme \
      papirus-icon-theme breeze-icons \
      sway grim lua bubblewrap wayvnc tigervnc python-gobject python-pillow jq git procps-ng util-linux
# a normal user whose systemd session starts with the machine, without a login
RUN useradd -m -u "$KIT_UID" kit && mkdir -p /var/lib/systemd/linger && touch /var/lib/systemd/linger/kit
STOPSIGNAL SIGRTMIN+3
CMD ["/usr/lib/systemd/systemd"]
