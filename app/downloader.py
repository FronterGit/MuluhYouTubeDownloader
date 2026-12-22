from itertools import count
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
from urllib.parse import parse_qs, urlsplit

from download_tools import NO_WINDOW, TOOLS, UPDATE_ERRORS, install_tool, latest_release, tool_release


USER_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
APP_NAME = "MuluhYouTubeDownloader"
legacy_runtime = USER_DATA / "ReelDrop"
default_runtime = legacy_runtime if (legacy_runtime / "yt-dlp.exe").is_file() else USER_DATA / APP_NAME
RUNTIME = Path(os.environ.get("REELDROP_RUNTIME", default_runtime)).resolve()
DESTINATION = Path.home() / "Downloads" / APP_NAME
H264_MP4 = "h264"
VIDEO = {"mp4", "mkv", H264_MP4}
AUDIO = {"mp3", "m4a", "wav"}


def youtube_url(value):
    try:
        parts = urlsplit(value.strip())
    except ValueError:
        return None
    if parts.scheme not in {"https", "http"} or parts.netloc.lower() not in {
        "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"
    }:
        return None
    segments = parts.path.strip("/").split("/")
    if parts.netloc.lower() == "youtu.be" and len(segments) == 1:
        video_id = segments[0]
    elif parts.path == "/watch":
        video_id = parse_qs(parts.query).get("v", [""])[0]
    elif len(segments) == 2 and segments[0] in {"shorts", "live", "embed", "v"}:
        video_id = segments[1]
    else:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        return None
    return f"https://www.youtube.com/watch?v={video_id}"


def download_command(tools, url, format_name, quality, folder):
    engine, probe_dir, runtime = tools
    title = "%(title)s [%(id)s]"
    if format_name in VIDEO:
        format_label = "H.264" if format_name == H264_MP4 else format_name
        title += f" [{format_label} %(resolution|video)s]"
    elif format_name == "mp3" and quality != "best":
        title += f" [mp3 {quality}k]"
    else:
        title += f" [{format_name}]"
    command = [
        engine, "--ignore-config", "--no-cache-dir", "--no-playlist", "--no-simulate",
        "--no-colors", "--newline", "--progress", "--encoding", "utf-8",
        "--windows-filenames", "--trim-filenames", "160", "--socket-timeout", "20",
        "--js-runtimes", runtime, "--ffmpeg-location", probe_dir,
        "--progress-template",
        "download:REEL_PROGRESS %(progress._percent_str)s\t%(progress._speed_str)s\t%(progress._eta_str)s",
        "--progress-template", "postprocess:REEL_PROCESS",
        "--print", "before_dl:REEL_TITLE %(title)j",
        "--print", "after_move:REEL_FILE %(filepath)j",
        "-P", str(folder), "-o", f"{title}.%(ext)s",
    ]
    if format_name in AUDIO:
        command += ["-f", "bestaudio/best", "-x", "--audio-format", format_name]
        if format_name != "wav":
            bitrate = "0" if quality == "best" else f"{quality}K"
            command += ["--audio-quality", bitrate]
    else:
        if quality != "best":
            command += ["-S", f"res:{quality}"]
        if format_name == "mp4":
            command += ["-f", "bv[ext=mp4]+ba[ext=m4a]/b[ext=mp4]", "--merge-output-format", "mp4"]
        else:
            command += ["-f", "bv+ba/b", "--merge-output-format", "mkv"]
            if format_name == "mkv":
                command += ["--remux-video", "mkv"]
    return [*command, "--", url]


GPU_ENCODERS = (
    ("NVIDIA NVENC", ("h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "vbr",
                    "-cq", "20", "-b:v", "0", "-pix_fmt", "yuv420p")),
    ("Intel Quick Sync", ("h264_qsv", "-preset", "medium", "-global_quality", "20", "-pix_fmt", "nv12")),
    ("AMD AMF", ("h264_amf", "-quality", "balanced", "-rc", "cqp",
                 "-qp_i", "18", "-qp_p", "20", "-pix_fmt", "nv12")),
)
CPU_ENCODER = ("CPU", ("libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p"))
BEST_ENCODING_DEVICE = "Best available"
ENCODING_DEVICES = (BEST_ENCODING_DEVICE, *(name for name, _ in GPU_ENCODERS), CPU_ENCODER[0])


def h264_command(ffmpeg_dir, source, output, video_args, copy_audio):
    video_filter = [] if video_args[0] == "copy" else ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"]
    audio_args = ["copy"] if copy_audio else ["aac", "-b:a", "192k"]
    return [
        str(Path(ffmpeg_dir) / "ffmpeg.exe"), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-nostats", "-progress", "pipe:1",
        "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
        "-c:v", *video_args, *video_filter, "-c:a", *audio_args,
        "-movflags", "+faststart", str(output),
    ]


def media_duration(value):
    try:
        duration = float(value)
    except (TypeError, ValueError):
        return None
    return duration if math.isfinite(duration) and duration > 0 else None


def encoding_metrics(report, duration):
    speed = media_duration(report.get("speed", "").strip().removesuffix("x"))
    metrics = {"percent": None, "speed": f"{speed:.2f}×" if speed is not None else None, "eta": None}
    try:
        elapsed = max(0, int(report.get("out_time_us", ""))) / 1_000_000
    except ValueError:
        return metrics
    if duration is not None:
        metrics["percent"] = min(99, elapsed / duration * 100)
        remaining = max(0, duration - elapsed)
        if speed is not None and remaining:
            seconds = math.ceil(remaining / speed)
            hours, seconds = divmod(seconds, 3600)
            minutes, seconds = divmod(seconds, 60)
            clock = f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"
            metrics["eta"] = f"~{clock} left"
    return metrics


class Canceled(Exception):
    pass


def save_unique(source, destination):
    # Windows rename fails atomically if another download already took this name.
    for number in count(1):
        candidate = destination
        if number > 1:
            candidate = destination.with_stem(f"{destination.stem} ({number})")
        try:
            return source.rename(candidate)
        except FileExistsError:
            continue


class Downloader:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"phase": "idle"}
        self.process = None
        self.stop = threading.Event()

    def update(self, **fields):
        with self.lock:
            if not self.stop.is_set():
                self.state.update(fields)

    def snapshot(self):
        with self.lock:
            return self.state.copy()

    def start(self, url, format_name, quality, folder, encoding_device=BEST_ENCODING_DEVICE):
        with self.lock:
            if self.state["phase"] in {"setup", "working", "processing", "canceling"}:
                return False
            self.stop.clear()
            self.state = {"phase": "working", "message": "Preparing download…"}
        threading.Thread(target=self.run, args=(url, format_name, quality, folder, encoding_device), daemon=True).start()
        return True

    def setup(self):
        for tool in TOOLS:
            if all((RUNTIME / name).is_file() for name in tool.executables):
                continue
            if self.stop.is_set():
                raise Canceled()
            self.update(phase="setup", message=f"Setting up {tool.name}…", percent=None)
            try:
                asset = tool_release(tool, latest_release(tool.repository))
                install_tool(RUNTIME, tool, asset, lambda percent: self.update(percent=percent), self.stop)
            except UPDATE_ERRORS as error:
                raise RuntimeError(f"Couldn’t set up {tool.name}.\n{error}") from error
        return str(RUNTIME / "yt-dlp.exe"), str(RUNTIME), f"deno:{RUNTIME / 'deno.exe'}"

    def spawn(self, command, stderr=subprocess.STDOUT):
        with self.lock:
            if self.stop.is_set():
                raise Canceled()
            self.process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=stderr, text=True, encoding="utf-8",
                errors="replace", creationflags=NO_WINDOW,
            )
            return self.process

    def inspect_media(self, ffmpeg_dir, source):
        process = self.spawn([
            str(Path(ffmpeg_dir) / "ffprobe.exe"), "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,codec_name,pix_fmt", "-of", "json", str(source),
        ])
        output, _ = process.communicate()
        if self.stop.is_set():
            raise Canceled()
        if process.returncode:
            return None, False, False
        try:
            media = json.loads(output)
        except ValueError:
            return None, False, False
        streams = media.get("streams", [])
        video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
        audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
        copy_video = video.get("codec_name") == "h264" and video.get("pix_fmt") == "yuv420p"
        return media_duration(media.get("format", {}).get("duration")), copy_video, audio.get("codec_name") == "aac"

    def encode_compatible(self, ffmpeg_dir, source, output, encoding_device):
        self.update(phase="processing", message="Checking source codecs…", percent=None, speed=None, eta=None)
        duration, copy_video, copy_audio = self.inspect_media(ffmpeg_dir, source)
        candidates = (*GPU_ENCODERS, CPU_ENCODER)
        if encoding_device != BEST_ENCODING_DEVICE:
            candidates = tuple(encoder for encoder in candidates if encoder[0] == encoding_device)
            if not candidates:
                raise ValueError("Choose a supported H.264 encoding device in Options.")
        if copy_video:
            candidates = (("Copy", ("copy",)), *candidates)

        for encoder, args in candidates:
            message = "Copying H.264 video…" if encoder == "Copy" else f"Encoding H.264 with {encoder}…"
            self.update(message=message, percent=0 if duration else None, speed=None, eta=None)
            with tempfile.TemporaryFile(dir=output.parent) as errors:
                process = self.spawn(h264_command(ffmpeg_dir, source, output, args, copy_audio), stderr=errors)
                report = {}
                with process.stdout:
                    for line in process.stdout:
                        key, _, value = line.strip().partition("=")
                        if key == "progress":
                            if value == "end":
                                self.update(message="Finalizing MP4…", percent=99 if duration else None,
                                            speed=None, eta=None)
                            else:
                                self.update(**encoding_metrics(report, duration))
                            report.clear()
                        elif key in {"out_time_us", "speed"}:
                            report[key] = value
                result = process.wait()
                if self.stop.is_set():
                    raise Canceled()
                if not result and output.is_file() and output.stat().st_size:
                    return
                errors.seek(0, os.SEEK_END)
                errors.seek(max(0, errors.tell() - 4096))
                detail = "\n".join(errors.read().decode("utf-8", errors="replace").strip().splitlines()[-3:])
        if encoding_device not in {BEST_ENCODING_DEVICE, CPU_ENCODER[0]}:
            message = f"{encoding_device} couldn’t encode this video. Choose Best available or CPU in Options."
        else:
            message = "FFmpeg couldn’t create the H.264 MP4."
        raise RuntimeError(f"{message}\n{detail}".strip())

    def run(self, url, format_name, quality, folder, encoding_device):
        terminal = {"phase": "error", "message": "The download stopped unexpectedly."}
        process = None
        scratch = None
        completed = None
        try:
            tools = self.setup()
            folder.mkdir(parents=True, exist_ok=True)
            # Stage every format on the destination drive so publishing is a single rename.
            scratch = tempfile.TemporaryDirectory(prefix=".muluh-", dir=folder, ignore_cleanup_errors=True)
            download_folder = Path(scratch.name)
            self.update(phase="working", message="Checking the YouTube link…", percent=None)
            process = self.spawn(download_command(tools, url, format_name, quality, download_folder))
            file_path = None
            errors = []
            with process.stdout:
                for raw in process.stdout:
                    marker, _, value = raw.strip().partition(" ")
                    if marker == "REEL_PROGRESS":
                        percent_text, _, rest = value.partition("\t")
                        speed, _, eta = rest.partition("\t")
                        match = re.search(r"(\d+(?:\.\d+)?)%", percent_text)
                        self.update(phase="working", message="Downloading stream…",
                                    percent=float(match.group(1)) if match else None,
                                    speed=speed, eta=eta)
                    elif marker == "REEL_TITLE":
                        self.update(title=json.loads(value))
                    elif marker == "REEL_PROCESS":
                        self.update(phase="processing", message="Processing media…", percent=None, speed=None, eta=None)
                    elif marker == "REEL_FILE":
                        file_path = Path(json.loads(value))
                    elif marker in {"ERROR:", "WARNING:"}:
                        errors.append(raw.strip())
            code = process.wait()
            if self.stop.is_set():
                raise Canceled()
            if code or file_path is None or not file_path.is_file():
                raise RuntimeError("\n".join(errors[-3:]) or "yt-dlp didn’t produce a file. Try another format or link.")
            if format_name == H264_MP4:
                encoded = download_folder / "encoded.mp4"
                self.encode_compatible(tools[1], file_path, encoded, encoding_device)
                completed = (encoded, folder / file_path.with_suffix(".mp4").name)
            else:
                completed = (file_path, folder / file_path.name)
        except Canceled:
            pass
        except (OSError, ValueError, RuntimeError, TypeError) as error:
            terminal["message"] = str(error)
        finally:
            process = self.process
            if process and process.poll() is None:
                self.terminate(process)
                process.wait()
            with self.lock:
                self.process = None
                self.state.update(percent=None, speed=None, eta=None)
                if self.stop.is_set():
                    terminal = {"phase": "canceled", "message": "Download canceled"}
                elif completed is not None:
                    try:
                        saved = save_unique(*completed)
                    except OSError as error:
                        terminal = {"phase": "error", "message": f"Couldn’t save the downloaded file.\n{error}"}
                    else:
                        terminal = {"phase": "done", "message": "Download complete",
                                    "filename": saved.name, "filepath": str(saved), "percent": 100}
                if scratch is not None:
                    scratch.cleanup()
                self.state.update(terminal)

    def cancel(self):
        with self.lock:
            if self.state["phase"] not in {"setup", "working", "processing"}:
                return
            self.stop.set()
            self.state.update(phase="canceling", message="Canceling…", percent=None)
            process = self.process
            if process and process.poll() is None:
                self.terminate(process)

    @staticmethod
    def terminate(process):
        taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        result = subprocess.run([str(taskkill), "/pid", str(process.pid), "/t", "/f"],
                                capture_output=True, creationflags=NO_WINDOW)
        if result.returncode and process.poll() is None:
            process.kill()
