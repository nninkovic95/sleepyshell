#!/bin/sh
# Pending updates without root and without pacman-contrib: sync the repo databases into a
# private copy (what checkupdates does), then list repo and AUR upgrades.
# Output: one line "REPO <n>", "AUR <n>", then one "PKG <name> <old> -> <new>" line per package.
# The copy lives in the user's own runtime folder, kept between runs so a sync only fetches what changed.
# Without one, a private folder for this run only: a fixed name in a shared /tmp could be made by another user first.
# A hung mirror or AUR must not keep the Updates Widget on "checking": each network step (the sync, the AUR query) gets
# $limit seconds, then SIGINT, on which pacman drops its database lock (on SIGTERM it would leave the lock and lock out
# every later check), and SIGKILL 10 s after that. On a timeout nothing is printed and the exit code is 124.
limit=120
run="${XDG_RUNTIME_DIR:-}"
if [ -O "$run" ] && [ -d "$run" ]; then
    db="$run/sleepyshell-checkupdates"
    mkdir -p -- "$db"
    [ -O "$db" ] && [ -d "$db" ] && [ ! -L "$db" ] || exit 1
else
    db=$(mktemp -d) || exit 1
    trap 'rm -rf -- "$db"' EXIT
fi
[ -e "$db/local" ] || ln -s /var/lib/pacman/local "$db/local"
# timeout's own codes: 124 when it gave up, 137 when the KILL was needed as well; a killed pacman could not drop its
# lock, and in the kept copy that lock would fail every later check, so it goes (the copy is this script's alone)
timeout -s INT -k 10 "$limit" fakeroot -- pacman -Sy --dbpath "$db" --logfile /dev/null --disable-sandbox \
    >/dev/null 2>&1
case $? in 0) ;; 124) exit 124 ;; 137) rm -f -- "$db/db.lck"; exit 124 ;; *) exit 1 ;; esac
repo=$(pacman -Qu --dbpath "$db" 2>/dev/null | grep -v '\[ignored\]')
# paru -Qua exits 1 when nothing is pending, so only a timeout counts as failure here
aur=$(timeout -s INT -k 10 "$limit" paru -Qua 2>/dev/null)
case $? in 124 | 137) exit 124 ;; esac
aur=$(printf '%s\n' "$aur" | grep -v '\[ignored\]')
echo "REPO $(printf '%s' "$repo" | grep -c .)"
echo "AUR $(printf '%s' "$aur" | grep -c .)"
printf '%s\n' "$repo" "$aur" | grep . | sed 's/^/PKG /'
