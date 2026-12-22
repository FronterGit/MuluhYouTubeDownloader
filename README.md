# MuluhYouTubeDownloader

MuluhYouTubeDownloader is a Windows desktop app for saving YouTube videos and audio with yt-dlp.

## Use the app

1. Open `MuluhYouTubeDownloader.exe` on 64-bit Windows.
2. Paste or drag in a YouTube video link.
3. Choose MP4, MKV, MP3, M4A, or WAV and pick a quality option.
4. Choose a folder with **Browse…** and click **Download file**. The app remembers your folder. You can use **Open folder** to find the saved files.

The first download fetches the required yt-dlp, FFmpeg, and Deno tools. The desktop app runs without a browser or local web server.

## Build on Windows

Use 64-bit Python 3.10 or later with Tkinter available. From the repository root, run these PowerShell commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm MuluhYouTubeDownloader.spec
```

The build produces `dist\MuluhYouTubeDownloader.exe`. The executable bundles Python, Open Sans, and the desktop UI.

The third-party notices and Open Sans license are in the [app folder](app/).
