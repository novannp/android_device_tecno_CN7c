#!/system/bin/sh
# CN7c recovery diagnostic collector.
# Runs as a one-shot init service before/while /system/bin/recovery starts.
# Writes a text file that can be fetched with:
#   adb pull /tmp/diag.txt
#   adb pull /diag.txt        (fallback if /tmp is not writable)

umask 022
# The builder pre-creates /diag.txt on the rootfs.  adbd cannot read /tmp files
# in the stock recovery policy, so keep the diagnostic log on the rootfs where
# adb pull works without a shell.
LOG=/diag.txt
if ! ( : > "$LOG" ) 2>/dev/null; then
    LOG=/tmp/diag.txt
fi

exec >"$LOG" 2>&1
chmod 0644 "$LOG" 2>/dev/null || true

echo "=== CN7c recovery diagnostic ==="
date 2>&1 || true
echo "=== getprop ==="
getprop 2>&1 || true
echo "=== /proc/cmdline ==="
cat /proc/cmdline 2>&1 || true
echo "=== /proc/mounts ==="
cat /proc/mounts 2>&1 || true
echo "=== /tmp/pre_dri.txt (captured before nodrm, if present) ==="
cat /tmp/pre_dri.txt 2>&1 || true
echo "=== /tmp/pre_modules.txt (captured before nodrm, if present) ==="
cat /tmp/pre_modules.txt 2>&1 || true
echo "=== /tmp/pre_fb.txt (captured before/after fb0 symlink) ==="
cat /tmp/pre_fb.txt 2>&1 || true
echo "=== /tmp/pre_block.txt (captured before recovery) ==="
cat /tmp/pre_block.txt 2>&1 || true
echo "=== /tmp/nodrm.txt ==="
cat /tmp/nodrm.txt 2>&1 || true
echo "=== /proc/modules ==="
cat /proc/modules 2>&1 || true
echo "=== /lib/modules ==="
ls -la /lib/modules 2>&1 || true
ls -la /lib/modules/modules.load.recovery 2>&1 || true
ls -la /vendor/lib/modules 2>&1 || true
echo "=== /proc/partitions ==="
cat /proc/partitions 2>&1 || true
echo "=== ps before sleep ==="
ps -A 2>&1 || ps 2>&1 || true

# Give recovery/DRM time to initialize (or hang).
sleep 8

echo "=== ps after sleep ==="
ps -A 2>&1 || ps 2>&1 || true
echo "=== /tmp/recovery.log (TWRP stage log) ==="
cat /tmp/recovery.log 2>&1 || true
echo "=== /tmp/recwrap.txt (wrapped recovery stdout/stderr) ==="
cat /tmp/recwrap.txt 2>&1 || true
echo "=== recovery process state ==="
RPID=$(pidof recovery 2>/dev/null)
[ -z "$RPID" ] && RPID=$(ps -A 2>/dev/null | awk '/recovery$/ {print $2; exit}')
echo "recovery pid: $RPID"
if [ -n "$RPID" ]; then
    cat /proc/$RPID/status 2>&1 || true
    echo "--- wchan ---"
    cat /proc/$RPID/wchan 2>&1 || true
    echo "--- stack ---"
    cat /proc/$RPID/stack 2>&1 || true
    echo "--- fd ---"
    ls -l /proc/$RPID/fd 2>&1 || true
fi
echo "=== /proc/last_kmsg ==="
cat /proc/last_kmsg 2>&1 | tail -n 200 || true

echo "=== /sys/class/drm ==="
ls -la /sys/class/drm 2>&1 || true
find /sys/class/drm -maxdepth 2 -type f -print -exec cat {} \; 2>&1 || true
echo "=== /proc/fb ==="
cat /proc/fb 2>&1 || true
echo "=== /sys/class/graphics ==="
ls -la /sys/class/graphics 2>&1 || true
echo "=== /dev/graphics ==="
ls -la /dev/graphics 2>&1 || true
echo "=== /dev/dri ==="
ls -la /dev/dri 2>&1 || true
ls -la /dev/dri/card0 /dev/dri/renderD* 2>&1 || true
echo "=== /dev/input ==="
ls -la /dev/input 2>&1 || true
cat /proc/bus/input/devices 2>&1 || true
echo "=== /sys/class/leds ==="
ls -la /sys/class/leds 2>&1 || true
for d in /sys/class/leds/*; do
    [ -e "$d" ] || continue
    echo "--- $d ---"
    echo -n "name="; cat "$d/name" 2>&1 || true
    echo -n "brightness="; cat "$d/brightness" 2>&1 || true
    echo -n "max_brightness="; cat "$d/max_brightness" 2>&1 || true
done
echo "=== LED torch test (aw2023_led) ==="
LED=/sys/class/leds/aw2023_led
if [ -e "$LED/brightness" ]; then
    echo -n "max="; cat "$LED/max_brightness" 2>&1 || true
    MAX=$(cat "$LED/max_brightness" 2>/dev/null || echo 1)
    [ -n "$MAX" ] || MAX=1
    echo -n "before="; cat "$LED/brightness" 2>&1 || true
    echo "$MAX" > "$LED/brightness" 2>&1 || true
    sleep 2
    echo -n "on="; cat "$LED/brightness" 2>&1 || true
    echo 0 > "$LED/brightness" 2>&1 || true
    sleep 1
    echo -n "off="; cat "$LED/brightness" 2>&1 || true
else
    echo "no $LED/brightness"
fi
echo "=== /dev/block/by-name ==="
ls -la /dev/block/by-name 2>&1 || true
echo "=== selinux enforce ==="
cat /sys/fs/selinux/enforce 2>&1 || true
getenforce 2>&1 || true
echo "=== block sizes ==="
for d in /dev/block/by-name/super /dev/block/by-name/userdata \
         /dev/block/by-name/metadata /dev/block/dm-2 /dev/block/dm-3 \
         /dev/block/dm-4 /dev/block/dm-5 /dev/block/dm-6 /dev/block/dm-7 \
         /dev/block/dm-8 /dev/block/dm-9; do
    [ -e "$d" ] || continue
    echo -n "$d size="
    /system/bin/blockdev --getsize64 "$d" 2>&1 || true
done
echo "=== trustonic/keymaster services ==="
getprop ro.vendor.trustonic.ready 2>&1 || true
getprop ro.vendor.mtk_trustonic_tee_support 2>&1 || true
for svc in hwservicemanager mobicore tee-1-1 keymint-trustonic gatekeeper-trustonic boot-hal-mtk; do
    echo -n "$svc: "
    getprop "init.svc.$svc" 2>&1 || true
done
ps -A 2>&1 | grep -Ei 'hwservicemanager|mobicore|trustonic|keymint|gatekeeper|tee' || true
echo "=== keymaster/tee dmesg ==="
dmesg 2>&1 | grep -Ei 'mobicore|trustonic|keymaster|keymint|gatekeeper|tee|mcDriver' | tail -n 200 || true

echo "=== dmesg tail ==="
dmesg 2>&1 | tail -n 400 || true
echo "=== dmesg filtered ==="
dmesg 2>&1 | grep -Ei 'drm|disp|panel|touch|module|firmware|error|fail|mediatek|mtk' | tail -n 300 || true
echo "=== dmesg recwrap/recovery ==="
dmesg 2>&1 | grep -Ei 'recwrap|recovery|linker|CANNOT LINK|FATAL|avc: denied' | tail -n 400 || true
echo "=== logcat ==="
timeout 10 logcat -d -v threadtime 2>&1 || true
echo "=== logcat filtered ==="
timeout 10 logcat -d -v threadtime 2>&1 | grep -Ei 'minuitwrp|drm|recovery|fatal|error|fail' | tail -n 300 || true

echo "=== second snapshot after 20s ==="
sleep 20
echo "--- /proc/modules ---"
cat /proc/modules 2>&1 || true
echo "--- ps ---"
ps -A 2>&1 || ps 2>&1 || true
echo "--- /tmp/recovery.log tail ---"
tail -n 300 /tmp/recovery.log 2>&1 || true
echo "--- drm ---"
ls -la /sys/class/drm 2>&1 || true
find /sys/class/drm -maxdepth 2 -type f -print -exec cat {} \; 2>&1 || true
echo "--- fb ---"
cat /proc/fb 2>&1 || true
ls -la /sys/class/graphics /dev/graphics /dev/dri 2>&1 || true
echo "--- dmesg tail ---"
dmesg 2>&1 | tail -n 300 || true
echo "--- logcat filtered ---"
timeout 10 logcat -d -v threadtime 2>&1 | grep -Ei 'minuitwrp|drm|recovery|fatal|error|fail' | tail -n 300 || true
echo "=== touchscreen diagnostic ==="
echo "--- /proc/bus/input/devices ---"
cat /proc/bus/input/devices 2>&1 || true
echo "--- /sys/class/input ---"
ls -la /sys/class/input 2>&1 || true
for d in /sys/class/input/event*; do
    [ -e "$d" ] || continue
    echo "### $d"
    ls -la "$d" 2>&1 || true
    echo "--- name ---"; cat "$d/device/name" 2>&1 || true
    echo "--- uevent ---"; cat "$d/uevent" 2>&1 || true
    echo "--- device/uevent ---"; cat "$d/device/uevent" 2>&1 || true
    echo "--- capabilities ---"
    for c in ev key abs rel prop; do
        echo -n "cap_$c="; cat "$d/device/capabilities/$c" 2>&1 || true
    done
done
echo "--- /dev/input ---"
ls -la /dev/input 2>&1 || true
echo "--- getevent -p ---"
if [ -x /system/bin/getevent ]; then
    timeout 5 /system/bin/getevent -p 2>&1 || true
elif command -v getevent >/dev/null 2>&1; then
    timeout 5 getevent -p 2>&1 || true
fi
echo "--- gt9895 sysfs ---"
ls -la /sys/module/gt9895 2>&1 || true
ls -la /sys/module/tui_common 2>&1 || true
echo "--- SPI bus ---"
ls -la /sys/bus/spi 2>&1 || true
ls -la /sys/bus/spi/devices 2>&1 || true
ls -la /sys/bus/spi/drivers 2>&1 || true
echo "--- platform mtk-tpd3 ---"
ls -la /sys/bus/platform/devices/mtk-tpd3 2>&1 || true
ls -la /sys/bus/platform/devices 2>&1 | grep -E 'tpd|spi|touch|goodix' 2>&1 || true
ls -la /sys/bus/platform/drivers 2>&1 | grep -E 'tpd|spi|touch|goodix|gt9895' 2>&1 || true
echo "--- GTP / gt9895 dmesg ---"
dmesg 2>&1 | grep -Ei 'GTP|gt9895|goodix|mtk-tpd3|spi.*tpd' | tail -n 200 || true
echo "--- FocalTech / adaptive-ts dmesg ---"
dmesg 2>&1 | grep -Ei 'focal|FTS_TS|adaptive|tran_touch|thp|ft3683' | tail -n 300 || true
echo "--- FocalTech modules ---"
ls -la /sys/module/focaltech_ft3683g /sys/module/adaptive_ts /sys/module/tran_touch 2>&1 || true
echo "--- SPI device modalias/driver ---"
for d in /sys/bus/spi/devices/*; do
    [ -e "$d" ] || continue
    echo "### $d"
    cat "$d/modalias" 2>&1 || true
    ls -la "$d/driver" 2>&1 || true
    cat "$d/of_node/compatible" 2>&1 | tr '\0' ' ' || true
    echo
done
echo "--- input devices after touch load ---"
cat /proc/bus/input/devices 2>&1 || true
echo "=== BCB misc ==="
dd if=/dev/block/by-name/misc of=/diag_misc.bin bs=1088 count=1 2>&1 || true
echo "=== post-touch wait ==="
i=0
while [ "$i" -lt 110 ]; do
    /system/bin/toybox sleep 10
    i=$((i + 10))
    echo "heartbeat ${i}s"
done
echo "--- touch sysfs post-touch ---"
ls -l /sys/bus/spi/devices/spi3.0/ 2>&1 || true
for f in fts_esd_mode fts_fw_version fts_driver_info; do
    if [ -e "/sys/bus/spi/devices/spi3.0/$f" ]; then
        echo -n "$f="
        cat "/sys/bus/spi/devices/spi3.0/$f" 2>&1 || true
    fi
done
echo "--- /proc/interrupts touch ---"
grep -Ei 'spi|tpd|fts' /proc/interrupts 2>&1 || true
echo "--- /proc/bus/input/devices post-touch ---"
cat /proc/bus/input/devices 2>&1 || true
echo "--- /dev/input post-touch ---"
ls -la /dev/input 2>&1 || true
echo "--- dmesg touch post-touch ---"
dmesg 2>&1 | grep -Ei 'focal|FTS_TS|adaptive|ft3683|input:|mtk-tpd' | tail -n 300 || true

echo "=== LED torch test after module load ==="
for LED in /sys/class/leds/flashlight /sys/class/leds/led:torch_0 /sys/class/leds/aw2023_led; do
    echo "--- $LED ---"
    if [ -e "$LED/brightness" ]; then
        echo -n "max="; cat "$LED/max_brightness" 2>&1 || true
        MAX=$(cat "$LED/max_brightness" 2>/dev/null || echo 1)
        [ -n "$MAX" ] || MAX=1
        echo -n "before="; cat "$LED/brightness" 2>&1 || true
        echo "$MAX" > "$LED/brightness" 2>&1 || true
        sleep 3
        echo -n "on="; cat "$LED/brightness" 2>&1 || true
        echo 0 > "$LED/brightness" 2>&1 || true
        sleep 1
        echo -n "off="; cat "$LED/brightness" 2>&1 || true
    else
        echo "no $LED/brightness"
    fi
done
/system/bin/toybox ls -la /sys/class/leds 2>&1 || true
echo "--- flashlight/aw2023 module state ---"
cat /proc/modules 2>&1 | grep -Ei 'aw2023|tran_led|tran_flashlight|flashlight' || true
dmesg 2>&1 | grep -Ei 'aw2023|tran_led|tran_flashlight|flashlight|torch' | tail -n 160 || true

echo "=== LED module extraction (after touch) ==="
for p in /odm/lib/modules /odm_dlkm/lib/modules /vendor_dlkm/lib/modules /vendor/lib/modules; do
    for m in leds_aw2023.ko tran-led-core.ko tran_flashlight.ko; do
        [ -e "$p/$m" ] || continue
        echo "found $p/$m"
        case "$m" in
            leds_aw2023.ko) out=/diag_leds_aw2023.ko ;;
            tran-led-core.ko) out=/diag_tran_led_core.ko ;;
            tran_flashlight.ko) out=/diag_tran_flashlight.ko ;;
        esac
        /system/bin/toybox cp "$p/$m" "$out" 2>&1 || true
    done
done
if [ ! -s /diag_leds_aw2023.ko ] || [ ! -s /diag_tran_led_core.ko ] || [ ! -s /diag_tran_flashlight.ko ]; then
    for spec in "dm-2 odm" "dm-3 odm_dlkm" "dm-9 vendor_dlkm"; do
        set -- $spec
        dev=/dev/block/$1
        label=$2
        mnt=/tmp/ledmnt
        [ -e "$dev" ] || { echo "$label: no $dev"; continue; }
        /system/bin/toybox mkdir -p "$mnt" 2>&1 || true
        echo "--- trying $label ($dev) ---"
        for fs in erofs ext4 f2fs; do
            if /system/bin/toybox mount -t "$fs" -o ro "$dev" "$mnt" 2>&1; then
                echo "mounted $label as $fs"
                break
            fi
        done
        /system/bin/toybox ls -la "$mnt/lib/modules" 2>&1 | tail -n 60 || true
        for m in leds_aw2023.ko tran-led-core.ko tran_flashlight.ko; do
            [ -e "$mnt/lib/modules/$m" ] || continue
            case "$m" in
                leds_aw2023.ko) out=/diag_leds_aw2023.ko ;;
                tran-led-core.ko) out=/diag_tran_led_core.ko ;;
                tran_flashlight.ko) out=/diag_tran_flashlight.ko ;;
            esac
            /system/bin/toybox cp "$mnt/lib/modules/$m" "$out" 2>&1 || true
        done
        /system/bin/toybox umount "$mnt" 2>&1 || true
        [ -s /diag_leds_aw2023.ko ] && [ -s /diag_tran_led_core.ko ] && [ -s /diag_tran_flashlight.ko ] && break
    done
fi
for f in /diag_leds_aw2023.ko /diag_tran_led_core.ko /diag_tran_flashlight.ko; do
    echo -n "$f size="
    /system/bin/toybox wc -c < "$f" 2>&1 || true
done

echo "=== partition mount tests (read-only) ==="
for spec in "dm-5 system_root" "dm-7 system_ext" "dm-4 product" "dm-8 vendor" "dm-2 odm" "dm-9 vendor_dlkm"; do
    set -- $spec
    dev=/dev/block/$1
    label=$2
    mnt=/tmp/mnt_$label
    [ -e "$dev" ] || { echo "$label: no $dev"; continue; }
    /system/bin/toybox mkdir -p "$mnt" 2>&1 || true
    ok=0
    for fs in ext4 erofs f2fs; do
        if /system/bin/toybox mount -t "$fs" -o ro "$dev" "$mnt" 2>&1; then
            ok=1
            echo "MOUNT OK $label ($dev, $fs)"
            break
        fi
    done
    if [ "$ok" = 1 ]; then
        /system/bin/toybox ls -la "$mnt" 2>&1 | head -n 8 || true
        /system/bin/toybox umount "$mnt" 2>&1 || true
    else
        echo "MOUNT FAIL $label ($dev)"
    fi
done
echo "=== done ==="
