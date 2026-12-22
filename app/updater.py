from configparser import ConfigParser
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import winreg


REPOSITORY = "FronterGit/MuluhYouTubeDownloader"
INSTALLER_NAME = "MuluhYouTubeDownloader-Setup.exe"
MAX_INSTALLER_SIZE = 256 * 1024 * 1024
MAX_RELEASE_METADATA = 1024 * 1024
REQUEST_TIMEOUT = 15
CDN_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com",
             "github-releases.githubusercontent.com"}
VERSION_CONFIG = ConfigParser()
VERSION_CONFIG.read(Path(__file__).with_name("version.ini"), encoding="utf-8")
APP_VERSION = VERSION_CONFIG["app"]["version"]
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\FronterGit.MuluhYouTubeDownloader_is1"


def installed_copy():
    if not getattr(sys, "frozen", False):
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            location, _ = winreg.QueryValueEx(key, "InstallLocation")
        return isinstance(location, str) and Path(location).resolve() == Path(sys.executable).resolve().parent
    except OSError:
        return False


def version_numbers(version):
    part = r"(?:0|[1-9][0-9]{0,8})"
    if not isinstance(version, str) or not re.fullmatch(rf"{part}\.{part}\.{part}", version):
        raise ValueError("GitHub returned an unsupported release version.")
    return tuple(map(int, version.split(".")))


@dataclass(frozen=True)
class ReleaseAsset:
    version: str
    size: int
    digest: str
    url: str


class ReleaseRedirects(HTTPRedirectHandler):
    def __init__(self, allowed_hosts):
        self.allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc.lower() not in self.allowed_hosts:
            raise RuntimeError("GitHub redirected the update to an unexpected address.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_release_url(url, accept, allowed_redirects):
    request = Request(url, headers={"Accept": accept, "User-Agent": f"MuluhYouTubeDownloader/{APP_VERSION}"})
    return build_opener(ReleaseRedirects(allowed_redirects)).open(request, timeout=REQUEST_TIMEOUT)


def latest_release(repository):
    with open_release_url(f"https://api.github.com/repos/{repository}/releases/latest",
                          "application/vnd.github+json", set()) as response:
        body = response.read(MAX_RELEASE_METADATA + 1)
    if len(body) > MAX_RELEASE_METADATA:
        raise ValueError("GitHub returned too much release information.")
    release = json.loads(body)
    if not isinstance(release, dict):
        raise ValueError("GitHub returned invalid release information.")
    if not isinstance(release.get("tag_name"), str):
        raise ValueError("GitHub returned an unsupported release tag.")
    return release


def release_asset(repository, release, filename, version, max_size):
    tag = release["tag_name"]
    expected_url = f"https://github.com/{repository}/releases/download/{tag}/{filename}"
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError("GitHub returned an invalid release asset list.")
    for asset in assets:
        if not isinstance(asset, dict) or asset.get("name") != filename:
            continue
        size = asset.get("size")
        digest = asset.get("digest")
        if (asset.get("state") != "uploaded" or type(size) is not int or
                not 0 < size <= max_size or not isinstance(digest, str) or
                not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
            break
        if asset.get("browser_download_url") == expected_url:
            return ReleaseAsset(version, size, digest[7:], expected_url)
        break
    raise ValueError(f"GitHub did not provide a verifiable {filename}.")


def find_update(current_version=APP_VERSION):
    release = latest_release(REPOSITORY)
    if release.get("draft") or release.get("prerelease"):
        return None
    tag = release["tag_name"]
    if not tag.startswith("v"):
        raise ValueError("GitHub returned an unsupported app release tag.")
    version = tag[1:]
    if version_numbers(version) <= version_numbers(current_version):
        return None
    return release_asset(REPOSITORY, release, INSTALLER_NAME, version, MAX_INSTALLER_SIZE)


def download_asset(asset, partial, report, stop):
    checksum = hashlib.sha256()
    received = 0
    percent = -1
    with open_release_url(asset.url, "application/octet-stream", CDN_HOSTS) as source:
        with partial.open("xb") as target:
            while not stop.is_set():
                chunk = source.read(128 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > asset.size:
                    raise RuntimeError("The download was larger than GitHub reported.")
                target.write(chunk)
                checksum.update(chunk)
                progress = received * 100 // asset.size
                if percent != progress:
                    percent = progress
                    report(progress)
    if stop.is_set():
        raise RuntimeError("Update canceled.")
    if received != asset.size or checksum.hexdigest() != asset.digest:
        raise RuntimeError("The download did not match GitHub’s checksum. Try checking for updates again.")


def download_installer(update, cache, report, stop):
    version_numbers(update.version)
    cache.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=f"update-{update.version}-", dir=cache))
    partial = folder / "installer.part"
    installer = folder / INSTALLER_NAME
    try:
        download_asset(update, partial, report, stop)
        partial.replace(installer)
        return installer
    finally:
        if not installer.is_file():
            shutil.rmtree(folder, ignore_errors=True)
