# Installs Colosseum PC Access (Pokemon Colosseum GOD Access) for the PC ports of Pokemon Colosseum and Pokemon XD.
# Run "Install Colosseum GOD Access.bat", which runs this. It can be run again at any time.
param([string]$Target = '', [switch]$NoAutoStart)
$ErrorActionPreference = 'Continue'
$Title = 'Colosseum PC Access'
$Src = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Dest = Join-Path ([Environment]::GetFolderPath('MyDocuments')) $Title
if ($Target) { $Dest = $Target }
$StartupDir = [Environment]::GetFolderPath('Startup')
$Vbs = Join-Path $StartupDir "$Title (auto start).vbs"

function Say($text) { Write-Host $text }
function Ask($question) {
    $answer = Read-Host "$question Type Y or N, then press Enter. Just Enter means yes"
    return ($answer -eq '' -or $answer -match '^[Yy]')
}

Say "Installing $Title, the screen reader mod for Pokemon Colosseum and Pokemon XD on PC."
Say ''

# 1. The game: the Colosseum Launcher sets up the PC port.
if (-not (Test-Path (Join-Path $env:APPDATA 'colosseum-launcher'))) {
    Say 'Note: the Colosseum Launcher was not found. The mod needs the PC port of Pokemon Colosseum or Pokemon XD that the launcher sets up. You can still install the mod now and set the game up afterwards.'
    Say ''
}

# 2. Python 3.
function Find-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $exe = & py -3 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path $exe.Trim())) { return $exe.Trim() }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        $exe = & python -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path $exe.Trim())) { return $exe.Trim() }
    }
    foreach ($pattern in @("$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe",
                           "$env:LOCALAPPDATA\Python\pythoncore-3*\python.exe",
                           "$env:ProgramFiles\Python3*\python.exe")) {
        $found = Get-ChildItem $pattern -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return $found.FullName }
    }
    return $null
}
$Python = Find-Python
if (-not $Python) {
    Say 'Python 3 is needed and was not found.'
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask 'Install Python 3 now?')) {
        Say 'Installing Python 3. This can take a few minutes.'
        winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements
        $Python = Find-Python
    }
    if (-not $Python) {
        Say 'Please install Python 3 from python.org, then run this installer again.'
        exit 1
    }
}
Say "Using Python at $Python"
$PythonW = Join-Path (Split-Path $Python) 'pythonw.exe'
if (-not (Test-Path $PythonW)) { $PythonW = $Python }
Say 'Checking the Python parts the mod uses.'
& $Python -c "import win32com.client" 2>$null
if ($LASTEXITCODE -ne 0) { & $Python -m pip install --user --quiet pywin32 }

# 3. The mod's files, into Documents\Colosseum PC Access.
if ($Src.TrimEnd('\') -ieq $Dest.TrimEnd('\')) {
    Say "The mod is already in $Dest."
} else {
    Say "Copying the mod to $Dest."
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $keep = @('learned_names.json', 'learned_things.json')
    $mine = @('settings.json', 'dna_samples.json', 'companions.json', 'locked_doors.json', '*.log', '*.pid', 'update_note.txt', 'update_check.txt', 'Upload to GitHub.bat')
    robocopy $Src $Dest /E /NFL /NDL /NJH /NJS /NP /XD __pycache__ dev captures work /XF $keep $mine | Out-Null
    if ($LASTEXITCODE -ge 8) { Say 'Copying failed.'; exit 1 }
    foreach ($name in $keep) {
        $from = Join-Path $Src $name
        $to = Join-Path $Dest $name
        if (-not (Test-Path $from)) { continue }
        if (Test-Path $to) {
            Push-Location $Dest
            & $Python -m coloaccess.updater merge $from $to
            Pop-Location
        } else {
            Copy-Item $from $to
        }
    }
}

# 4. Start the mod by itself whenever the game runs.
if ((-not $NoAutoStart) -and (Ask 'Start the mod by itself whenever you play Pokemon Colosseum or Pokemon XD?')) {
    $auto = Join-Path $Dest 'coloaccess_auto.pyw'
    $lines = @(
        "' Starts Colosseum PC Access's helper with Windows: it runs the mod whenever Pokemon Colosseum or Pokemon XD runs."
        "' Delete this file to stop it."
        'Set sh = CreateObject("WScript.Shell")'
        ('sh.CurrentDirectory = "{0}"' -f $Dest)
        ('sh.Run """{0}"" ""{1}""", 0, False' -f $PythonW, $auto)
    )
    Set-Content -Path $Vbs -Value $lines -Encoding ASCII
    Start-Process -FilePath 'wscript.exe' -ArgumentList ('"{0}"' -f $Vbs)
    Say 'Done: the mod now starts by itself with the game, and checks for updates each time.'
} else {
    if ((-not $NoAutoStart) -and (Test-Path $Vbs)) { Remove-Item $Vbs }
    Say ('Then run "Start Colosseum PC Access.bat" in {0} each time you play Colosseum, or "Start XD PC Access.bat" in its xd folder for XD. They check for updates too.' -f $Dest)
}

# 5. The latest version from GitHub.
Say 'Checking for a newer version.'
Push-Location $Dest
& $Python -m coloaccess.updater
Pop-Location

Say ''
Say "$Title is installed in $Dest. README.txt there explains everything."
Say 'Start Pokemon Colosseum or Pokemon XD from the Colosseum Launcher. The mod says "Colosseum PC Access ready" or "XD PC Access ready" when the game has started.'
