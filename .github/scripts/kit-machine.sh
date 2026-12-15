#!/bin/bash
# kit-machine.sh start | run COMMAND...: the full kit's machine on a GitHub-hosted runner.
#
#   start           build the CachyOS machine (.github/kit/Dockerfile), boot it with systemd, wait for the user session and
#                   check that it is what the kit needs
#   run COMMAND...  run COMMAND in the checkout, as the machine's normal user, in that session
#
# The machine is a privileged container: systemd and the kit's bubblewrap sandbox both need to create namespaces and
# mounts. It is only for a runner that is thrown away after the job; never run it on a computer you keep.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
# the versions the kit passes with on a desktop; when the mirrors move on, change them here on purpose
VERSIONS=("quickshell 0.3.2" "sway 1:1.12" "qt6-base 6.12.1" "qt6-declarative 6.12.1")
NAME=sleepyshell-kit
USER_ID=$(id -u)
REPO=/home/kit/dev/sleepyshell

run() {
    docker exec --user kit --workdir "$REPO" \
        --env HOME=/home/kit --env USER=kit --env LANG=en_US.UTF-8 --env CI=true \
        --env XDG_RUNTIME_DIR="/run/user/$USER_ID" \
        --env DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$USER_ID/bus" \
        "$NAME" "$@"
}

start() {
    [ "${RUNNER_ENVIRONMENT:-}" = github-hosted ] || { echo "kit-machine: only for a GitHub-hosted runner"; exit 2; }
    # Ubuntu refuses user namespaces to programs without an AppArmor profile; CachyOS, the kit's home, does not
    sudo sysctl -q kernel.apparmor_restrict_unprivileged_userns=0
    # TRIAL: gdb may look into a process that it did not start
    sudo sysctl -q kernel.yama.ptrace_scope=0
    # a package mirror can stop sending; a new try keeps the build steps that are already done
    local try
    for try in 1 2 3; do
        docker build --tag "$NAME" --build-arg KIT_UID="$USER_ID" "$ROOT/.github/kit" && break
        [ "$try" -lt 3 ] || { echo "kit-machine: the CachyOS machine could not be built"; exit 1; }
        sleep 20
    done
    docker run --detach --name "$NAME" --privileged --cgroupns private --tmpfs /run --tmpfs /tmp \
        --volume "$ROOT:$REPO" "$NAME" >/dev/null
    local v name want have
    for _ in $(seq 60); do
        run systemctl --user list-units --no-legend >/dev/null 2>&1 && break
        sleep 1
    done
    run systemctl --user list-units --no-legend >/dev/null || {
        docker exec "$NAME" systemctl --no-pager --failed || true
        docker exec "$NAME" journalctl --no-pager -n 80 || docker logs "$NAME"
        echo "kit-machine: the user session did not start"
        exit 1
    }
    # the checkout is the user's shell, as on a desktop
    docker exec "$NAME" chown kit:kit /home/kit/dev
    run mkdir -p /home/kit/.config/quickshell
    run ln -s "$REPO" /home/kit/.config/quickshell/sleepyshell
    for v in "${VERSIONS[@]}"; do
        read -r name want <<<"$v"
        have=$(run pacman -Q "$name")
        echo "$have"
        case "$have" in "$name $want"-*) ;; *) echo "kit-machine: $name should be $want"; exit 1 ;; esac
    done
    run sh -c 'echo "$(nproc) processor threads"; df -h "$XDG_RUNTIME_DIR"; test -w "$XDG_RUNTIME_DIR"; qs --version; sway --version'
}

case "${1:-}" in
    start) start ;;
    run) shift; run "$@" ;;
    *) echo "usage: kit-machine.sh start | run COMMAND..."; exit 2 ;;
esac
