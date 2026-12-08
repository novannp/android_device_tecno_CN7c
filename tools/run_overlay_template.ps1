$ErrorActionPreference = "Continue"

$Root = "C:\CN7c"
$Image = Join-Path $Root "twrp\out\OrangeFox-CN7c-vendor_boot-overlay85-tee.img"
$LogDir = Join-Path $Root "twrp\out\overlay85_logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir "run.log"

function Log([string]$msg) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Add-Content -Path $Log -Value $line
    Write-Output $line
}

Log "=== overlay85 run start ==="

# If an older recovery is still up, grab whatever we can before rebooting.
$adb = @(adb devices 2>$null | Where-Object { $_ -match '\s+(device|recovery)\s*$' })
if ($adb.Count -ge 1) {
    $adbSerial = (@($adb)[0] -split '\s+')[0]
    Log "adb device $adbSerial; trying old logs before reboot"
    & adb -s $adbSerial pull "/tmp/recwrap.txt" (Join-Path $LogDir "old_recwrap.txt") 2>$null | Out-Null
    & adb -s $adbSerial pull "/tmp/diag.txt" (Join-Path $LogDir "old_diag.txt") 2>$null | Out-Null
    & adb -s $adbSerial reboot bootloader 2>&1 | Add-Content -Path $Log
    Start-Sleep -Seconds 15
    while (@(adb devices 2>$null | Where-Object { $_ -match '\s+(device|recovery)\s*$' }).Count -ge 1) { Start-Sleep -Seconds 3 }
}

$fbSerial = $null
$deadline = (Get-Date).AddSeconds(120)
while ((Get-Date) -lt $deadline) {
    $fbs = @(fastboot devices 2>$null | Where-Object { $_ -match '\s+fastboot\s*$' })
    if ($fbs.Count -ge 1) {
        $fbSerial = (@($fbs)[0] -split '\s+')[0]
        break
    }
    Start-Sleep -Seconds 2
}
if (-not $fbSerial) {
    Log "fastboot did not appear - device may need manual fastboot"
    exit 1
}
Log "fastboot device $fbSerial"

$flash = & fastboot -s $fbSerial flash vendor_boot_b $Image 2>&1
$flash | Add-Content -Path $Log
if ($LASTEXITCODE -ne 0) {
    Log "flash failed"
    exit 2
}
Log "flash ok; rebooting recovery"
& fastboot -s $fbSerial reboot recovery 2>&1 | Add-Content -Path $Log
Start-Sleep -Seconds 2

$adbSeen = $false
$deadline = (Get-Date).AddMinutes(4)
while ((Get-Date) -lt $deadline) {
    $rec = @(adb devices 2>$null | Where-Object { $_ -match '\s+(recovery|device)\s*$' })
    if ($rec.Count -ge 1) {
        $adbSeen = $true
        break
    }
    Start-Sleep -Seconds 2
}

if (-not $adbSeen) {
    Log "adb never appeared"
    exit 3
}
Log "adb recovery online; capturing TEE/decrypt progress"

# Capture repeatedly so we see the TEE bootstrap and where recovery stops.
$pullDeadline = (Get-Date).AddSeconds(100)
$n = 0
while ((Get-Date) -lt $pullDeadline) {
    $n++
    & adb pull "/tmp/recwrap.txt" (Join-Path $LogDir "recwrap.txt") 2>$null | Out-Null
    & adb pull "/tmp/recovery.log" (Join-Path $LogDir "recovery.log") 2>$null | Out-Null
    & adb pull "/tmp/diag.txt" (Join-Path $LogDir "diag.txt") 2>$null | Out-Null
    & adb pull "/tmp/touch_dmesg.txt" (Join-Path $LogDir "touch_dmesg.txt") 2>$null | Out-Null
    & adb pull "/tmp/touch_input.txt" (Join-Path $LogDir "touch_input.txt") 2>$null | Out-Null
    & adb pull "/tmp/data_probe.txt" (Join-Path $LogDir "data_probe.txt") 2>$null | Out-Null
    & adb pull "/diag.txt" (Join-Path $LogDir "diag_fallback.txt") 2>$null | Out-Null
    & adb pull "/proc/mounts" (Join-Path $LogDir "proc_mounts.txt") 2>$null | Out-Null
    & adb pull "/sys/fs/selinux/enforce" (Join-Path $LogDir "enforce.txt") 2>$null | Out-Null

    $rw = Join-Path $LogDir "recwrap.txt"
    $dg = Join-Path $LogDir "diag.txt"
    $rlog = Join-Path $LogDir "recovery.log"
    $marks = @()
    if (Test-Path $rw) {
        $txt = Get-Content $rw -Raw -ErrorAction SilentlyContinue
        foreach ($m in @("persist mounted", "tee_rest", "servicemanager=", "keystore2", "mobicore", "trustonic", "Using additional fstab", "Decrypt", "Set page", "main(", "GUI", "black")) {
            if ($txt -match [regex]::Escape($m)) { $marks += $m }
        }
    }
    $rwLen = 0; if (Test-Path $rw) { $rwLen = (Get-Item $rw).Length }
    $dgLen = 0; if (Test-Path $dg) { $dgLen = (Get-Item $dg).Length }
    $rlogLen = 0; if (Test-Path $rlog) { $rlogLen = (Get-Item $rlog).Length }
    $enf = "?"; if (Test-Path (Join-Path $LogDir "enforce.txt")) { $enf = ((Get-Content (Join-Path $LogDir "enforce.txt") -Raw) -replace "`r?`n", "") }
    Log ("capture {0}: recwrap={1}B diag={2}B recoverylog={3}B enforce={4} marks=[{5}]" -f $n, $rwLen, $dgLen, $rlogLen, $enf, ($marks -join ","))
    Start-Sleep -Seconds 5
}

Log "=== overlay85 capture finished ==="




