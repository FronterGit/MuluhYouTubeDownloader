from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile

from updater import ReleaseAsset, download_asset, latest_release, release_asset


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_TOOL_SIZE = 256 * 1024 * 1024
UPDATE_ERRORS = (OSError, ValueError, RuntimeError, HTTPException, BadZipFile)


@dataclass(frozen=True)
class Tool:
    name: str
    repository: str
    asset_name: str
    executables: tuple[str, ...]
    version_flag: str = "--version"


TOOLS = (
    Tool("yt-dlp", "yt-dlp/yt-dlp", "yt-dlp.exe", ("yt-dlp.exe",)),
    Tool("FFmpeg", "GyanD/codexffmpeg", "ffmpeg-{tag}-essentials_build.zip",
         ("ffmpeg.exe", "ffprobe.exe"), "-version"),
    Tool("Deno", "denoland/deno", "deno-x86_64-pc-windows-msvc.zip", ("deno.exe",)),
)


def version_key(version):
    match = re.fullmatch(r"v?(\d{1,8})\.(\d{1,8})(?:\.(\d{1,8}))?", version)
    if match is None:
        raise ValueError(f"Unrecognized tool version {version!r}.")
    return tuple(int(part or 0) for part in match.groups())


def installed_version(executable, flag):
    if not executable.is_file():
        return None
    try:
        result = subprocess.run(
            [str(executable), flag], stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=5, creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    first_line = result.stdout.partition("\n")[0]
    match = re.match(r"^(?:(?:ffmpeg|ffprobe) version |deno )?(\d+\.\d+(?:\.\d+)?)(?=$|[- .])",
                     first_line)
    if result.returncode == 0 and match:
        return version_key(match[1])
    return None


def tool_release(tool, release):
    tag = release["tag_name"]
    version_key(tag)
    if release.get("draft") or release.get("prerelease"):
        raise ValueError(f"GitHub did not return a stable {tool.name} release.")
    return release_asset(tool.repository, release, tool.asset_name.format(tag=tag),
                         tag.removeprefix("v"), MAX_TOOL_SIZE)


def check_tool_updates(runtime):
    updates = []
    errors = []
    for tool in TOOLS:
        paths = [runtime / name for name in tool.executables]
        if not any(path.is_file() for path in paths):
            continue
        try:
            release = latest_release(tool.repository)
            version = version_key(release["tag_name"])
            installed = (installed_version(path, tool.version_flag) for path in paths)
            if any(current is None or current < version for current in installed):
                updates.append((tool, tool_release(tool, release)))
        except UPDATE_ERRORS as error:
            errors.append(f"{tool.name}: {error}")
    return updates, errors


def install_tool(runtime: Path, tool: Tool, asset: ReleaseAsset, report, stop):
    runtime.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runtime) as temporary:
        scratch = Path(temporary)
        payload = scratch / "payload"
        download_asset(asset, payload, report, stop)
        if asset.url.endswith(".zip"):
            with ZipFile(payload) as archive:
                for name in tool.executables:
                    members = [entry for entry in archive.infolist() if entry.filename.rsplit("/", 1)[-1] == name]
                    if len(members) != 1 or not 0 < members[0].file_size <= MAX_TOOL_SIZE:
                        raise RuntimeError(f"The {tool.name} archive does not contain a valid {name}.")
                    with archive.open(members[0]) as source, (scratch / name).open("wb") as target:
                        shutil.copyfileobj(source, target)
        else:
            payload.rename(scratch / tool.executables[0])
        if stop.is_set():
            raise RuntimeError("Update canceled.")
        for name in reversed(tool.executables):
            (scratch / name).replace(runtime / name)
