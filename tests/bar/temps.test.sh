#!/bin/bash
# bar/temps.test.sh [TREE]: the CPU / memory panel's temperatures (scripts/temps.py) find a sensor on AMD, Intel and
# other machines, pick one by a fixed order, and give the chosen amdgpu's VRAM use.
#
# Tier 3 (cosmetic, with one wrong-answer risk: a row that shows a board or iGPU sensor as the CPU or GPU). Fake
# /sys/class/hwmon trees are built in the run folder and the tree's script reads each one, in the sandbox. Checks: an
# AMD desktop as before (k10temp Tctl, amdgpu edge and junction, NVMe drives by device node); an Intel laptop gets
# coretemp's package sensor, not acpitz, and its xe GPU; zenpower is read; acpitz and the first sensor are the last
# resort; a discrete amdgpu beats an APU's and nouveau; i915 is read when it has a temperature; a machine with no known
# sensor prints nothing; unreadable or non-numeric readings print nothing. VRAM: read from the chosen amdgpu's own
# device folder (not an APU's beside a discrete card); none for a GPU without the files, a zero total or junk. Prints PASS or FAIL per check; exits 1 on
# any FAIL.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/../common/env.sh"
TREE=$(readlink -f "${1:-$LIVE}")
NAME=temps-$$
D=$RUN/$NAME
mkdir -p "$D"
trap 'bash "$KIT/common/cleanup.sh" "$D" >/dev/null' EXIT
python3 -I "$KIT/common/guard.py" snapshot "$NAME" >/dev/null
cp "$TREE/scripts/temps.py" "$D/temps.py"

# hw CASE N NAME [LABEL=MILLIDEG | =MILLIDEG]...: hwmonN of CASE with that name; an empty label writes no _label file
hw() {
    local h="$D/$1/hwmon$2" i=1 s
    mkdir -p "$h"
    echo "$3" > "$h/name"
    shift 3
    for s in "$@"; do
        [ -n "${s%%=*}" ] && echo "${s%%=*}" > "$h/temp${i}_label"
        echo "${s#*=}" > "$h/temp${i}_input"
        i=$((i + 1))
    done
}
# nvme CASE N NODE: give hwmonN of CASE a device link to an NVMe node
nvme() {
    mkdir -p "$D/$1/dev/$3"
    ln -s "../dev/$3" "$D/$1/hwmon$2/device"
}
# vram CASE N USED TOTAL: give hwmonN of CASE a device folder with amdgpu's VRAM files (a TOTAL of - writes none)
vram() {
    mkdir -p "$D/$1/pci$2"
    echo "$3" > "$D/$1/pci$2/mem_info_vram_used"
    [ "$4" = - ] || echo "$4" > "$D/$1/pci$2/mem_info_vram_total"
    ln -s "../pci$2" "$D/$1/hwmon$2/device"
}

hw amd 0 nvme Composite=41850 "Sensor 1=39850"; nvme amd 0 nvme1
hw amd 1 k10temp Tctl=52125 Tccd1=47000
hw amd 2 amdgpu edge=48000 junction=55000 mem=60000; vram amd 2 3221225472 17163091968
hw amd 3 nvme Composite=35850; nvme amd 3 nvme0
hw intel 0 acpitz =27800
hw intel 1 coretemp "Core 0=61000" "Package id 0=63000"
hw intel 2 xe vram=50000 pkg=45000
hw intel 3 iwlwifi =40000
hw zen 0 zenpower Tdie=44000 Tctl=54000
hw acpi 0 acpitz =27800
hw acpi 1 nct6775 SYSTIN=30000
hw nolabel 0 coretemp =58000 =57000
hw hybrid 0 amdgpu edge=40000
hw hybrid 1 nouveau =62000
hw hybrid 2 amdgpu edge=51000 junction=59000; vram hybrid 2 1000 8000
vram hybrid 0 7 9
hw apu 0 amdgpu edge=45000; vram apu 0 - -
hw zero 0 amdgpu edge=45000; vram zero 0 5 0
hw junk 0 amdgpu edge=45000; vram junk 0 N/A 8000
hw halfvram 0 amdgpu edge=45000; vram halfvram 0 5 -
hw nouveau 0 nouveau =62000
hw i915 0 i915 pkg=49000
hw none 0 nct6775 SYSTIN=30000
hw none 1 iwlwifi =40000
hw broken 0 coretemp "Package id 0=N/A"
hw broken 1 amdgpu edge=
mkdir -p "$D/empty"

cases="amd apu zero junk halfvram intel zen acpi nolabel hybrid nouveau i915 none broken empty"
timeout 30 bash "$KIT/common/sandbox.sh" "$D" sh -c \
    'for c in '"$cases"'; do python3 -I "$1/temps.py" "$1/$c" > "$1/$c.out"; echo $? > "$1/$c.rc"; done' sh "$D"
rc=0

# expect CASE WHAT LINE...: CASE printed exactly these lines, in any order, and exited 0
expect() {
    local c=$1 what=$2 want got
    shift 2
    want=$(printf '%s\n' "$@" | sed '/^$/d' | sort)
    got=$(sort "$D/$c.out" 2>/dev/null)
    if [ "$want" = "$got" ] && [ "$(cat "$D/$c.rc" 2>/dev/null)" = 0 ]; then
        echo "PASS $what"
    else
        echo "FAIL $what (got: $(printf '%s' "$got" | tr '\n' '|'))"
        rc=1
    fi
}

expect amd "AMD desktop: k10temp Tctl, amdgpu edge and junction, each NVMe sensor with its device node" \
    "TEMP CPU 52125" "TEMP GPU 48000" "TEMP GPU junction 55000" \
    "TEMP nvme Composite nvme1 41850" "TEMP nvme Sensor 1 nvme1 39850" "TEMP nvme Composite nvme0 35850" \
    "VRAM 3221225472 17163091968"
expect apu "an amdgpu whose device folder has no VRAM files: the GPU temperature, no VRAM line" "TEMP GPU 45000"
expect zero "a VRAM total of 0 prints no VRAM line" "TEMP GPU 45000"
expect junk "a non-numeric VRAM reading prints no VRAM line" "TEMP GPU 45000"
expect halfvram "a used file without a total prints no VRAM line" "TEMP GPU 45000"
expect intel "Intel laptop: coretemp's package sensor beats acpitz, xe's pkg sensor is the GPU, iwlwifi is ignored" \
    "TEMP CPU 63000" "TEMP GPU 45000"
expect zen "zenpower: Tctl, like k10temp" "TEMP CPU 54000"
expect acpi "only acpitz: it is the CPU row's last resort; an unknown chip is ignored" "TEMP CPU 27800"
expect nolabel "a known chip without the expected label falls back to its first sensor" "TEMP CPU 58000"
expect hybrid "a discrete amdgpu (with a junction sensor) beats nouveau and an APU's amdgpu" \
    "TEMP GPU 51000" "TEMP GPU junction 59000" "VRAM 1000 8000"
expect nouveau "nouveau alone is the GPU" "TEMP GPU 62000"
expect i915 "i915 with a pkg temperature is the GPU" "TEMP GPU 49000"
expect none "no known sensor: nothing is printed, so the rows hide" ""
expect broken "non-numeric or empty readings print nothing" ""
expect empty "an empty hwmon folder prints nothing" ""

if python3 -I "$KIT/common/guard.py" verify "$NAME" >/dev/null; then
    echo "PASS no real file changed"
else
    echo "FAIL a real file changed"
    rc=1
fi
exit $rc
