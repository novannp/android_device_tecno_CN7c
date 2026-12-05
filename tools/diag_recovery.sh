#!/system/bin/sh
# CN7c recovery diagnostic collector.
# Runs as a one-shot init service before/while /system/bin/recovery starts.
# Writes a text file that can be fetched with:
#   adb pull /tmp/diag.txt
#   adb pull /diag.txt        (fallback if /tmp is not writable)

umask 022
LOG=/tmp/diag.txt
mkdir -p /tmp 2>/dev/null
if ! touch /tmp/.diag_write_test 2>/dev/null; then
    LOG=/diag.txt
fi
rm -f /tmp/.diag_write_test 2>/dev/null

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
echo "=== /dev/block/by-name ==="
ls -la /dev/block/by-name 2>&1 || true
echo "=== selinux enforce ==="
cat /sys/fs/selinux/enforce 2>&1 || true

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
    /system/bin/getevent -p 2>&1 || true
elif command -v getevent >/dev/null 2>&1; then
    getevent -p 2>&1 || true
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
echo "=== done ==="
