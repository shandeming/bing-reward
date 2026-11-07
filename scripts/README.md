# Android Bing automation setup

These Windows helpers prepare a persistent Android 15 Google Play emulator and
capture its native UI for implementing a verified check-in flow. They do not yet
claim Rewards points. An emulator check-in must be tested against the actual
account before unattended runs can be considered successful.

Prerequisites: Android SDK command-line tools under
`%LOCALAPPDATA%\Android\Sdk\cmdline-tools\latest`, Java 17 or newer, Appium,
and the Appium UiAutomator2 driver. The scripts default to the Java runtime
already installed with IntelliJ on this PC; pass `-JavaRoot` to use another JDK.

From the repository root in Windows PowerShell:

```powershell
# Process-only policy change for scripts on the WSL share.
Set-ExecutionPolicy -Scope Process Bypass
./scripts/setup_android.ps1
./scripts/start_android.ps1
```

Inside the virtual phone, install Microsoft Bing Search from Google Play
(`com.microsoft.bing`), sign into the same Microsoft account as on the desktop,
and open the Rewards screen. Account authentication and any MFA are interactive
setup steps. Keep this AVD so its app data survives later launches.

In the shell used to start the emulator:

```powershell
appium --address 127.0.0.1
```

In a second shell, use your Python 3.10+ executable:

```powershell
python scripts/inspect_android.py --udid emulator-5554
# Or activate the installed Bing app before capturing:
python scripts/inspect_android.py --udid emulator-5554 --launch-bing
```

The inspection helper preserves app data and saves `screen.xml` and `screen.png`
under `.android-debug/`, which is ignored by Git. These files may contain account
information. It connects only to local Appium and needs no additional Python
packages.

Next implementation steps after inspection: use the observed check-in selectors,
detect an already-claimed check-in, verify the claimed state after a click, and
verify that the desktop streak updates. Only then connect the flow to the CLI
and a Windows scheduled task. `start_android.ps1 -Headless` can launch the saved
AVD without a window after setup is complete.
