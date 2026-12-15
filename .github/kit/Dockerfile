# The machine the full kit runs on in CI: CachyOS with systemd, set up like a desktop that runs the shell.
# Started by .github/scripts/kit-machine.sh. v3, not v4: GitHub does not promise a processor with AVX-512.
# Packages are the newest ones from the image's own mirrors; kit-machine.sh stops the run when one that matters moved.
FROM cachyos/cachyos-v3:latest
ARG KIT_UID
# The image may leave out locales; a desktop has them. An image build cannot cut a package's install scripts off from the
# network, and pacman then refuses to run them: no font rules, icon caches or schemas. DisableSandboxNetwork runs them.
RUN sed -i -e '/^NoExtract/d' -e 's/^\[options\]$/&\nDisableSandboxNetwork/' /etc/pacman.conf \
 && grep -qx DisableSandboxNetwork /etc/pacman.conf \
 && pacman -Syu --noconfirm \
 && pacman -S --noconfirm glibc \
 && echo 'en_US.UTF-8 UTF-8' >/etc/locale.gen && locale-gen
# 1: the shell and what it uses. 2: Qt and drawing. 3: fonts and icons. 4: what the kit itself needs.
RUN pacman -S --noconfirm --needed \
      quickshell hyprland hypridle matugen imagemagick polkit pipewire wireplumber networkmanager upower \
      glib2 xdg-utils libnotify wl-clipboard pciutils python \
      qt6-base qt6-declarative qt6-svg qt6-wayland qt6-multimedia qt6-shadertools qt6-imageformats mesa gtk3 \
      ttf-jetbrains-mono-nerd noto-fonts noto-fonts-cjk noto-fonts-emoji hicolor-icon-theme adwaita-icon-theme \
      papirus-icon-theme breeze-icons \
      ttf-dejavu ttf-liberation ttf-opensans ttf-nerd-fonts-symbols ttf-nerd-fonts-symbols-mono ttf-0xproto-nerd \
      ttf-cascadia-code-nerd \
      sway grim lua bubblewrap wayvnc tigervnc python-gobject python-pillow jq git procps-ng util-linux gdb
# qt6-base from Arch's own repository, as on a znver4 CachyOS desktop, which has no build of its own: CachyOS's v3 build
# is another one
RUN pacman -S --noconfirm extra/qt6-base && pacman -Q qt6-base
# without this rule Qt fits letters to whole pixels, and every text is wider than on a desktop
RUN test -e /etc/fonts/conf.d/10-hinting-slight.conf
# a normal user whose systemd session starts with the machine, without a login
RUN useradd -m -u "$KIT_UID" kit && mkdir -p /var/lib/systemd/linger && touch /var/lib/systemd/linger/kit
STOPSIGNAL SIGRTMIN+3
CMD ["/usr/lib/systemd/systemd"]
