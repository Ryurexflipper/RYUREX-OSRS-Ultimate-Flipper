<#
.SYNOPSIS
    Builds dist\RyurexFlipperJava\RyurexFlipperJava.exe, with its own Java runtime inside.
    Needs a JDK 17 or newer (jpackage). Pass its folder with -Jdk when it is somewhere else.
    -Quick compiles and runs the tests only.
#>
param(
    [string]$Jdk = "$env:ProgramFiles\Java\jdk-23",
    [switch]$Quick
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$libs = @(
    @{ File = "flatlaf-3.8.jar"; Url = "https://repo1.maven.org/maven2/com/formdev/flatlaf/3.8/flatlaf-3.8.jar"; Sha256 = "8d8489dee6b9512a669be7670fd2d010f6a7dcfb23b622329ce3c61f8529e76b" },
    @{ File = "gson-2.15.0.jar"; Url = "https://repo1.maven.org/maven2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar"; Sha256 = "96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d" }
)
# More pinned libraries, one per line: file name, address and SHA-256.
if (Test-Path lib-extra.txt) {
    foreach ($line in Get-Content lib-extra.txt) {
        if ($line.Trim() -eq "" -or $line.Trim().StartsWith("#")) { continue }
        $parts = $line.Trim() -split '[\s,;|]+'
        $url = @($parts | Where-Object { $_ -like "https://*" })
        $sha = @($parts | Where-Object { $_ -match '^[0-9a-fA-F]{64}$' })
        $file = @($parts | Where-Object { $_ -like "*.jar" -and $_ -notlike "*://*" })
        if ($url.Count -ne 1 -or $sha.Count -ne 1 -or $file.Count -ne 1) { throw "lib-extra.txt, cannot read: $line" }
        $libs += @{ File = $file[0]; Url = $url[0]; Sha256 = $sha[0] }
    }
}
New-Item -ItemType Directory -Force lib | Out-Null
foreach ($lib in $libs) {
    $path = Join-Path lib $lib.File
    if (-not (Test-Path $path)) { Invoke-WebRequest $lib.Url -OutFile $path -UseBasicParsing }
    if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $lib.Sha256) { throw "$($lib.File): checksum does not match" }
}

function Invoke-Tool([string]$Name, [string[]]$Arguments) {
    & (Join-Path $Jdk "bin\$Name.exe") @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Name failed" }
}

foreach ($dir in "build\classes", "build\test", "build\app") { if (Test-Path $dir) { Remove-Item $dir -Recurse -Force } }
New-Item -ItemType Directory -Force build\classes, build\test, build\app | Out-Null
# Only the listed libraries: a stray jar in lib must not end up in the program.
$jars = ($libs | ForEach-Object { "lib\" + $_.File }) -join ";"

$sources = @(Get-ChildItem src -Recurse -Filter *.java | ForEach-Object FullName)
Invoke-Tool javac (@("--release", "17", "-encoding", "UTF-8", "-Xlint:all,-serial,-this-escape,-classfile", "-cp", $jars, "-d", "build\classes") + $sources)
Copy-Item resources\* build\classes -Recurse -Force

$tests = @(Get-ChildItem test -Recurse -Filter *.java)
$mains = @($tests | Where-Object { $_.BaseName -like "*Tests" })
if ($mains.Count -eq 0) { throw "No tests found in test" }
Invoke-Tool javac (@("--release", "17", "-encoding", "UTF-8", "-cp", "build\classes;$jars", "-d", "build\test") + @($tests | ForEach-Object FullName))
# Each test is a program of its own. Those of core run side by side; those of ui measure speed and run alone afterwards.
$running = @()
$failed = @()
function Complete-Test($Run) {
    $Run.Process.WaitForExit()
    Write-Host "Running $($Run.Class)"
    Get-Content $Run.Out, $Run.Err | Write-Host
    if ($Run.Process.ExitCode -ne 0) { $Run.Class }
}
foreach ($test in @($mains | Sort-Object { $_.Directory.Name -eq "ui" })) {
    $package = Select-String -LiteralPath $test.FullName -Pattern '^\s*package\s+([\w.]+)\s*;' | Select-Object -First 1
    $class = if ($package) { $package.Matches[0].Groups[1].Value + "." + $test.BaseName } else { $test.BaseName }
    $most = if ($test.Directory.Name -eq "ui") { 1 } else { 6 }
    while ($running.Count -ge $most) {
        $failed += @(Complete-Test $running[0])
        $running = @($running | Select-Object -Skip 1)
    }
    $out = "build\test\$($test.BaseName).out"
    $err = "build\test\$($test.BaseName).err"
    $process = Start-Process (Join-Path $Jdk "bin\java.exe") -ArgumentList "-cp", "`"build\test;build\classes;$jars`"", $class `
        -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
    [void]$process.Handle  # without this the exit code is lost
    $running += @{ Process = $process; Class = $class; Out = $out; Err = $err }
}
foreach ($run in $running) { $failed += @(Complete-Test $run) }
if ($failed.Count -gt 0) { throw "Tests failed: $($failed -join ', ')" }
if ($Quick) {
    Write-Host "Compiled and tested. No exe built (-Quick)."
    return
}

if (Test-Path dist) { Remove-Item dist -Recurse -Force }
Invoke-Tool jar @("--create", "--file", "build\app\flipper.jar", "-C", "build\classes", ".")
foreach ($lib in $libs) { Copy-Item (Join-Path lib $lib.File) build\app }

# The exe keeps its settings in this folder. The path goes through an argument file, quoted twice, so that
# spaces survive: once for reading the file and once for jpackage splitting the Java options.
$home_ = $PSScriptRoot.Replace("\", "/")
$options = Join-Path $PSScriptRoot "build\jpackage-options.txt"
[IO.File]::WriteAllText($options, "--java-options `"\`"-Dryurex.home=$home_\`"`"`r`n", (New-Object Text.UTF8Encoding($false)))

Invoke-Tool jpackage @("--type", "app-image", "--name", "RyurexFlipperJava", "--app-version", "0.3.0",
    "--input", "build\app", "--main-jar", "flipper.jar", "--main-class", "bond.ryurexflipper.gui.ui.Main",
    "--icon", "..\app\assets\favicon.ico", "--add-modules", "java.desktop,java.net.http,java.logging,java.sql,jdk.unsupported",
    "--jlink-options", "--strip-debug --no-header-files --no-man-pages", "--dest", "dist",
    "@build\jpackage-options.txt")
Write-Host "Built dist\RyurexFlipperJava\RyurexFlipperJava.exe"
