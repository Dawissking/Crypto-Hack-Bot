# Build script for Android APK using Capacitor
# Prerequisites: Node.js, npm, Java JDK 17, Android SDK

param(
    [switch]$Setup,
    [switch]$Build,
    [switch]$Sync
)

$ErrorActionPreference = "Stop"

$ProjectRoot = "C:\Users\DELL\Desktop\crypto_trading_bot"
$MobileDir = Join-Path $ProjectRoot "mobile"
$WebDir = $ProjectRoot

function Write-Step($msg) {
    Write-Host "`n[$msg]`n" -ForegroundColor Cyan
}

if ($Setup) {
    Write-Step "Initializing Capacitor project"
    
    if (-not (Test-Path $MobileDir)) {
        New-Item -Path $MobileDir -ItemType Directory | Out-Null
    }
    
    Set-Location $MobileDir
    
    if (-not (Test-Path "package.json")) {
        npm init -y | Out-Null
    }
    
    # Install Capacitor if not present
    if (-not (Test-Path "node_modules\@capacitor\core")) {
        npm install @capacitor/core @capacitor/cli@latest
    }
    
    if (-not (Test-Path "capacitor.config.ts")) {
        @"
import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.cryptohackbot.app',
  appName: 'Crypto Hack Bot',
  webDir: '../',
  server: {
    androidScheme: 'https',
    cleartext: true,
  },
  plugins: {
    SplashScreen: {
      launchAutoHide: true,
      showSpinner: false,
    },
  },
};

export default config;
"@ | Out-File -FilePath "capacitor.config.ts" -Encoding utf8
    }
    
    if (-not (Test-Path "android")) {
        npx cap add android
    }
    
    Write-Host "Setup complete. Run: .\build-apk.ps1 -Sync -Build" -ForegroundColor Green
    exit 0
}

if ($Sync) {
    Write-Step "Syncing web assets"
    Set-Location $MobileDir
    npx cap sync
}

if ($Build) {
    Write-Step "Building APK"
    Set-Location $MobileDir
    
    if (-not (Test-Path "android")) {
        Write-Host "Android project not found. Run with -Setup first." -ForegroundColor Red
        exit 1
    }
    
    Set-Location "android"
    
    # Build debug APK
    ./gradlew assembleDebug
    
    $apkPath = Join-Path (Resolve-Path ".") "app\build\outputs\apk\debug\app-debug.apk"
    if (Test-Path $apkPath) {
        Write-Host "`nAPK built successfully: $apkPath" -ForegroundColor Green
        Write-Host "You can install it with: adb install `"$apkPath`"" -ForegroundColor Yellow
    }
}

if (-not $Setup -and -not $Build -and -not $Sync) {
    Write-Host "Usage: .\build-apk.ps1 [-Setup] [-Sync] [-Build]" -ForegroundColor Yellow
    Write-Host "  -Setup  : Initialize Capacitor project" 
    Write-Host "  -Sync   : Sync web assets to native project"
    Write-Host "  -Build  : Build debug APK"
}