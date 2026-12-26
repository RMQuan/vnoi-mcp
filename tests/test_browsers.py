import contextlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from vnoi_mcp.account import browsers
from vnoi_mcp.session import VnoiError


def make_files(*paths):
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o755)


@pytest.mark.skipif(sys.platform == "win32", reason="đường dẫn kiểu macOS")
@pytest.mark.parametrize("default, expected", [
    ("Two", ("Two", "One")), ("One", ("One", "Two")), ("Dia", (None, "One")), ("", (None, "One"))])
def test_default_browser_on_macos(monkeypatch, tmp_path, default, expected):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(browsers.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(browsers, "MAC_BROWSERS", ("One", "Two"))
    apps = {name: tmp_path / "Applications" / f"{name}.app" for name in ("One", "Two", "Dia")}
    make_files(*(app / "Contents" / "MacOS" / name for name, app in apps.items()))
    monkeypatch.setattr(browsers, "_output", lambda *command: str(apps.get(default, "")))
    assert tuple(path and Path(path).name for path in browsers.find_browsers()) == expected


@pytest.mark.skipif(sys.platform == "win32", reason="file chạy kiểu Linux")
def test_default_browser_on_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(browsers, "_output", lambda *command: "microsoft-edge.desktop")
    assert browsers.find_browsers() == (None, None)
    make_files(tmp_path / "google-chrome", tmp_path / "microsoft-edge")
    assert browsers.find_browsers() == (str(tmp_path / "microsoft-edge"), str(tmp_path / "google-chrome"))
    monkeypatch.setattr(browsers, "_output", lambda *command: "firefox.desktop")
    assert browsers.find_browsers() == (None, str(tmp_path / "google-chrome"))
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    assert not browsers.has_screen()


@pytest.mark.parametrize("command, expected", [
    (r'"C:\X\CocCoc\Browser\Application\browser.exe" --single-argument %1', [r"C:\X\CocCoc\Browser\Application\browser.exe"]),
    (r"C:\X\Google\Chrome\Application\chrome.exe %1", [r"C:\X\Google\Chrome\Application\chrome.exe"]),
    (r'"C:\X\Mozilla Firefox\firefox.exe" -osint -url "%1"', []), (None, [])])
def test_default_browser_on_windows(monkeypatch, command, expected):
    keys = {r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice": {"ProgId": "MyBrowser"},
            r"MyBrowser\shell\open\command": {None: command}}

    def open_key(root, name):
        if command is None:
            raise FileNotFoundError
        return contextlib.nullcontext(keys[name])
    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_CURRENT_USER=1, HKEY_CLASSES_ROOT=2, OpenKey=open_key, QueryValueEx=lambda key, name: (key[name], 1)))
    monkeypatch.setenv("ProgramFiles", r"C:\PF")
    default, others = browsers._windows_browsers()
    assert default == expected and r"C:\PF\Microsoft\Edge\Application\msedge.exe" in others


@pytest.mark.parametrize("program, name", [("msedge.exe", "Edge"), ("browser.exe", "Cốc Cốc"), ("chrome.exe", "Chrome"),
                                           ("Brave Browser", "Brave"), ("chromium", "Chromium"), ("mine", "mine")])
def test_browser_name(program, name):
    assert browsers.browser_name(program) == name


def test_chosen_browser_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("VNOI_BROWSER", str(tmp_path / "mine"))
    with pytest.raises(VnoiError, match="Không tìm thấy trình duyệt VNOI_BROWSER"):
        browsers.find_browsers()
    make_files(tmp_path / "mine")
    assert browsers.find_browsers() == (str(tmp_path / "mine"), None)
