#!/bin/sh
# temps.sh [HWMON_DIR]: the temperatures the CPU / memory panel (SysInfoPanel) shows, read from hwmon in sysfs only.
# HWMON_DIR defaults to /sys/class/hwmon; the tests point it at a fake tree.
#
# Prints one line per reading, in milli-°C as sysfs gives it:
#   TEMP CPU <m°C>                   the one CPU sensor, by the order below
#   TEMP GPU <m°C>                   the one GPU sensor, by the order below (amdgpu: its edge sensor)
#   TEMP GPU junction <m°C>          amdgpu's hot spot, only when the chosen GPU has one
#   TEMP nvme <label> <node> <m°C>   every NVMe sensor; the device node is appended because an NVMe's hwmon number
#                                    does not follow its nvme number (hwmon1 can be nvme1 and hwmon2 nvme0)
# A missing or unreadable sensor prints nothing, which hides its row.
#
# Order (lower wins; on a tie the first hwmon wins):
#   CPU  1 k10temp (Tctl)   2 zenpower (Tctl, then Tdie)   3 coretemp (Package id 0)   9 acpitz
#        k10temp and zenpower never load together; acpitz is a board zone, not the CPU, so it is only the last resort.
#   GPU  1 amdgpu with a junction sensor (a discrete card)   2 other amdgpu (an APU's)   3 nouveau   4 xe (pkg)
#        5 i915 (pkg). A discrete card beats the integrated one on a hybrid laptop. NVIDIA's own driver has no hwmon.
#   A sensor without the expected label falls back to the hwmon's first temperature.
exec 2>/dev/null
root=${1:-/sys/class/hwmon}
cpu= cpu_rank=99
gpu= gpu_hot= gpu_rank=99

# labelled DIR LABEL: the reading of DIR's sensor with that label, nothing when there is none
labelled() {
    for l in "$1"/temp*_label; do
        [ "$(cat "$l")" = "$2" ] && cat "${l%_label}_input" && return
    done
}

# first DIR: the reading of DIR's first temperature sensor
first() {
    for f in "$1"/temp*_input; do
        cat "$f" && return
    done
}

# whole numbers only, so a stray line cannot reach the panel's parser
num() {
    case $1 in '' | *[!0-9-]*) return 1 ;; esac
}

for h in "$root"/hwmon*; do
    n=$(cat "$h/name") || continue
    t= j= r=
    case $n in
        nvme)
            d=$(basename "$(readlink -f "$h/device")")
            for f in "$h"/temp*_input; do
                v=$(cat "$f")
                num "$v" && echo "TEMP nvme $(cat "${f%_input}_label") $d $v"
            done
            continue ;;
        k10temp) r=1 t=$(labelled "$h" Tctl) ;;
        zenpower) r=2 t=$(labelled "$h" Tctl); [ -n "$t" ] || t=$(labelled "$h" Tdie) ;;
        coretemp) r=3 t=$(labelled "$h" "Package id 0") ;;
        acpitz) r=9 ;;
        amdgpu) t=$(labelled "$h" edge) j=$(labelled "$h" junction); if num "$j"; then r=1; else r=2 j=; fi ;;
        nouveau) r=3 ;;
        xe) r=4 t=$(labelled "$h" pkg) ;;
        i915) r=5 t=$(labelled "$h" pkg) ;;
        *) continue ;;
    esac
    num "$t" || t=$(first "$h")
    num "$t" || continue
    case $n in
        k10temp | zenpower | coretemp | acpitz)
            [ "$r" -lt "$cpu_rank" ] && cpu=$t cpu_rank=$r ;;
        *)
            [ "$r" -lt "$gpu_rank" ] && gpu=$t gpu_hot=$j gpu_rank=$r ;;
    esac
done

[ -n "$cpu" ] && echo "TEMP CPU $cpu"
[ -n "$gpu" ] && echo "TEMP GPU $gpu"
[ -n "$gpu_hot" ] && echo "TEMP GPU junction $gpu_hot"
exit 0
