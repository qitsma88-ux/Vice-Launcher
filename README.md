# Vice Launcher

Independent Windows companion for an existing VODKA installation. No game or original VODKA binaries, saves, personal configuration, or third-party artwork are distributed by this repository.

## Download

Use [Releases](https://github.com/qitsma88-ux/Vice-Launcher/releases) to download the portable `ViceLauncher.exe` and its SHA-256 checksum. Keep the executable in a user-writable folder separate from the official installation. The binary is unsigned, so Windows may display a reputation warning. Verify the publisher and checksum before running.

## Setup

1. Open Vice Launcher.
2. Settings → Paths: enter the full path to the existing `vodka-launcher.exe`.
3. Import existing configuration, check paths, and apply only the settings you want to change.
4. Use Home → Play or the official launcher. Older versions may require manual Play.
5. Register separate extracted VODKA release folders in Settings → Versions. Switching/rollback changes the selected folder, not the installed files.
6. The standalone Classic overlay can be started using its existing executable path. Apply overlay settings when it is closed.

Settings and backups stay local in `%LOCALAPPDATA%\ViceLauncher`. The program uses a loopback-only web interface; it does not send paths or game settings to GitHub. The official launcher remains responsible for runtime installation and compatibility. The shader command is version dependent.

## Launcher updates

Settings → Advanced → Vice Launcher updates checks stable releases from this repository. The current version is in `VERSION`. Automatic startup checks notify you; installation is explicitly approved. The EXE is downloaded over HTTPS, checked against SHA-256, and staged before replacement. The prior executable is retained in the same folder. If startup fails immediately, the updater attempts to restore it; see `%LOCALAPPDATA%\ViceLauncher\update.log`. For a manual rollback, close the launcher, rename the current executable, and rename the previous copy to `ViceLauncher.exe`. Checksums verify integrity but are not independent code signatures.

## Development and releases

Python 3.10+ is sufficient to launch from source with `Start.cmd`. To build locally use `Build-EXE.cmd`. GitHub Actions tests and builds a Windows EXE on pull requests and on main. An approved merge with a new `VERSION` publishes a release and checksum. Existing release assets are never overwritten by CI. Bump `VERSION` for each update. Only source files belong here; do not commit personal files, tokens or game assets.

The launcher and updater are tested with disposable mock installations. The self-replacement flow and actual game integration need Windows end-to-end testing.
