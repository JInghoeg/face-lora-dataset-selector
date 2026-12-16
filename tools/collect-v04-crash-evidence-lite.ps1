#Requires -Version 5.1
<#
Fast, bounded, read-only triage for v0.4 Windows Portable crash evidence.

Safety properties:
- scans only the three known QA roots;
- never hashes executables;
- never queries WMI/CIM;
- never reads an entire runtime log;
- reads at most the last 200 lines from at most MaxLogs logs per install;
- never queries Windows Event Log;
- writes nothing and launches nothing.
#>
[CmdletBinding()]
param(
    [ValidateRange(1, 20)]
    [int]$MaxLogs = 6,

    [switch]$AsJson
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Candidates = @(
    [pscustomobject]@{
        name = "Unified QA"
        root = "G:\FaceLoRA-v04-Unified-QA"
        app_root = "G:\FaceLoRA-v04-Unified-QA\app"
        metadata = "G:\FaceLoRA-v04-Unified-QA\QA_REPORT.json"
        marker = "G:\FaceLoRA-v04-Unified-QA\app\.unified-qa-artifact-id"
    },
    [pscustomobject]@{
        name = "Luna Composite QA"
        root = "G:\FaceLoRA-Luna-v04-QA"
        app_root = "G:\FaceLoRA-Luna-v04-QA\app"
        metadata = "G:\FaceLoRA-Luna-v04-QA\QA_INFO.json"
        marker = "G:\FaceLoRA-Luna-v04-QA\app\.luna-artifact-id"
    },
    [pscustomobject]@{
        name = "Canonical QA runtime"
        root = "G:\FaceLoRA-QA"
        app_root = "G:\FaceLoRA-QA\runtime\Face-LoRA-Dataset-Selector"
        metadata = "G:\FaceLoRA-QA\current\QA_INFO.txt"
        marker = "G:\FaceLoRA-QA\runtime\Face-LoRA-Dataset-Selector\qa-runtime-fingerprint.txt"
    }
)

function Read-SmallText {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $null
    }
    $file = Get-Item -LiteralPath $Path
    if ($file.Length -gt 1048576) {
        return "[skipped: metadata file exceeds 1 MiB]"
    }
    return Get-Content -LiteralPath $Path -Raw -ErrorAction Stop
}

function Read-Metadata {
    param([string]$Path)
    $raw = Read-SmallText $Path
    if ([string]::IsNullOrWhiteSpace($raw)) {
        return $null
    }
    if ($Path.EndsWith(".json", [StringComparison]::OrdinalIgnoreCase)) {
        try {
            return $raw | ConvertFrom-Json -ErrorAction Stop
        }
        catch {
            return [pscustomobject]@{ raw = $raw; parse_error = $_.Exception.Message }
        }
    }
    return [pscustomobject]@{ raw = $raw }
}

function Summarize-LogTail {
    param([IO.FileInfo]$File)

    $lines = @(Get-Content -LiteralPath $File.FullName -Tail 200 -ErrorAction Stop)
    $nonBlank = @($lines | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    $events = @()
    $signals = @()
    $signalPattern = "(?i)(Fatal Python error|Windows fatal exception|unhandled exception|thread exception|Traceback|Access violation|0xC0000005|segmentation fault|UnicodeDecodeError|MLOperatorAuthorImpl|E_INVALIDARG)"

    foreach ($line in $nonBlank) {
        if ($line -match $signalPattern) {
            $signals += $line.Trim()
        }
        try {
            $event = $line | ConvertFrom-Json -ErrorAction Stop
            if ($null -ne $event.PSObject.Properties["event"]) {
                $events += $event
            }
        }
        catch {
        }
    }

    $eventNames = @($events | ForEach-Object { [string]$_.event })
    $lastEvent = if ($events.Count -gt 0) { [string]$events[-1].event } else { "" }
    $lastEventTime = if ($events.Count -gt 0 -and $null -ne $events[-1].PSObject.Properties["time"]) { [string]$events[-1].time } else { $null }

    $classification = if ($eventNames -contains "process_exit") {
        "NORMAL_PROCESS_EXIT"
    }
    elseif ($signals.Count -gt 0) {
        "ABNORMAL_WITH_FATAL_OR_EXCEPTION_SIGNAL"
    }
    else {
        "NO_PROCESS_EXIT_IN_LAST_200_LINES"
    }

    [pscustomobject]@{
        path = $File.FullName
        size_bytes = [int64]$File.Length
        last_write_time = $File.LastWriteTime.ToString("o")
        classification = $classification
        last_event = $lastEvent
        last_event_time = $lastEventTime
        signal_lines = @($signals | Select-Object -Last 6)
        tail = @($nonBlank | Select-Object -Last 12)
    }
}

$results = @()

foreach ($candidate in $Candidates) {
    $metadata = Read-Metadata $candidate.metadata
    $marker = Read-SmallText $candidate.marker
    if (-not [string]::IsNullOrWhiteSpace([string]$marker)) {
        $marker = ([string]$marker).Trim()
    }

    $logs = @()
    $logsRoot = Join-Path $candidate.app_root "logs"
    if (Test-Path -LiteralPath $logsRoot -PathType Container) {
        $files = @(
            Get-ChildItem -LiteralPath $logsRoot -File -Filter "runtime-*.log" -ErrorAction Stop |
                Sort-Object LastWriteTime -Descending |
                Select-Object -First $MaxLogs
        )
        foreach ($file in $files) {
            $logs += Summarize-LogTail $file
        }
    }

    $results += [pscustomobject]@{
        name = $candidate.name
        root = $candidate.root
        app_root = $candidate.app_root
        exists = (Test-Path -LiteralPath $candidate.app_root -PathType Container)
        metadata_path = $candidate.metadata
        metadata = $metadata
        marker = $marker
        logs = $logs
    }
}

$result = [pscustomobject]@{
    schema = 1
    collector = "v04-crash-evidence-lite"
    generated_at = (Get-Date).ToString("o")
    read_only = $true
    bounded = $true
    max_logs_per_install = $MaxLogs
    max_tail_lines_per_log = 200
    candidates = $results
    note = "This lite collector intentionally skips EXE hashing, WMI/CIM process queries, full-log reads and Windows Event Log. It is only the first-stage bounded triage."
}

if ($AsJson) {
    $result | ConvertTo-Json -Depth 10
}
else {
    $result
}
