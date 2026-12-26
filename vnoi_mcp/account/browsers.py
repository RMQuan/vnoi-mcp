"""Tìm và mở trình duyệt mặc định của máy trên macOS, Linux và Windows"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from vnoi_mcp import session
from vnoi_mcp.session import VnoiError

PASTE_HINT = "Có thể chạy `vnoi-mcp login --paste` trong terminal để dán cookie thủ công."

# Chỉ gồm các trình duyệt chắc chắn nhận hồ sơ tạm. Trình duyệt lạ có thể lờ --user-data-dir đi và mở hồ sơ thật.
MAC_BROWSERS = ("Google Chrome", "Brave Browser", "Microsoft Edge", "Chromium", "Vivaldi")
LINUX_BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                  "brave-browser", "microsoft-edge", "microsoft-edge-stable", "vivaldi", "vivaldi-stable")
WINDOWS_BROWSERS = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
                    r"CocCoc\Browser\Application\browser.exe", r"BraveSoftware\Brave-Browser\Application\brave.exe",
                    r"Vivaldi\Application\vivaldi.exe", r"Chromium\Application\chrome.exe")


def _output(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _mac_browsers() -> tuple[list[str], list[str]]:
    default = _output("osascript", "-l", "JavaScript", "-e", 'ObjC.import("AppKit"); $.NSWorkspace.sharedWorkspace'
                      f'.URLForApplicationToOpenURL($.NSURL.URLWithString("{session.BASE_URL}")).path.js')
    apps = [folder / f"{name}.app" for folder in (Path("/Applications"), Path.home() / "Applications")
            for name in MAC_BROWSERS]

    def programs(apps):
        return [str(app / "Contents" / "MacOS" / app.stem) for app in apps if app.stem in MAC_BROWSERS]
    return programs([Path(default)]), programs(apps)


def _linux_browsers() -> tuple[list[str], list[str]]:
    default = _output("xdg-settings", "get", "default-web-browser").removesuffix(".desktop")

    def programs(names):
        return [path for name in names if name in LINUX_BROWSERS and (path := shutil.which(name))]
    return programs([default]), programs(LINUX_BROWSERS)


def _windows_default() -> str:
    """Đường dẫn .exe của trình duyệt mặc định, đọc từ registry"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                                                      r"\UrlAssociations\https\UserChoice") as key:
            program = winreg.QueryValueEx(key, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{program}\shell\open\command") as key:
            command = winreg.QueryValueEx(key, None)[0]     # "C:\...\chrome.exe" --single-argument %1
    except OSError:
        return ""
    return command.split('"')[1] if command.startswith('"') else re.split(r"(?<=\.exe) ", command, flags=re.I)[0]


def _windows_browsers() -> tuple[list[str], list[str]]:
    default = _windows_default()
    known = default.lower().endswith(tuple("\\" + b.lower() for b in WINDOWS_BROWSERS))
    roots = [os.environ[v] for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(v)]
    return [default] * known, [f"{root}\\{browser}" for browser in WINDOWS_BROWSERS for root in roots]


def has_screen() -> bool:
    return sys.platform in ("darwin", "win32") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def find_browsers() -> tuple[str | None, str | None]:
    """(trình duyệt mặc định, trình duyệt khác) mở được cửa sổ riêng. None nếu không có."""
    chosen = session.setting("VNOI_BROWSER")
    if chosen:
        if not Path(chosen).is_file():
            raise VnoiError(f"Không tìm thấy trình duyệt VNOI_BROWSER={chosen}")
        return chosen, None
    groups = {"darwin": _mac_browsers, "win32": _windows_browsers}.get(sys.platform, _linux_browsers)()
    default, others = ([path for path in group if Path(path).is_file()] for group in groups)
    return next(iter(default), None), next((path for path in others if path not in default), None)


def browser_name(program: str) -> str:
    """Tên dễ đọc, vì trên Windows file chạy tên là msedge.exe, browser.exe (Cốc Cốc)..."""
    stem = Path(program).stem
    names = {"edge": "Edge", "chromium": "Chromium", "chrome": "Chrome", "brave": "Brave", "vivaldi": "Vivaldi"}
    return "Cốc Cốc" if stem == "browser" else next((n for word, n in names.items() if word in stem.lower()), stem)


def open_default(url: str) -> None:
    """Mở url trong trình duyệt mặc định, với đúng hồ sơ người dùng dùng hằng ngày.
    Không dùng webbrowser.open vì trên Linux nó để trình duyệt ghi vào stdout, tức là vào kênh MCP."""
    try:
        if sys.platform == "win32":
            os.startfile(url)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", url], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise VnoiError(f"Không mở được trình duyệt mặc định. {PASTE_HINT}") from None
