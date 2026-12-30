"""GitHub Releases auto-updater with SHA-256 verification and silent Inno upgrade."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Signal

from paths import RESOURCE_DIR
from version import (
    APP_VERSION,
    CHECKSUMS_ASSET_NAME,
    GITHUB_REPO,
    INSTALLER_ASSET_NAME,
)


def parse_version(tag: str) -> tuple[int, ...]:
    cleaned = tag.strip().lstrip("vV")
    nums = [int(n) for n in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer(remote_tag: str, local_ver: str = APP_VERSION) -> bool:
    rt = parse_version(remote_tag)
    lt = parse_version(local_ver)
    max_len = max(len(rt), len(lt))
    rt_pad = rt + (0,) * (max_len - len(rt))
    lt_pad = lt + (0,) * (max_len - len(lt))
    return rt_pad > lt_pad


def _request(url: str, timeout: float = 10.0) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={
            "User-Agent": f"MiyakoTaskPet/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )


def fetch_latest_release(repo: str = GITHUB_REPO, timeout: float = 10.0) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    with urllib.request.urlopen(_request(url, timeout), timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    tag_name = str(data.get("tag_name") or "")
    download_url = ""
    checksum_url = ""
    size_bytes = 0
    for asset in data.get("assets") or []:
        name = str(asset.get("name") or "")
        if name == INSTALLER_ASSET_NAME:
            download_url = str(asset.get("browser_download_url") or "")
            size_bytes = int(asset.get("size") or 0)
        elif name == CHECKSUMS_ASSET_NAME:
            checksum_url = str(asset.get("browser_download_url") or "")

    return {
        "tag_name": tag_name,
        "version": tag_name.lstrip("vV"),
        "name": str(data.get("name") or tag_name),
        "body": str(data.get("body") or ""),
        "html_url": str(data.get("html_url") or f"https://github.com/{repo}/releases/latest"),
        "download_url": download_url,
        "checksum_url": checksum_url,
        "size_bytes": size_bytes,
    }


def verify_sha256(file_path: Path, sums_text: str, filename: str = INSTALLER_ASSET_NAME) -> bool:
    expected = None
    for line in sums_text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = re.split(r"\s+", line, maxsplit=1)
        if len(parts) == 2:
            digest, fname = parts[0].lower(), parts[1].lstrip("*").strip()
            if fname == filename or Path(fname).name == filename:
                expected = digest
                break
    if not expected:
        return False
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower() == expected


def launch_silent_upgrade(installer_path: str) -> None:
    cmd = [
        installer_path,
        "/SILENT",
        "/SUPPRESSMSGBOXES",
        "/CLOSEAPPLICATIONS",
        "/NORESTART",
        "/SP-",
    ]
    flags = 0
    if sys.platform == "win32":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(cmd, creationflags=flags, close_fds=True)


def relaunch_current_python_app() -> None:
    script = str(RESOURCE_DIR / "main.py")
    cmd = [sys.executable, script]
    flags = 0
    if sys.platform == "win32":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(cmd, cwd=str(RESOURCE_DIR), creationflags=flags, close_fds=True)


class GitSelfUpdaterThread(QThread):
    status_changed = Signal(str)
    update_finished = Signal()
    update_failed = Signal(str)

    def __init__(self, repo_dir: Path | None = None, branch: str = "main", parent=None) -> None:
        super().__init__(parent)
        self._repo_dir = Path(repo_dir) if repo_dir is not None else RESOURCE_DIR
        self._branch = branch

    def run(self) -> None:
        creationflags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        try:
            self.status_changed.emit("Проверка GitHub…")
            res_fetch = subprocess.run(
                ["git", "fetch", "--tags"],
                cwd=str(self._repo_dir),
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=creationflags,
            )
            if res_fetch.returncode != 0:
                err = (res_fetch.stderr or res_fetch.stdout or "git fetch error").strip()
                self.update_failed.emit(err[:160])
                return

            self.status_changed.emit("Обновление файлов…")
            res_pull = subprocess.run(
                ["git", "pull", "--ff-only", "origin", self._branch],
                cwd=str(self._repo_dir),
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=creationflags,
            )
            if res_pull.returncode != 0:
                err = (res_pull.stderr or res_pull.stdout or "git pull error").strip()
                self.update_failed.emit(err[:160])
                return

            self.status_changed.emit("Перезапуск…")
            self.update_finished.emit()
        except Exception as exc:
            self.update_failed.emit(str(exc)[:160])


class UpdateCheckerThread(QThread):
    update_available = Signal(dict)
    up_to_date = Signal(str)
    check_failed = Signal(str)

    def __init__(self, repo: str = GITHUB_REPO, current_version: str = APP_VERSION, parent=None) -> None:
        super().__init__(parent)
        self._repo = repo
        self._current_version = current_version

    def run(self) -> None:
        try:
            info = fetch_latest_release(self._repo, timeout=10.0)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                self.up_to_date.emit(self._current_version)
            else:
                self.check_failed.emit(f"HTTP {exc.code}")
            return
        except Exception as exc:
            self.check_failed.emit(str(exc)[:120])
            return

        if info.get("tag_name") and is_newer(info["tag_name"], self._current_version):
            self.update_available.emit(info)
        else:
            self.up_to_date.emit(self._current_version)


class UpdateDownloaderThread(QThread):
    status_changed = Signal(str)
    progress = Signal(int)
    download_finished = Signal(str)
    download_failed = Signal(str)

    def __init__(self, release_info: dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self._info = release_info

    def run(self) -> None:
        dl_url = str(self._info.get("download_url") or "")
        ver = re.sub(r"[^0-9A-Za-z._-]", "_", str(self._info.get("version") or "latest"))
        if not dl_url:
            self.download_failed.emit("В релизе нет файла установщика")
            return

        target = Path(tempfile.gettempdir()) / f"MiyakoTaskPet_Setup_{ver}.exe"
        try:
            self.status_changed.emit("Загрузка…")
            req = _request(dl_url, timeout=30.0)
            req.headers["Accept"] = "application/octet-stream"
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                total = int(resp.headers.get("Content-Length") or self._info.get("size_bytes") or 0)
                downloaded = 0
                with target.open("wb") as out:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            self.progress.emit(min(99, int(downloaded * 100 / total)))

            checksum_url = str(self._info.get("checksum_url") or "")
            if checksum_url:
                self.status_changed.emit("Проверка SHA-256…")
                try:
                    c_req = _request(checksum_url, timeout=15.0)
                    with urllib.request.urlopen(c_req, timeout=15.0) as c_resp:
                        sums_text = c_resp.read().decode("utf-8", errors="ignore")
                    if not verify_sha256(target, sums_text, INSTALLER_ASSET_NAME):
                        target.unlink(missing_ok=True)
                        self.download_failed.emit("Ошибка проверки контрольной суммы SHA-256")
                        return
                except Exception as exc:
                    target.unlink(missing_ok=True)
                    self.download_failed.emit(f"Не удалось проверить SHA-256: {exc}")
                    return

            self.progress.emit(100)
            self.status_changed.emit("Установка обновления…")
            self.download_finished.emit(str(target))
        except Exception as exc:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            self.download_failed.emit(str(exc)[:140])
