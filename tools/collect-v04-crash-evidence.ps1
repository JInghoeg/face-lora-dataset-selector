#Requires -Version 5.1
<#
Read-only evidence collector for v0.4 Windows Portable crash triage (#112).

Scans only known Face LoRA QA roots, reads build metadata/runtime logs,
reads matching Windows Application Error/WER events, and correlates timestamps.

It writes nothing, deletes nothing, downloads nothing and starts no application.
#>
[CmdletBinding()]
param(
    [ValidateRange(1, 2160)]
    [int]$Hours = 336,

    [ValidateRange(1, 50)]
    [int]$MaxLogs = 8,

    [switch]$AsJson,

    [string]$FixtureRoot = "",

    [switch]$SkipWindowsEvents
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ExeName = "Face LoRA Dataset Selector.exe"
$AppNeedle = "Face LoRA Dataset Selector"
$Since = (Get-Date).AddHours(-1 * $Hours)
$Warnings = @()

function Read-TextSafe {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $null
    }
    try {
        return Get-Content -LiteralPath $Path -Raw -ErrorAction Stop
    }
    catch {
        $script:Warnings += "Unable to read text file: $Path :: $($_.Exception.Message)"
        return $null
    }
}

function Read-JsonSafe {
    param([string]$Path)
    $raw = Read-TextSafe $Path
    if ([string]::IsNullOrWhiteSpace($raw)) {
        return $null
    }
    try {
        return $raw | ConvertFrom-Json -ErrorAction Stop
    }
    catch {
        $script:Warnings += "Unable to parse JSON: $Path :: $($_.Exception.Message)"
        return $null
    }
}

function Get-ObjectProperty {
    param([object]$Object, [string]$Name)
    if ($null -eq $Object) {
        return $null
    }
    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property) {
        return $null
    }
    return $property.Value
}

function Get-Candidates {
    if (-not [string]::IsNullOrWhiteSpace($FixtureRoot)) {
        $base = [IO.Path]::GetFullPath($FixtureRoot).TrimEnd("\")
        return @(
            [pscustomobject]@{
                Name = "Unified QA"
                Root = Join-Path $base "FaceLoRA-v04-Unified-QA"
                AppRootRelative = "app"
                MetadataRelative = "QA_REPORT.json"
                MarkerRelative = ".unified-qa-artifact-id"
                MarkerKind = "artifact_id"
            },
            [pscustomobject]@{
                Name = "Luna Composite QA"
                Root = Join-Path $base "FaceLoRA-Luna-v04-QA"
                AppRootRelative = "app"
                MetadataRelative = "QA_INFO.json"
                MarkerRelative = ".luna-artifact-id"
                MarkerKind = "artifact_id"
            },
            [pscustomobject]@{
                Name = "Canonical QA runtime"
                Root = Join-Path $base "FaceLoRA-QA"
                AppRootRelative = "runtime\Face-LoRA-Dataset-Selector"
                MetadataRelative = "current\QA_INFO.txt"
                MarkerRelative = "qa-runtime-fingerprint.txt"
                MarkerKind = "runtime_fingerprint"
            }
        )
    }

    return @(
        [pscustomobject]@{
            Name = "Unified QA"
            Root = "G:\FaceLoRA-v04-Unified-QA"
            AppRootRelative = "app"
            MetadataRelative = "QA_REPORT.json"
            MarkerRelative = ".unified-qa-artifact-id"
            MarkerKind = "artifact_id"
        },
        [pscustomobject]@{
            Name = "Luna Composite QA"
            Root = "G:\FaceLoRA-Luna-v04-QA"
            AppRootRelative = "app"
            MetadataRelative = "QA_INFO.json"
            MarkerRelative = ".luna-artifact-id"
            MarkerKind = "artifact_id"
        },
        [pscustomobject]@{
            Name = "Canonical QA runtime"
            Root = "G:\FaceLoRA-QA"
            AppRootRelative = "runtime\Face-LoRA-Dataset-Selector"
            MetadataRelative = "current\QA_INFO.txt"
            MarkerRelative = "qa-runtime-fingerprint.txt"
            MarkerKind = "runtime_fingerprint"
        }
    )
}

function Test-AppRunning {
    param([string]$ExecutablePath)

    if (-not [string]::IsNullOrWhiteSpace($FixtureRoot)) {
        return $false
    }
    if ($env:OS -ne "Windows_NT") {
        return $false
    }
    if (-not (Get-Command Get-CimInstance -ErrorAction SilentlyContinue)) {
        return $false
    }

    try {
        $wanted = [IO.Path]::GetFullPath($ExecutablePath)
        $processes = Get-CimInstance Win32_Process -Filter "Name='$ExeName'" -ErrorAction Stop
        foreach ($process in @($processes)) {
            $path = [string]$process.ExecutablePath
            if ([string]::IsNullOrWhiteSpace($path)) {
                continue
            }
            try {
                if ([IO.Path]::GetFullPath($path).Equals($wanted, [StringComparison]::OrdinalIgnoreCase)) {
                    return $true
                }
            }
            catch {
            }
        }
    }
    catch {
        $script:Warnings += "Unable to query running process path: $($_.Exception.Message)"
    }
    return $false
}

function Parse-RuntimeTime {
    param([object]$Event)

    if ($null -eq $Event) {
        return $null
    }
    $value = Get-ObjectProperty $Event "time"
    if ([string]::IsNullOrWhiteSpace([string]$value)) {
        return $null
    }

    $parsed = [datetime]::MinValue
    $ok = [datetime]::TryParseExact(
        [string]$value,
        "yyyy-MM-dd HH:mm:ss",
        [Globalization.CultureInfo]::InvariantCulture,
        [Globalization.DateTimeStyles]::AssumeLocal,
        [ref]$parsed
    )
    if ($ok) {
        return $parsed
    }
    return $null
}

function Summarize-RuntimeLog {
    param([IO.FileInfo]$File, [bool]$IsNewest, [bool]$AppRunning)

    $lines = @()
    try {
        $lines = @(Get-Content -LiteralPath $File.FullName -ErrorAction Stop)
    }
    catch {
        $script:Warnings += "Unable to read runtime log: $($File.FullName) :: $($_.Exception.Message)"
    }

    $events = @()
    $signals = @()
    $signalPattern = "(?i)(Fatal Python error|Windows fatal exception|unhandled exception|thread exception|Traceback|Access violation|0xC0000005|segmentation fault|UnicodeDecodeError|MLOperatorAuthorImpl|E_INVALIDARG)"

    foreach ($line in $lines) {
        if ($line -match $signalPattern) {
            $signals += $line.Trim()
        }
        if ([string]::IsNullOrWhiteSpace($line)) {
            continue
        }
        try {
            $event = $line | ConvertFrom-Json -ErrorAction Stop
            if ($null -ne (Get-ObjectProperty $event "event")) {
                $events += $event
            }
        }
        catch {
        }
    }

    $eventNames = @($events | ForEach-Object { [string](Get-ObjectProperty $_ "event") })
    $lastEvent = if ($events.Count -gt 0) { $events[-1] } else { $null }
    $lastEventName = if ($null -ne $lastEvent) { [string](Get-ObjectProperty $lastEvent "event") } else { "" }
    $lastEventTime = Parse-RuntimeTime $lastEvent

    $hasProcessExit = $eventNames -contains "process_exit"
    $hasWindowCloseBegin = $eventNames -contains "window_close_begin"
    $hasWindowCloseComplete = $eventNames -contains "window_close_complete"
    $hasFatalSignal = $signals.Count -gt 0

    if ($hasProcessExit) {
        $classification = "NORMAL_PROCESS_EXIT"
    }
    elseif ($IsNewest -and $AppRunning) {
        $classification = "ACTIVE_PROCESS_NO_EXIT_YET"
    }
    elseif ($hasFatalSignal) {
        $classification = "ABNORMAL_WITH_FATAL_OR_EXCEPTION_SIGNAL"
    }
    else {
        $classification = "ABNORMAL_OR_INTERRUPTED_NO_PROCESS_EXIT"
    }

    $tail = @($lines | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Last 12)

    return [pscustomobject]@{
        path = $File.FullName
        last_write_time = $File.LastWriteTime.ToString("o")
        size_bytes = [int64]$File.Length
        classification = $classification
        process_exit = $hasProcessExit
        window_close_begin = $hasWindowCloseBegin
        window_close_complete = $hasWindowCloseComplete
        last_event = $lastEventName
        last_event_time = if ($null -ne $lastEventTime) { $lastEventTime.ToString("o") } else { $null }
        signal_lines = @($signals | Select-Object -Last 8)
        tail = $tail
    }
}

function Get-WindowsCrashEvents {
    if ($SkipWindowsEvents) {
        return @()
    }
    if (-not [string]::IsNullOrWhiteSpace($FixtureRoot)) {
        return @()
    }
    if ($env:OS -ne "Windows_NT") {
        $script:Warnings += "Windows event log query skipped because this is not Windows."
        return @()
    }
    if (-not (Get-Command Get-WinEvent -ErrorAction SilentlyContinue)) {
        $script:Warnings += "Get-WinEvent is unavailable; Windows crash events were not queried."
        return @()
    }

    $providers = @("Application Error", "Windows Error Reporting", "Application Hang", ".NET Runtime")
    $raw = @()

    foreach ($provider in $providers) {
        try {
            $raw += @(Get-WinEvent -FilterHashtable @{
                LogName = "Application"
                ProviderName = $provider
                StartTime = $Since
            } -MaxEvents 250 -ErrorAction Stop)
        }
        catch {
        }
    }

    $matches = @(
        $raw |
            Where-Object {
                $message = [string]$_.Message
                $message -match [regex]::Escape($AppNeedle)
            } |
            Sort-Object TimeCreated -Descending |
            Select-Object -First 60
    )

    $out = @()
    foreach ($event in $matches) {
        $message = [string]$event.Message
        $compact = (($message -split "(\r?\n)+") | Where-Object { $_.Trim() } | Select-Object -First 14) -join " | "
        $out += [pscustomobject]@{
            time = $event.TimeCreated.ToString("o")
            provider = [string]$event.ProviderName
            id = [int]$event.Id
            level = [string]$event.LevelDisplayName
            record_id = [long]$event.RecordId
            message = $compact
        }
    }
    return $out
}

function Find-NearbyWindowsEvent {
    param([object]$RuntimeLog, [object[]]$WindowsEvents)

    if ($WindowsEvents.Count -eq 0) {
        return $null
    }

    $timeText = [string]$RuntimeLog.last_event_time
    if ([string]::IsNullOrWhiteSpace($timeText)) {
        $timeText = [string]$RuntimeLog.last_write_time
    }

    $runtimeTime = [datetime]::MinValue
    if (-not [datetime]::TryParse($timeText, [ref]$runtimeTime)) {
        return $null
    }

    $closest = $null
    $closestSeconds = [double]::PositiveInfinity

    foreach ($event in $WindowsEvents) {
        $eventTime = [datetime]::MinValue
        if (-not [datetime]::TryParse([string]$event.time, [ref]$eventTime)) {
            continue
        }
        $seconds = [math]::Abs(($eventTime - $runtimeTime).TotalSeconds)
        if ($seconds -lt $closestSeconds) {
            $closest = $event
            $closestSeconds = $seconds
        }
    }

    if ($null -eq $closest -or $closestSeconds -gt 600) {
        return $null
    }

    return [pscustomobject]@{
        delta_seconds = [math]::Round($closestSeconds, 1)
        event = $closest
    }
}

$WindowsEvents = @(Get-WindowsCrashEvents)
$InstallResults = @()

foreach ($candidate in @(Get-Candidates)) {
    $root = [string]$candidate.Root
    $appRoot = Join-Path $root ([string]$candidate.AppRootRelative)
    $metadataPath = Join-Path $root ([string]$candidate.MetadataRelative)
    $markerPath = Join-Path $appRoot ([string]$candidate.MarkerRelative)
    $exePath = Join-Path $appRoot $ExeName
    $logsRoot = Join-Path $appRoot "logs"

    $exists = Test-Path -LiteralPath $appRoot -PathType Container
    $metadata = $null
    $metadataSummary = $null

    if ($candidate.MetadataRelative.EndsWith(".json", [StringComparison]::OrdinalIgnoreCase)) {
        $metadata = Read-JsonSafe $metadataPath
        if ($null -ne $metadata) {
            $metadataSummary = [pscustomobject]@{
                artifact_id = Get-ObjectProperty $metadata "artifact_id"
                artifact_commit = Get-ObjectProperty $metadata "artifact_commit"
                run_id = Get-ObjectProperty $metadata "run_id"
                mode = Get-ObjectProperty $metadata "mode"
                status = Get-ObjectProperty $metadata "status"
                app_root = Get-ObjectProperty $metadata "app_root"
                executable = Get-ObjectProperty $metadata "executable"
            }
        }
    }
    else {
        $rawMeta = Read-TextSafe $metadataPath
        if (-not [string]::IsNullOrWhiteSpace($rawMeta)) {
            $metadataSummary = [pscustomobject]@{
                raw = (($rawMeta -split "\r?\n") | Select-Object -First 40) -join [Environment]::NewLine
            }
        }
    }

    $markerValue = Read-TextSafe $markerPath
    if (-not [string]::IsNullOrWhiteSpace($markerValue)) {
        $markerValue = $markerValue.Trim()
    }

    $exeSummary = $null
    $isRunning = $false
    if (Test-Path -LiteralPath $exePath -PathType Leaf) {
        $exe = Get-Item -LiteralPath $exePath
        $isRunning = Test-AppRunning $exePath
        $hash = $null
        try {
            $hash = (Get-FileHash -LiteralPath $exePath -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()
        }
        catch {
            $script:Warnings += "Unable to hash executable: $exePath :: $($_.Exception.Message)"
        }

        $exeSummary = [pscustomobject]@{
            path = $exe.FullName
            sha256 = $hash
            size_bytes = [int64]$exe.Length
            last_write_time = $exe.LastWriteTime.ToString("o")
            file_version = [string]$exe.VersionInfo.FileVersion
            product_version = [string]$exe.VersionInfo.ProductVersion
            running = $isRunning
        }
    }

    $runtimeLogs = @()
    if (Test-Path -LiteralPath $logsRoot -PathType Container) {
        $files = @(
            Get-ChildItem -LiteralPath $logsRoot -File -Filter "runtime-*.log" -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime -Descending |
                Select-Object -First $MaxLogs
        )
        for ($index = 0; $index -lt $files.Count; $index++) {
            $runtimeLogs += Summarize-RuntimeLog -File $files[$index] -IsNewest ($index -eq 0) -AppRunning $isRunning
        }
    }

    $correlations = @()
    foreach ($log in $runtimeLogs) {
        if ($log.classification -eq "NORMAL_PROCESS_EXIT" -or $log.classification -eq "ACTIVE_PROCESS_NO_EXIT_YET") {
            continue
        }
        $nearby = Find-NearbyWindowsEvent -RuntimeLog $log -WindowsEvents $WindowsEvents
        $correlations += [pscustomobject]@{
            runtime_log = $log.path
            classification = $log.classification
            last_event = $log.last_event
            last_event_time = $log.last_event_time
            nearby_windows_event = $nearby
        }
    }

    $InstallResults += [pscustomobject]@{
        name = [string]$candidate.Name
        root = $root
        app_root = $appRoot
        exists = [bool]$exists
        marker_kind = [string]$candidate.MarkerKind
        marker_value = $markerValue
        metadata_path = $metadataPath
        metadata = $metadataSummary
        executable = $exeSummary
        runtime_logs = $runtimeLogs
        abnormal_correlations = $correlations
    }
}

$Result = [pscustomobject]@{
    schema = 1
    collector = "v04-crash-evidence-readonly"
    generated_at = (Get-Date).ToString("o")
    read_only = $true
    search_window_hours = $Hours
    max_runtime_logs_per_install = $MaxLogs
    candidates = $InstallResults
    windows_events = $WindowsEvents
    warnings = $Warnings
    interpretation = @(
        "NORMAL_PROCESS_EXIT means the runtime log contains process_exit.",
        "ACTIVE_PROCESS_NO_EXIT_YET means the matching executable is currently running.",
        "ABNORMAL_WITH_FATAL_OR_EXCEPTION_SIGNAL means process_exit is absent and fatal/exception text is present.",
        "ABNORMAL_OR_INTERRUPTED_NO_PROCESS_EXIT means process_exit is absent but the log alone cannot distinguish crash, forced termination, power loss, or another interruption.",
        "A nearby Windows event is correlated only when its timestamp is within 10 minutes of the runtime log's last event/write time."
    )
}

if ($AsJson) {
    $Result | ConvertTo-Json -Depth 12
    exit 0
}

Write-Host "Face LoRA v0.4 crash evidence collector (READ ONLY)"
Write-Host "Generated : $($Result.generated_at)"
Write-Host "Window    : last $Hours hour(s)"
Write-Host ""

foreach ($install in $InstallResults) {
    Write-Host "=== $($install.name) ==="
    Write-Host "App root : $($install.app_root)"
    Write-Host "Exists   : $($install.exists)"
    if ($install.marker_value) {
        Write-Host "$($install.marker_kind) : $($install.marker_value)"
    }
    if ($null -ne $install.metadata) {
        Write-Host "Metadata : $($install.metadata | ConvertTo-Json -Depth 4 -Compress)"
    }
    if ($null -ne $install.executable) {
        Write-Host "EXE      : SHA256=$($install.executable.sha256) | version=$($install.executable.file_version) | running=$($install.executable.running)"
    }

    if ($install.runtime_logs.Count -eq 0) {
        Write-Host "Logs     : none found"
    }
    else {
        Write-Host "Logs:"
        foreach ($log in $install.runtime_logs) {
            Write-Host "  [$($log.classification)] $($log.last_write_time) | last=$($log.last_event)"
            Write-Host "    $($log.path)"
            if ($log.signal_lines.Count -gt 0) {
                foreach ($signal in $log.signal_lines) {
                    Write-Host "    signal: $signal"
                }
            }
        }
    }

    if ($install.abnormal_correlations.Count -gt 0) {
        Write-Host "Abnormal correlations:"
        foreach ($item in $install.abnormal_correlations) {
            if ($null -ne $item.nearby_windows_event) {
                $event = $item.nearby_windows_event.event
                Write-Host "  $($item.classification) -> $($event.provider) ID $($event.id), delta=$($item.nearby_windows_event.delta_seconds)s"
                Write-Host "    $($event.time) | $($event.message)"
            }
            else {
                Write-Host "  $($item.classification) -> no matching Windows crash event within 10 minutes"
            }
        }
    }
    Write-Host ""
}

Write-Host "=== Matching Windows Application events ==="
if ($WindowsEvents.Count -eq 0) {
    Write-Host "none found / query unavailable"
}
else {
    foreach ($event in $WindowsEvents) {
        Write-Host "[$($event.time)] $($event.provider) ID $($event.id) | $($event.message)"
    }
}

if ($Warnings.Count -gt 0) {
    Write-Host ""
    Write-Host "=== Warnings ==="
    foreach ($warning in $Warnings) {
        Write-Host "- $warning"
    }
}
