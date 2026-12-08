param(
  [string]$SdkRoot = $env:ANDROID_HOME,
  [string]$JavaRoot = $env:JAVA_HOME
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $SdkRoot) { throw 'Pass -SdkRoot pointing to an Android SDK with platform 35 and build-tools 35.0.0.' }
if (-not $JavaRoot) {
  $javacCmd = Get-Command javac.exe -ErrorAction SilentlyContinue
  if (-not $javacCmd) { throw 'JDK (javac.exe) not found. Install JDK 17/21 and set JAVA_HOME or pass -JavaRoot.' }
  $JavaRoot = Split-Path (Split-Path $javacCmd.Source)
}
$toolsRoot = Join-Path $SdkRoot 'build-tools\35.0.0'
$androidJar = Join-Path $SdkRoot 'platforms\android-35\android.jar'
$javaBin = Join-Path $JavaRoot 'bin'
foreach ($required in @($androidJar, (Join-Path $toolsRoot 'aapt2.exe'), (Join-Path $javaBin 'javac.exe'))) {
  if (-not (Test-Path -LiteralPath $required)) { throw "Missing build prerequisite: $required" }
}
$buildRoot = Join-Path $projectRoot ('app\build\local-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$classes = Join-Path $buildRoot 'classes'
$dex = Join-Path $buildRoot 'dex'
New-Item -ItemType Directory -Path $classes, $dex -Force | Out-Null
$sourceFiles = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'app\src\main\java') -Recurse -Filter '*.java' | ForEach-Object FullName)
& (Join-Path $javaBin 'javac.exe') -encoding UTF-8 -source 8 -target 8 -classpath $androidJar -d $classes $sourceFiles
if ($LASTEXITCODE -ne 0) { throw 'Android Java compilation failed.' }
$classesJar = Join-Path $buildRoot 'classes.jar'
& (Join-Path $javaBin 'jar.exe') --create --file $classesJar -C $classes .
if ($LASTEXITCODE -ne 0) { throw 'Class packaging failed.' }
& (Join-Path $toolsRoot 'd8.bat') --lib $androidJar --min-api 26 --output $dex $classesJar
if ($LASTEXITCODE -ne 0) { throw 'DEX compilation failed.' }
$unsigned = Join-Path $buildRoot 'unsigned.apk'
$compiledRes = Join-Path $buildRoot 'resources.zip'
& (Join-Path $toolsRoot 'aapt2.exe') compile --dir (Join-Path $projectRoot 'app\src\main\res') -o $compiledRes
if ($LASTEXITCODE -ne 0) { throw 'Resource compilation failed.' }
& (Join-Path $toolsRoot 'aapt2.exe') link --manifest (Join-Path $projectRoot 'app\src\main\AndroidManifest.xml') -I $androidJar -A (Join-Path $projectRoot 'app\src\main\assets') --min-sdk-version 26 --target-sdk-version 35 --version-code 1 --version-name '1.0.0' -o $unsigned $compiledRes
if ($LASTEXITCODE -ne 0) { throw 'Resource linking failed.' }
$aligned = Join-Path $buildRoot 'aligned.apk'
& (Join-Path $toolsRoot 'zipalign.exe') -f -p 4 $unsigned $aligned
if ($LASTEXITCODE -ne 0) { throw 'ZIP alignment failed.' }
$keyStore = Join-Path $projectRoot 'local-debug.keystore'
if (-not (Test-Path -LiteralPath $keyStore)) {
  & (Join-Path $javaBin 'keytool.exe') -genkeypair -keystore $keyStore -storepass android -alias androiddebugkey -keypass android -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=VERONIKA Local Dev,O=VERONIKA,C=IN'
  if ($LASTEXITCODE -ne 0) { throw 'Keystore generation failed.' }
}
New-Item -ItemType Directory -Path (Join-Path $projectRoot 'artifacts') -Force | Out-Null
$apk = Join-Path $projectRoot 'artifacts\VERONIKA-Companion-debug.apk'
& (Join-Path $toolsRoot 'apksigner.bat') sign --ks $keyStore --ks-key-alias androiddebugkey --ks-pass pass:android --key-pass pass:android --out $apk $aligned
if ($LASTEXITCODE -ne 0) { throw 'APK signing failed.' }
Write-Output "Built APK: $apk"
