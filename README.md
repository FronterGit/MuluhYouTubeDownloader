# MuluhYouTubeDownloader

MuluhYouTubeDownloader is a Windows desktop app for saving YouTube videos and audio with yt-dlp.

## Download

Get the installer or portable executable from [GitHub Releases](https://github.com/FronterGit/MuluhYouTubeDownloader/releases/latest).

## Use the app

1. Run `MuluhYouTubeDownloader-Setup.exe` on 64-bit Windows. Choose where to install the app, where to save downloads, and which shortcuts to add. Select **Run MuluhYouTubeDownloader** on the final screen to open the app. The portable `MuluhYouTubeDownloader.exe` also runs directly.
2. Paste or drag in a YouTube video link.
3. Choose MP4, MP4 (H.264 + AAC), MKV, MP3, M4A, or WAV and pick a quality option.
4. Choose a folder with **Browse…** and click **Download file**. The app remembers your folder. If a filename is already taken, the app adds `(2)`, `(3)`, and so on. You can use **Open folder** to find the saved files.

Use **MP4 (H.264 + AAC)** for editors such as After Effects. The app copies compatible streams. Under **Options → H.264 encoding device**, **Best available** tries hardware encoders before falling back to CPU. You can also choose NVIDIA NVENC, Intel Quick Sync, AMD AMF, or CPU directly.

When a download starts, the app checks its own tools folder for yt-dlp, FFmpeg with FFprobe, and Deno. It reuses tools it has already downloaded and fetches missing ones from their release pages using GitHub’s published checksums. The installer includes Python and the desktop app.

## Options

Use **Options** to change the color palette, open completed downloads automatically, or turn on automatic updates at startup. The app remembers your choices.

On the **Download** tab, **Check for updates** looks for a newer GitHub release. When an update is available, **Install update** verifies the installer before opening Setup. With automatic updates enabled, a small startup window shows the check and download progress before the main app opens. An installed copy closes for installation and reopens automatically. A portable copy opens Setup to install the new version.

The same check compares your installed download tools with their latest stable releases. If tools need updating, **Update download tools** downloads and verifies the replacements. The app stays open during tool updates.

Open **Changelog** to see what changed in this version and earlier releases.

## Build on Windows

Use 64-bit Python 3.10 or later with Tkinter available. From the repository root, run these PowerShell commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm MuluhYouTubeDownloader.spec
```

The build produces `dist\MuluhYouTubeDownloader.exe`. The executable bundles Python, Open Sans, and the desktop UI.

Run the smoke tests on Windows with `python -m unittest discover -s tests`. The Windows build workflow runs these tests and builds the portable EXE on pull requests and manual runs.

To package it as a Windows installer, open `installer\setup.iss` in [Inno Setup 7](https://jrsoftware.org/inno-setup/downloads) and compile it after building the app. The installer will be in `dist\installer`.

For a release that the app can install, set the version in `app/version.ini`, tag the release as `vMAJOR.MINOR.PATCH`, and upload `MuluhYouTubeDownloader-Setup.exe` to that GitHub Release.

The third-party notices and Open Sans license are in the [app folder](app/).
