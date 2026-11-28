# Reads the Windows media session (SMTC) for Metrolist, Spotify and YouTube only.
# Prints JSON lines every 200 ms with the currently playing track info
# (Word Drop needs finer position steps than the old 500 ms cadence).
# Used by lyrics-everywhere overlay.
param([string]$Match = '')

$ErrorActionPreference = 'Stop'

# Only these sources get lyrics. Anything else (Netflix, VLC, Disney+, ...) is
# ignored, so the overlay stays idle instead of showing a movie title.
#   Metrolist / Spotify : matched on the session's app id
#   YouTube             : plays inside a browser, so its app id is the browser's
# Regexes are case-insensitive (-match). Add a name here to allow another app.
$AllowMusicApps = 'Metrolist|Spotify'
$AllowBrowsers  = 'chrome|msedge|firefox|brave|opera|vivaldi|YouTube'
$BlockApps      = 'Netflix'
# A browser session only counts when it reports an artist/channel (YouTube and
# YouTube Music always do). This weeds out streaming sites in the same browser.
$RequireArtistForBrowsers = $true
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    })[0]
    function Await($op, $type) {
        $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
        if (-not $task.Wait(5000)) { throw 'timed out' }
        $task.Result
    }
    [void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
    $mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
    $mgr = Await ($mgrType::RequestAsync()) $mgrType
} catch {
    Write-Output '{"error":true}'
    exit 0
}

$propsType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties]

$lastTrack = ''
# We keep our own wall-clock position estimate. SMTC's LastUpdatedTime is
# unreliable (some apps never set it, others freeze it), so extrapolating from
# it made the lyric index freeze on one line for the whole song.
$lastRawPos = -1.0
$estPos = 0.0
$estAt = [DateTimeOffset]::UtcNow

while ($true) {
    $line = '{"playing":false}'
    try {
        $sessions = @($mgr.GetSessions())

        # Pick a session that is ACTUALLY PLAYING first. Picking Metrolist or
        # Spotify purely by app name used to pin a stale paused session forever
        # and hide whatever the user was really listening to.
        $playingItems = @()
        $idleItems = @()
        foreach ($sess in $sessions) {
            try {
                $status = $sess.GetPlaybackInfo().PlaybackStatus.ToString()
                $appId = [string]$sess.SourceAppUserModelId
                if ($appId -match $BlockApps) { continue }
                if ($appId -notmatch $AllowMusicApps -and $appId -notmatch $AllowBrowsers) { continue }
                $item = [pscustomobject]@{
                    Session = $sess
                    App     = $appId
                    Status  = $status
                }
                if ($status -eq 'Playing') { $playingItems += $item } else { $idleItems += $item }
            } catch {}
        }
        # Inside each group: Metrolist > Spotify > anything else.
        function Pick-Session($pool) {
            $hit = $pool | Where-Object { $_.App -match 'Metrolist' } | Select-Object -First 1
            if (-not $hit) {
                $hit = $pool | Where-Object { $_.App -match 'Spotify' } | Select-Object -First 1
            }
            if (-not $hit -and $pool.Count -gt 0) { $hit = $pool[0] }
            return $hit
        }
        $pick = Pick-Session $playingItems
        if (-not $pick) { $pick = Pick-Session $idleItems }

        $s = $null
        $app = 'unknown'
        if ($pick) {
            $s = $pick.Session
            $app = $pick.App
        }

        if ($s) {
            $props = Await ($s.TryGetMediaPropertiesAsync()) $propsType
            if ($RequireArtistForBrowsers -and $app -match $AllowBrowsers -and
                $app -notmatch $AllowMusicApps -and
                [string]::IsNullOrWhiteSpace([string]$props.Artist)) {
                throw 'browser session without artist: not YouTube'  # caught below -> idle
            }
            $tl = $s.GetTimelineProperties()
            $pbi = $s.GetPlaybackInfo()
            $playing = $pbi.PlaybackStatus.ToString() -eq 'Playing'
            $now = [DateTimeOffset]::UtcNow

            $track = [string]$props.Title + '|' + [string]$props.Artist
            $rawPos = [double]$tl.Position.TotalMilliseconds
            $endMs = [double]$tl.EndTime.TotalMilliseconds
            $newTrack = ($track -ne $lastTrack)

            if ($newTrack -or $lastRawPos -lt 0) {
                # First sighting of a track: trust the reported position.
                $estPos = $rawPos
                $estAt = $now
            } else {
                $delta = $rawPos - $lastRawPos
                if ($delta -lt -1500 -or $delta -gt 1500) {
                    # Real seek: snap to the new reported position.
                    $estPos = $rawPos
                    $estAt = $now
                } elseif ($playing) {
                    # Normal playback: advance our own estimate by wall time.
                    $estPos = $estPos + ($now - $estAt).TotalMilliseconds
                    # Correct BOTH ways: SMTC may publish a fresher value ahead
                    # of us, or catch up from a frozen position with a value
                    # behind us. Only snap down when raw actually advanced, so
                    # a permanently frozen SMTC never freezes the lyrics again.
                    if ($rawPos -gt $estPos + 100) {
                        $estPos = $rawPos
                    } elseif ($delta -gt 0 -and $estPos - $rawPos -gt 1500) {
                        $estPos = $rawPos
                    }
                    $estAt = $now
                } else {
                    # Paused: position must not creep forward.
                    $estPos = $rawPos
                    $estAt = $now
                }
            }
            # Never let the estimate run past the end of the track; that pinned
            # the last lyric line forever when SMTC's position stalled.
            if ($endMs -gt 0 -and $estPos -gt $endMs) {
                $estPos = $endMs
            }
            $lastRawPos = $rawPos
            $lastTrack = $track
            $pos = $estPos

            $o = [ordered]@{
                'app'        = $app
                'playing'    = $playing
                'title'      = [string]$props.Title
                'artist'     = [string]$props.Artist
                'album'      = [string]$props.AlbumTitle
                'positionMs' = [int64]$pos
                'durationMs' = [int64]$tl.EndTime.TotalMilliseconds
            }
            $line = ($o | ConvertTo-Json -Compress)
        }
    } catch {}

    [Console]::Out.WriteLine($line)
    [Console]::Out.Flush()
    Start-Sleep -Milliseconds 200
}
