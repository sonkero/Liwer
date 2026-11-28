$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$source = Join-Path $dir 'launcher.cs'
$output = Join-Path $dir 'LyricsEverywhere.exe'

$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) {
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
}
if (-not (Test-Path $csc)) {
    throw 'C# compiler not found on this machine.'
}

$icon = Join-Path $dir 'assets\logo.ico'
$iconArg = @()
if (Test-Path $icon) { $iconArg = @("/win32icon:$icon") }
& $csc /nologo /target:winexe /out:"$output" @iconArg /r:System.Windows.Forms.dll "$source"
if ($LASTEXITCODE -ne 0) {
    throw "Compile failed with exit code $LASTEXITCODE"
}

Write-Host "Built: $output"
