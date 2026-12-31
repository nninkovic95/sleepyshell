#!/bin/bash
# startlock.sh: starts Sleepylock and returns when it ends. The one place for the rules of a safe start; the Shell uses
# it (services/SleepylockLauncher.qml). It never refuses to lock. hypridle's lock_cmd (scripts/idle.py) still has its
# own copy and takes the same guard.
#
# hypridle's lock_cmd answers logind's Lock signal in the same instant as the Shell, and qs -n alone loses that race
# (both start, one is refused by the compositor): both take $XDG_RUNTIME_DIR/sleepylock.lock with flock first, and the
# one that finds it taken exits 75 quietly. -o keeps the file from the lock's own helpers, which outlive a lock that is
# killed or crashes and would hold it. Only a runtime folder the user owns holds that file (in a shared /tmp another
# user could hold it and keep the lock from starting); without one, or without flock, the lock starts unguarded.
# Any other exit code from 64 to 78 is flock's own trouble (a file it cannot open, a full runtime folder), before the
# lock ran: it starts unguarded too.
#
# A lock that fails to start (qs exits 255 on a load error) says so in a notification. The exit code is 0 either way:
# another one tells the Shell that this script itself could not run.
qml=${0%/scripts/*}/sleepylock.qml
d=${XDG_RUNTIME_DIR:-}
if [ -O "$d" ] && [ -d "$d" ] && command -v flock >/dev/null; then
    flock -o -n -E 75 "$d/sleepylock.lock" qs -n -p "$qml"
else
    qs -n -p "$qml"
fi
rc=$?
case $rc in
    75) ;;
    6[4-9] | 7[0-8])
        qs -n -p "$qml"
        rc=$?
        ;;
esac
[ "$rc" -eq 0 ] || [ "$rc" -eq 75 ] ||
    notify-send -u critical -a "Sleepylock" "The lock screen did not start" "See: qs -p $qml log"
exit 0
