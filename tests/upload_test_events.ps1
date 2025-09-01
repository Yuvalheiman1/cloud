param(
    [Parameter(Mandatory=$true)][int]$RatePerSecond,  # number of events to upload each second
    [Parameter(Mandatory=$true)][int]$DurationSeconds, # how many seconds to run
    [string]$Bucket="mobility-monitor-raw-events",
    [string]$WorkingDir="generated_events",
    [int]$PreGenerateBuffer=5,
    [int]$CameraCount=50,
    [string]$Prefix="",  # optional prefix inside bucket e.g. "raw" -> raw/year=.../month=...
    [switch]$SkipValidation
)

# Total events needed
$TotalEvents = $RatePerSecond * $DurationSeconds
Write-Host "Preparing to generate $TotalEvents events for $DurationSeconds s at $RatePerSecond /s"

# Generate events using python script (ensure file exists)
if (-not (Test-Path .\prepare_events.py)) {
    Write-Error "prepare_events.py not found in current directory."; exit 1
}

# Pre-generate everything for simplicity (avoids generation during timing loop)
python .\prepare_events.py --count $TotalEvents --out-dir $WorkingDir --cameras $CameraCount | Write-Host

# Resolve working dir to absolute for consistent substring math
$workingDirResolved = (Resolve-Path $WorkingDir).Path

# Collect all files (already partitioned) — exclude manifest
$files = Get-ChildItem -Path $workingDirResolved -Recurse -File -Filter *.json | Where-Object { $_.Name -ne 'manifest.txt' } | Sort-Object FullName
if ($files.Count -lt $TotalEvents) {
    Write-Error "Generated only $($files.Count) files, expected $TotalEvents"; exit 1
}

Write-Host "Starting upload loop..."
$start = Get-Date
for ($sec = 0; $sec -lt $DurationSeconds; $sec++) {
    $windowStart = Get-Date
    $offsetStart = $sec * $RatePerSecond
    $batch = $files[$offsetStart..($offsetStart + $RatePerSecond - 1)]

    $failures = 0
    $expectedPattern = '^year=\d{4}/month=\d{2}/day=\d{2}/camera_id=cam-\d{2}/event-[0-9a-f]{32}\.json$'
    foreach ($file in $batch) {
        $relativePath = $file.FullName.Substring($workingDirResolved.Length + 1)
        # Force forward slashes (some environments keep backslashes)
        $relativePath = $relativePath -replace '\\','/'
        # Strip accidental leading working dir folder name
        if ($relativePath -match '^generated_events/') { $relativePath = $relativePath -replace '^generated_events/','' }
        if (-not $SkipValidation -and $relativePath -notmatch $expectedPattern) {
            Write-Warning ("Skipping file with unexpected path pattern: {0}" -f $relativePath)
            continue
        }
        $s3Key = if ([string]::IsNullOrWhiteSpace($Prefix)) { $relativePath } else { "$Prefix/$relativePath" }
        # Double sanitize any accidental backslashes again
        $s3Key = $s3Key -replace '\\','/'
        $cmd = aws s3 cp $file.FullName "s3://$Bucket/$s3Key" --content-type application/json 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Upload failed: $relativePath -> s3://$Bucket/$s3Key :: $cmd"
            $failures++
        }
    }

    $elapsed = (Get-Date) - $windowStart
    $sleepMs = [int]([Math]::Max(0, 1000 - $elapsed.TotalMilliseconds))
    if ($sleepMs -gt 0 -and $sec -lt ($DurationSeconds - 1)) { Start-Sleep -Milliseconds $sleepMs }

    $uploaded = ($sec + 1) * $RatePerSecond
    Write-Host ("[{0}/{1}s] Uploaded {2}/{3} events (failures this second: {4})" -f ($sec+1), $DurationSeconds, $uploaded, $TotalEvents, $failures)
}

$totalElapsed = (Get-Date) - $start
Write-Host "Done. Uploaded $TotalEvents events in $([int]$totalElapsed.TotalSeconds)s"
