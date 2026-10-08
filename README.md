# Moto Buds Utility

An Android-first third-party Moto Buds utility with one HTML/CSS/vanilla JavaScript interface. Windows is a development and read-only BLE inspection client, not a production desktop application.

## Prerequisites

- Node.js 22 or newer for Capacitor 8.
- Python 3.10 or newer for the Windows BLE test bridge.
- A Windows 11 Bluetooth adapter with BLE support for scanning and GATT inspection.
- JDK 21 for this generated Android Gradle project.
- Android Studio 2025.2.1 or newer for Android builds with Capacitor 8.

## Windows development

```powershell
npm install
npm run dev
```

In a second terminal:

```powershell
python -m venv windows\.venv
windows\.venv\Scripts\python -m pip install -r windows\requirements.txt
windows\.venv\Scripts\python windows\test.py
```

The refactored visual template opens at `http://127.0.0.1:5173`. To use the existing Windows BLE/PnP diagnostic UI, open `http://127.0.0.1:5173/diagnostics.html`, then select **Scan**, choose a device, and **Connect** to list GATT services and characteristic properties. The test client performs discovery only; it has no write endpoint.

## Android setup

```sh
npm install
npx cap add android
npx cap sync android
npx cap open android
```

Android BLE discovery and connection require a native Capacitor Bluetooth bridge. This foundation does not add or enable that bridge yet; the shared web UI and Android shell are prepared for that next milestone.

To build a debug APK from PowerShell after setting the JDK 21 and Android SDK paths:

```powershell
$env:JAVA_HOME = '<path-to-jdk-21>'
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\android\gradlew.bat -p android assembleDebug
```

The APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`.

## Dependencies

- `@capacitor/core`, `@capacitor/android`, `@capacitor/cli` (all 8.5.2): required for the Android native shell and Capacitor project commands.
- `bleak` 3.0.2: minimal maintained Windows BLE scan/GATT client; the standard Python library does not provide Windows BLE GATT operations.

The development server uses Node's built-in HTTP module; no frontend build framework is included.

See `protocol/README.md` and `reverse-engineering/README.md` for protocol facts and unknowns.
