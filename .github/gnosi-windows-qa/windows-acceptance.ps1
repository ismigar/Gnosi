#Requires -Version 7.2
[CmdletBinding()]
param(
  [Parameter(Mandatory)][ValidateSet('fresh','upgrade')][string]$Scenario,
  [Parameter(Mandatory)][string]$CandidateInstaller,
  [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$CandidateSha256,
  [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{40}$')][string]$SourceSha,
  [Parameter(Mandatory)][string]$PlaywrightModule,
  [string]$EvidenceDirectory,
  [switch]$UninstallAfterFresh
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($UninstallAfterFresh -and $Scenario -ne 'fresh') {
  throw 'Only the disposable fresh scenario may uninstall at the end.'
}
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    $env:RUNNER_OS -ne 'Windows' -or $env:RUNNER_ARCH -ne 'X64' -or
    [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString() -ne 'X64') {
  throw 'This acceptance controller only runs on an ephemeral native Windows x64 GitHub-hosted runner.'
}
$CandidateInstaller = (Resolve-Path -LiteralPath $CandidateInstaller).Path
if ((Split-Path -Leaf $CandidateInstaller) -ne 'Gnosi-4.0.1-Setup.exe') { throw 'Unexpected candidate installer filename.' }
$PlaywrightModule = (Resolve-Path -LiteralPath $PlaywrightModule).Path
$script:node = (Resolve-Path -LiteralPath $env:GNOSI_QA_NODE).Path
$script:python = (Resolve-Path -LiteralPath $env:GNOSI_QA_PYTHON).Path
if ((& $node -p "process.version + ':' + process.arch") -cne 'v22.22.2:x64') {
  throw 'Acceptance must use the pinned native x64 Node.'
}
& $python -c "import platform,sys; assert sys.version_info[:2] == (3,11) and platform.machine().upper() == 'AMD64', (sys.version, platform.machine())"
if ($LASTEXITCODE -ne 0) { throw 'Acceptance must use the pinned native x64 Python.' }
$script:root = Join-Path "$env:SystemDrive\" ('gnqa-' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $root | Out-Null
if (-not $EvidenceDirectory) { $EvidenceDirectory = Join-Path $env:RUNNER_TEMP "gnosi-$Scenario-evidence" }
$script:ev = [IO.Path]::GetFullPath($EvidenceDirectory)
if (Test-Path -LiteralPath $ev) { throw 'Choose a new evidence directory.' }
New-Item -ItemType Directory -Path $ev | Out-Null
$script:install = Join-Path $root 'app'
$script:fixture = Join-Path $root 'test'
foreach ($name in @('home','roaming','local','tmp','workspace','library\Principal')) {
  New-Item -ItemType Directory -Path (Join-Path $fixture $name) -Force | Out-Null
}
$script:profile = Join-Path $fixture 'profile'
$script:data = Join-Path $fixture 'data'
$script:exe = Join-Path $install 'Gnosi.exe'
$script:backend = Join-Path $install 'resources\python\cervell_backend.exe'
$script:ownedUninstall = $null
$script:baselineDigest = 'e3aed38636551feadc47f8a64b79cb88913631bcc8458f2b7dfbe3c51cbb6fcb'
$script:receipt = [ordered]@{source=$SourceSha; architecture='windows-x64'; scenario=$Scenario; status='failed'; checks=@(); started_at=[DateTimeOffset]::UtcNow.ToString('o')}
function Write-Receipt { $receipt | ConvertTo-Json -Depth 15 | Set-Content -Encoding utf8 -LiteralPath (Join-Path $ev 'windows-acceptance.json') }
function Assert-Digest([string]$File, [string]$Expected) {
  $actual = (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actual -cne $Expected.ToLowerInvariant()) { throw "SHA-256 mismatch: $(Split-Path -Leaf $File)" }
}
function Assert-Pe([string]$File) {
  $stream = [IO.File]::OpenRead($File)
  $reader = [IO.BinaryReader]::new($stream)
  try {
    if ($reader.ReadUInt16() -ne 0x5A4D) { throw "Missing MZ header: $File" }
    $stream.Position = 0x3c
    $offset = $reader.ReadUInt32()
    if ($offset -gt $stream.Length - 6) { throw "Invalid PE offset: $File" }
    $stream.Position = $offset
    if ($reader.ReadUInt32() -ne 0x4550 -or $reader.ReadUInt16() -ne 0x8664) { throw "Expected x64 PE image: $File" }
  } finally { $reader.Dispose() }
}
$script:appGuid = '8e7dd20a-51fd-5516-82df-b6421a0b9ca5'
$script:installKey = "Software\$appGuid"
$script:uninstallKey = "Software\Microsoft\Windows\CurrentVersion\Uninstall\$appGuid"
function Read-Registration(
    [Microsoft.Win32.RegistryHive]$Hive, [Microsoft.Win32.RegistryView]$View, [string]$Path) {
  $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($Hive,$View)
  try {
    $sub = $base.OpenSubKey($Path,$false)
    if ($null -eq $sub) { return $null }
    try {
      return [ordered]@{
        DisplayName = $sub.GetValue('DisplayName')
        DisplayVersion = $sub.GetValue('DisplayVersion')
        UninstallString = $sub.GetValue('UninstallString')
        DisplayIcon = $sub.GetValue('DisplayIcon')
        InstallLocation = $sub.GetValue('InstallLocation')
      }
    } finally { $sub.Dispose() }
  } finally { $base.Dispose() }
}
function Assert-No-Registration([Microsoft.Win32.RegistryHive]$Hive) {
  foreach ($view in @('Registry64','Registry32')) {
    if ($null -ne (Read-Registration $Hive $view $installKey) -or
        $null -ne (Read-Registration $Hive $view $uninstallKey)) {
      throw "Pre-existing or out-of-scope Gnosi $Hive/$view registry entry for $appGuid."
    }
  }
}
function Install-Verified([string]$Installer,[string]$Version,[string]$Sha,[switch]$Upgrade) {
  Assert-Digest $Installer $Sha
  if ($Upgrade) {
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'The verified baseline is not installed at the upgrade target.' }
  } elseif (Test-Path -LiteralPath $install) { throw 'Fresh per-user install target already exists.' }
  if ($install -match '[\s"]') { throw 'NSIS /D requires a short unquoted final path.' }
  $si=[Diagnostics.ProcessStartInfo]::new()
  $si.FileName=$Installer; $si.UseShellExecute=$false; $si.WorkingDirectory=$root
  # NSIS reserves a raw, unquoted /D= as the final command-line argument.
  $si.Arguments="/S /currentuser /D=$install"
  $p=[Diagnostics.Process]::Start($si)
  try {
    if (-not $p.WaitForExit(360000)) { $p.Kill($true); throw 'Per-user NSIS installer timed out.' }
    if ($p.ExitCode -ne 0) { throw "Per-user NSIS installer failed ($($p.ExitCode))." }
  } finally { $p.Dispose() }
  Assert-Pe $exe; Assert-Pe $backend
  $installed=[Diagnostics.FileVersionInfo]::GetVersionInfo($exe).ProductVersion
  if ($installed -notmatch ('^'+[regex]::Escape($Version)+'(?:\.0)?$')) { throw "Installed EXE ProductVersion '$installed' is not $Version." }
  # Exact electron-builder installer ID, derived from UUIDv5(appId), not a
  # product name search. The location is in the separate install key.
  $registered = Read-Registration 'CurrentUser' 'Registry64' $uninstallKey
  $installedAt = Read-Registration 'CurrentUser' 'Registry64' $installKey
  if ($null -eq $registered -or $null -eq $installedAt -or
      $registered.DisplayName -cne "Gnosi $Version" -or $registered.DisplayVersion -cne $Version -or
      [string]::IsNullOrWhiteSpace($installedAt.InstallLocation) -or
      -not [IO.Path]::IsPathFullyQualified($installedAt.InstallLocation) -or
      [IO.Path]::GetFullPath($installedAt.InstallLocation).TrimEnd('\') -ne $install) {
    throw 'The verified HKCU installation/uninstall keys or their exact version/location are missing.'
  }
  $uninstallMatch = [regex]::Match([string]$registered.UninstallString,'^"([^"]+)"\s+/currentuser$')
  $iconMatch = [regex]::Match([string]$registered.DisplayIcon,'^(?:"([^"]+)"|([^",]+)),0$')
  if (-not $uninstallMatch.Success -or -not $iconMatch.Success) {
    throw 'The verified NSIS registration has an unexpected uninstall or icon field.'
  }
  $uninstallValue = $uninstallMatch.Groups[1].Value
  $iconValue = if ($iconMatch.Groups[1].Success) { $iconMatch.Groups[1].Value } else { $iconMatch.Groups[2].Value }
  if (-not [IO.Path]::IsPathFullyQualified($uninstallValue) -or -not [IO.Path]::IsPathFullyQualified($iconValue)) {
    throw 'The verified NSIS registration must contain absolute paths.'
  }
  $uninstaller = [IO.Path]::GetFullPath($uninstallValue)
  if ([IO.Path]::GetDirectoryName($uninstaller) -ne $install -or
      -not (Test-Path -LiteralPath $uninstaller -PathType Leaf) -or
      [IO.Path]::GetFullPath($iconValue) -ne $exe) {
    throw 'The NSIS registration does not reference the owned executable and uninstaller.'
  }
  Assert-No-Registration 'LocalMachine'
  if ((Get-Item -LiteralPath $install).Attributes -band [IO.FileAttributes]::ReparsePoint -or
      (Get-Item -LiteralPath $uninstaller).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Unexpected reparse point in owned NSIS executable or installation.'
  }
  $script:ownedUninstall = [ordered]@{ exe = $uninstaller; command = [string]$registered.UninstallString; sha = (Get-FileHash -LiteralPath $uninstaller -Algorithm SHA256).Hash }
  $receipt.checks += [ordered]@{phase='nsis-installed'; version=$Version; sha256=$Sha.ToLowerInvariant(); exe_x64=$true; backend_x64=$true; hkcu_only=$true; inplace=[bool]$Upgrade}
  Write-Receipt
}

function Uninstall-OwnedFresh {
  if ($Scenario -ne 'fresh' -or $null -eq $ownedUninstall) { throw 'No verified owned fresh install to remove.' }
  $reg = Read-Registration 'CurrentUser' 'Registry64' $uninstallKey
  $loc = Read-Registration 'CurrentUser' 'Registry64' $installKey
  if ($null -eq $reg -or $null -eq $loc -or $reg.DisplayVersion -cne '4.0.1' -or
      $reg.UninstallString -cne $ownedUninstall.command -or
      [string]::IsNullOrWhiteSpace($loc.InstallLocation) -or
      -not [IO.Path]::IsPathFullyQualified($loc.InstallLocation) -or
      [IO.Path]::GetFullPath($loc.InstallLocation).TrimEnd('\') -ne $install -or
      [IO.Path]::GetDirectoryName($ownedUninstall.exe) -ne $install) {
    throw 'The owned fresh install registration changed; will not run an uninstaller.'
  }
  Assert-No-Registration 'LocalMachine'
  if ((Get-Item -LiteralPath $install).Attributes -band [IO.FileAttributes]::ReparsePoint -or
      (Get-Item -LiteralPath $ownedUninstall.exe).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'The owned uninstaller path now has a reparse point.'
  }
  Assert-Digest $ownedUninstall.exe $ownedUninstall.sha
  $si=[Diagnostics.ProcessStartInfo]::new()
  $si.FileName=$ownedUninstall.exe; $si.UseShellExecute=$false; $si.WorkingDirectory=$root
  # The exact validated registered executable and scope, with NSIS silent mode.
  # Never request app-data deletion or force-remove a leftover directory.
  $si.ArgumentList.Add('/currentuser')
  $si.ArgumentList.Add('/S')
  $p=[Diagnostics.Process]::Start($si)
  try {
    if (-not $p.WaitForExit(180000)) { $p.Kill($true); throw 'Owned fresh NSIS uninstaller timed out.' }
    if ($p.ExitCode -ne 0) { throw "Owned fresh NSIS uninstaller failed ($($p.ExitCode))." }
  } finally { $p.Dispose() }
  # The stock NSIS stub may spawn a temporary worker and exit before cleanup.
  $until=[DateTimeOffset]::UtcNow.AddSeconds(150)
  while ([DateTimeOffset]::UtcNow -lt $until) {
    $oldKey = Read-Registration 'CurrentUser' 'Registry64' $installKey
    $oldUninstall = Read-Registration 'CurrentUser' 'Registry64' $uninstallKey
    if ($null -eq $oldKey -and $null -eq $oldUninstall -and -not (Test-Path -LiteralPath $install)) { break }
    Start-Sleep -Milliseconds 500
  }
  Assert-No-Registration 'CurrentUser'
  Assert-No-Registration 'LocalMachine'
  if ((Test-Path -LiteralPath $exe) -or (Test-Path -LiteralPath $install)) {
    throw 'NSIS left the owned registered path or executable behind; do not begin the upgrade scenario.'
  }
  if (-not (Test-Path -LiteralPath $data -PathType Container) -or -not (Test-Path -LiteralPath $profile -PathType Container)) {
    throw 'Uninstall unexpectedly removed one of the separate synthetic test roots.'
  }
  Assert-Digest $CandidateInstaller $CandidateSha256
  $receipt.checks += [ordered]@{ phase='fresh-nsis-uninstalled'; owned_path_absent=$true; registrations_absent=$true; isolated_data_retained=$true }
  Write-Receipt
}

function Start-TestApp([string]$Label,[string]$Mode) {
  $si=[Diagnostics.ProcessStartInfo]::new()
  $si.FileName=$exe; $si.UseShellExecute=$false; $si.WorkingDirectory=(Join-Path $fixture 'workspace')
  $si.RedirectStandardOutput=$true; $si.RedirectStandardError=$true
  $si.Environment.Clear()
  foreach ($key in @('SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','PATH','PATHEXT','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE','OS','USERNAME')) {
    $v=[Environment]::GetEnvironmentVariable($key); if ($v) { $si.Environment[$key]=$v }
  }
  $si.Environment['HOME']=(Join-Path $fixture 'home')
  $si.Environment['USERPROFILE']=$si.Environment['HOME']
  $si.Environment['APPDATA']=(Join-Path $fixture 'roaming')
  $si.Environment['LOCALAPPDATA']=(Join-Path $fixture 'local')
  $si.Environment['TEMP']=(Join-Path $fixture 'tmp')
  $si.Environment['TMP']=$si.Environment['TEMP']
  $si.Environment['GNOSI_DATA_DIR']=$data
  $si.Environment['GNOSI_FILES_PROVIDER']='local'
  $si.Environment['GNOSI_DISABLE_SCHEDULER']='1'
  $si.Environment['DIGITAL_BRAIN_VAULT_PATH']=(Join-Path $fixture 'library\Principal')
  $si.Environment['GNOSI_VAULTS_ROOT']=(Join-Path $fixture 'library')
  $si.Environment['GNOSI_DESKTOP_VAULT_DISCOVERY']='1'
  $si.Environment['HF_HUB_OFFLINE']='1'
  $si.Environment['TRANSFORMERS_OFFLINE']='1'
  foreach ($arg in @("--user-data-dir=$profile",'--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--lang=en-US')) {
    $si.ArgumentList.Add($arg)
  }
  $portFile=Join-Path $profile 'DevToolsActivePort'
  if (Test-Path -LiteralPath $portFile -PathType Leaf) { Remove-Item -LiteralPath $portFile }
  $app=[Diagnostics.Process]::Start($si)
  $stdout=$app.StandardOutput.ReadToEndAsync()
  $stderr=$app.StandardError.ReadToEndAsync()
  try {
    $end=[DateTimeOffset]::UtcNow.AddSeconds(150)
    $ws=$null
    while ([DateTimeOffset]::UtcNow -lt $end -and -not $app.HasExited) {
      if (Test-Path -LiteralPath $portFile -PathType Leaf) {
        try {
          $parts=@(Get-Content -LiteralPath $portFile)
          if ($parts.Count -eq 2 -and $parts[0] -match '^\d{1,5}$' -and $parts[1] -match '^/devtools/browser/[A-Za-z0-9-]+$') {
            $port=[int]$parts[0]
            $bindings=@(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
            if ($bindings.Count -gt 0) {
              foreach ($binding in $bindings) {
                if ($binding.OwningProcess -ne $app.Id -or $binding.LocalAddress -notin @('127.0.0.1','::1')) { throw 'DevTools listener is not owned and loopback-only.' }
              }
              $ws='ws://127.0.0.1:{0}{1}' -f $port,$parts[1]
              break
            }
          }
        } catch [IO.IOException] {}
      }
      Start-Sleep -Milliseconds 250
    }
    if (-not $ws) { throw 'No loopback Chromium DevTools endpoint from the owned installed app.' }
    $outBase=Join-Path $ev $Label
    & $node (Join-Path $PSScriptRoot 'windows-acceptance-ui.cjs') $ws $Scenario $Mode (Join-Path $fixture 'library') $outBase $PlaywrightModule
    if ($LASTEXITCODE -ne 0) { throw "Installed GUI note test failed: $Label" }
    if (-not $app.WaitForExit(30000) -or $app.ExitCode -ne 0) { throw 'The installed app did not quit cleanly.' }
    & $python -B (Join-Path $PSScriptRoot 'windows-acceptance-sqlite.py') $fixture (Join-Path $ev "$Label-sqlite.json")
    if ($LASTEXITCODE -ne 0) { throw 'SQLite integrity check failed after close.' }
    $receipt.checks += [ordered]@{ phase=$Label; renderer=(Get-Content -Raw -LiteralPath "$outBase.json" | ConvertFrom-Json); sqlite=(Get-Content -Raw -LiteralPath (Join-Path $ev "$Label-sqlite.json") | ConvertFrom-Json) }
    Write-Receipt
  } finally {
    try {
      if (-not $app.HasExited) { $app.Kill($true); $null=$app.WaitForExit(10000) }
      if ($stdout.Wait(5000)) { $stdout.Result -replace 'ws://127\.0\.0\.1:\d+/devtools/browser/[A-Za-z0-9-]+','[owned loopback debugger]' | Set-Content -Encoding utf8 -LiteralPath (Join-Path $ev "$Label-stdout.log") }
      if ($stderr.Wait(5000)) { $stderr.Result -replace 'ws://127\.0\.0\.1:\d+/devtools/browser/[A-Za-z0-9-]+','[owned loopback debugger]' | Set-Content -Encoding utf8 -LiteralPath (Join-Path $ev "$Label-stderr.log") }
    } catch { Write-Warning "Owned process cleanup/log retention: $($_.Exception.Message)" }
    finally { $app.Dispose() }
  }
}
Write-Receipt
try {
  Assert-Digest $CandidateInstaller $CandidateSha256
  Assert-No-Registration 'CurrentUser'
  Assert-No-Registration 'LocalMachine'
  if ($Scenario -eq 'upgrade') {
    $baseline=Join-Path $root 'Gnosi-3.2.0-Setup.exe'
    Invoke-WebRequest -Uri 'https://github.com/ismigar/Gnosi/releases/download/v3.2.0/Gnosi-3.2.0-Setup.exe' -OutFile $baseline -TimeoutSec 300
    Install-Verified $baseline '3.2.0' $baselineDigest
    Start-TestApp 'upgrade-320-create' 'create'
    # Installer and app state are intentionally separate; apply a real NSIS replacement into same directory.
    $previous=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
    Install-Verified $CandidateInstaller '4.0.1' $CandidateSha256 -Upgrade
    if ($previous -ceq (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash) { throw 'Upgrade did not replace the executable.' }
    Start-TestApp 'upgrade-401-edit' 'edit'
    Start-TestApp 'upgrade-401-reopen' 'reopen'
  } else {
    Install-Verified $CandidateInstaller '4.0.1' $CandidateSha256
    Start-TestApp 'fresh-401-create' 'create'
    Start-TestApp 'fresh-401-reopen' 'reopen'
    if ($UninstallAfterFresh) { Uninstall-OwnedFresh }
  }
  $receipt.status='passed'
} catch {
  $receipt.error=$_.Exception.Message
  throw
} finally {
  $receipt.finished_at=[DateTimeOffset]::UtcNow.ToString('o')
  Write-Receipt
}
