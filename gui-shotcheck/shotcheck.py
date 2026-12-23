# -*- coding: utf-8 -*-
"""
shotcheck.py — GUI 自动截图 + 像素断言（零 CU、零鼠标）

用法一：截图
    import shotcheck as sc
    img = sc.shoot("my window title")          # 截指定窗口（遮挡也能截）
    img = sc.shoot_screen()                    # 截整屏
    sc.save(img, "out.png")

用法二：断言画面（最有用）
    sc.assert_matches(img, "baseline.png")                 # 必须一模一样
    sc.assert_matches(img, "baseline.png", tol_px=50)      # 允许 50 像素差
    sc.diff_report(img, "baseline.png", "diff.png")        # 出差异图定位

用法三：等窗口真上屏（替代 sleep，不卡死）
    hwnd = sc.wait_window("my window title", timeout=10)
    img  = sc.shoot_hwnd(hwnd)

命令行：
    python shotcheck.py baseline  my window title   # 生成基准图
    python shotcheck.py check     my window title   # 跟基准比
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes

from PIL import Image, ImageChops

__all__ = [
    "shoot", "shoot_screen", "shoot_hwnd", "save",
    "wait_window", "find_windows", "focus",
    "assert_matches", "diff_report", "is_blank", "content_ratio", "stats",
    "ShotError",
]


class ShotError(RuntimeError):
    """截图失败：窗口找不到、截出来是黑的、超时。"""


# ---------------------------------------------------------------- 窗口查找

_user32 = ctypes.WinDLL("user32", use_last_error=True)

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def find_windows(title: str | None = None, visible_only: bool = True) -> list[tuple[int, str]]:
    """列出窗口 [(hwnd, title)]。title 为子串匹配（大小写不敏感）。"""
    out: list[tuple[int, str]] = []
    low = title.lower() if title else None

    def _cb(hwnd, _):
        if visible_only and not _user32.IsWindowVisible(hwnd):
            return True
        n = _user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(hwnd, buf, n + 1)
        t = buf.value
        if not t:
            return True
        if low is None or low in t.lower():
            out.append((hwnd, t))
        return True

    _user32.EnumWindows(_WNDENUMPROC(_cb), 0)
    return out


def wait_window(title: str, timeout: float = 10.0,
                visible_only: bool = True, poll: float = 0.05) -> int:
    """等窗口出现并真正可见。替代 time.sleep，超时就抛 ShotError。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ws = find_windows(title, visible_only=visible_only)
        for hwnd, _ in ws:
            if _user32.IsWindowVisible(hwnd):
                # 再确认它有真实尺寸（不是 1x1 的隐藏壳子）
                r = wintypes.RECT()
                _user32.GetWindowRect(hwnd, ctypes.byref(r))
                if (r.right - r.left) > 20 and (r.bottom - r.top) > 20:
                    return hwnd
        time.sleep(poll)
    raise ShotError(f"等窗口超时 {timeout}s：{title!r}")


def focus(hwnd: int) -> None:
    """把窗口提到前台（会抢焦点，慎用）。"""
    _user32.SetForegroundWindow(hwnd)


# ---------------------------------------------------------------- 截图

def _grab_hwnd(hwnd: int) -> Image.Image:
    """用 PrintWindow 截窗口 —— 被遮挡、最小化也能截到内容。"""
    import win32gui
    import win32ui

    r = wintypes.RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        raise ShotError(f"窗口尺寸非法 {w}x{h}（可能最小化了）")

    hwnd_dc = win32gui.GetWindowDC(hwnd)
    if not hwnd_dc:
        raise ShotError("GetWindowDC 失败")
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc_dc, w, h)
    save_dc.SelectObject(bmp)
    try:
        # 2 = PW_RENDERFULLCONTENT，能截到 DirectComposition / 浏览器内核
        ok = _user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 2)
        if not ok:
            _user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 0)
        bmpstr = bmp.GetBitmapBits(True)
        img = Image.frombuffer("RGB", (w, h), bmpstr, "raw", "BGRX", 0, 1)
    finally:
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)
        win32gui.DeleteObject(bmp.GetHandle())
    return img


def _force_foreground(hwnd: int, tries: int = 6) -> bool:
    """
    强制把窗口提到前台并【验证真的到了】。
    SetForegroundWindow 常被前台锁拒绝，光调用不检查 = 截错窗口。
    """
    u = _user32
    k32 = ctypes.windll.kernel32
    for _ in range(tries):
        tid_cur = k32.GetCurrentThreadId()
        tid_tgt = u.GetWindowThreadProcessId(hwnd, None)
        u.AttachThreadInput(tid_cur, tid_tgt, True)
        try:
            u.ShowWindow(hwnd, 9)              # SW_RESTORE
            u.SetForegroundWindow(hwnd)
            u.BringWindowToTop(hwnd)
        finally:
            u.AttachThreadInput(tid_cur, tid_tgt, False)
        time.sleep(0.12)
        if u.GetForegroundWindow() == hwnd:
            return True
        # ALT 技巧：空按一下 Alt 解除前台锁
        u.keybd_event(0x12, 0, 0, 0)
        u.keybd_event(0x12, 0, 2, 0)
        time.sleep(0.1)
    return u.GetForegroundWindow() == hwnd


def _grab_foreground(hwnd: int, settle: float = 0.25) -> Image.Image:
    """
    兜底：临时把窗口提到前台，截它占的屏幕区域，然后还原焦点。
    用于 PrintWindow 拿不到内容的程序（UWP / DirectX / 控制台）。
    必须先确认窗口真的到了前台，否则截到的是别人的画面。
    """
    from PIL import ImageGrab

    u = _user32
    if not u.IsWindowVisible(hwnd):
        raise ShotError("窗口当前不可见（可能被隐藏或最小化）")

    prev = u.GetForegroundWindow()
    r = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    if r.right - r.left <= 0 or r.bottom - r.top <= 0:
        raise ShotError("窗口尺寸非法（可能最小化了）")

    if not _force_foreground(hwnd):
        raise ShotError("无法把窗口提到前台（被系统拒绝），拒绝截一张不确定的图")

    try:
        time.sleep(settle)
        img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    finally:
        if prev and prev != hwnd:
            u.SetForegroundWindow(prev)     # 还原焦点
    return img


def shoot_hwnd(hwnd: int, retries: int = 2, delay: float = 0.15,
               fallback: bool = True) -> Image.Image:
    """
    截指定窗口。两段式：
      1) PrintWindow  —— 不抢焦点，遮挡也能截（大部分程序走这条）
      2) 前台截取     —— PrintWindow 出纯色时自动回退（UWP / DirectX / 控制台）
    回退会抢焦点约 0.3 秒，之后立刻还原。
    """
    last: Image.Image | None = None
    for _ in range(max(1, retries)):
        img = _grab_hwnd(hwnd)
        if not is_blank(img):
            return img
        last = img
        time.sleep(delay)
    if fallback:
        img = _grab_foreground(hwnd)
        if not is_blank(img):
            return img
    return last  # type: ignore[return-value]


def shoot(title: str, timeout: float = 5.0) -> Image.Image:
    """按标题截窗口（便捷入口）。"""
    hwnd = wait_window(title, timeout=timeout)
    return shoot_hwnd(hwnd)


def shoot_screen(bbox: tuple[int, int, int, int] | None = None) -> Image.Image:
    """截整屏或指定区域。"""
    from PIL import ImageGrab
    return ImageGrab.grab(bbox=bbox)


def save(img: Image.Image, path: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img.save(path)
    return os.path.abspath(path)


# ---------------------------------------------------------------- 校验

def is_blank(img: Image.Image, min_colors: int = 8) -> bool:
    """
    判断截图是否无效 —— 只认最确凿的两种失败：
      1) 纯色图 / 颜色极少（<8 色）：渲染没跟上，或者窗口根本没内容
    保守设计：宁可不报，也不误杀正常画面。
    大面积同色（白底文档、黑底终端）是正常的，不判失败。

    想更严格地验"正文有没有截到"，用 content_ratio() 看具体数值再定阈值。
    """
    colors = img.convert("RGB").getcolors(maxcolors=256)
    if colors is None:
        return False        # 颜色太多，肯定不是纯色
    return len(colors) < min_colors


def content_ratio(img: Image.Image, sample: int = 64) -> float:
    """
    非最大单一颜色的像素占比 —— 用来判断"画面里到底有多少内容"。
    纯色图 ≈ 0；标题栏+空正文 < 0.15；正常界面 > 0.3。
    """
    small = img.convert("RGB").resize((sample, sample))
    px = list(small.getdata())
    top = max(px.count(c) for c in set(px))
    return 1.0 - top / len(px)


def stats(img: Image.Image) -> dict:
    """图片基本统计，用来做快速体检。"""
    return {
        "size": img.size,
        "mode": img.mode,
        "blank": is_blank(img),
        "colors": len(img.convert("RGB").getcolors(maxcolors=65536) or []),
    }


def _diff_count(a: Image.Image, b: Image.Image) -> tuple[int, list]:
    if a.size != b.size:
        raise ShotError(f"尺寸不一致 {a.size} vs {b.size}")
    d = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    pts = [p for p in d.getdata() if p != (0, 0, 0)]
    return len(pts), pts


def diff_report(actual: Image.Image, baseline_path: str, out_path: str | None = None) -> dict:
    """对比基准图，返回差异统计，并可选输出可视化差异图。"""
    if not os.path.exists(baseline_path):
        raise ShotError(f"基准图不存在：{baseline_path}")
    base = Image.open(baseline_path).convert("RGB")
    n, pts = _diff_count(actual, base)
    info = {
        "match": n == 0,
        "diff_px": n,
        "total_px": actual.size[0] * actual.size[1],
        "ratio": n / max(1, actual.size[0] * actual.size[1]),
    }
    if out_path:
        vis = ImageChops.difference(actual.convert("RGB"), base).convert("L")
        vis.point(lambda v: 255 if v else 0).save(out_path)
        info["diff_image"] = os.path.abspath(out_path)
    return info


def assert_matches(actual: Image.Image, baseline_path: str,
                   tol_px: int = 0, msg: str = "") -> dict:
    """断言画面跟基准一致；不一致直接抛 AssertionError（pytest 能接住）。"""
    info = diff_report(actual, baseline_path)
    if info["diff_px"] > tol_px:
        raise AssertionError(
            f"{msg or '画面跟基准不一致'}："
            f"{info['diff_px']} 像素不同（容差 {tol_px}，"
            f"占比 {info['ratio']:.2%}）"
        )
    return info


# ---------------------------------------------------------------- CLI

def _main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("baseline", "check", "shot"):
        print(__doc__)
        return 2
    mode, title = argv[1], argv[2]
    import re
    base = "baseline_" + re.sub(r"[^0-9A-Za-z_.-]+", "_", title.strip()) + ".png"

    try:
        img = shoot(title, timeout=10)
    except ShotError as e:
        print(f"[FAIL] {e}")
        return 1

    st = stats(img)
    print(f"[INFO] {st}")
    if st["blank"]:
        print("[FAIL] 截出来是纯色图，窗口可能没渲染好")
        return 1

    if mode == "shot":
        print("[OK] saved", save(img, "shot.png"))
        return 0
    if mode == "baseline":
        print("[OK] baseline saved", save(img, base))
        return 0
    # check
    try:
        info = diff_report(img, base, out_path="diff.png")
        print(f"[{'OK' if info['match'] else 'FAIL'}] {info}")
        return 0 if info["match"] else 1
    except ShotError as e:
        print(f"[FAIL] {e}")
        return 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
