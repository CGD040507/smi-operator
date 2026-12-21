"""Capture one SMI window or operate on a previously inspected capture."""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
import json
import math
from pathlib import Path
import time

from PIL import Image, ImageChops, ImageGrab, PngImagePlugin


def bind(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype = result
    fn.argtypes = args
    return fn


u = ct.WinDLL("user32", use_last_error=True)
k = ct.WinDLL("kernel32", use_last_error=True)
u.SetThreadDpiAwarenessContext(ct.c_void_p(-4))
get_rect = bind(u, "GetWindowRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
get_client = bind(u, "GetClientRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
to_screen = bind(u, "ClientToScreen", wt.BOOL, wt.HWND, ct.POINTER(wt.POINT))
hit_test = bind(u, "WindowFromPoint", wt.HWND, wt.POINT)
root_of = bind(u, "GetAncestor", wt.HWND, wt.HWND, wt.UINT)
foreground = bind(u, "GetForegroundWindow", wt.HWND)
owner = bind(u, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ct.POINTER(wt.DWORD))
open_process = bind(k, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
image_name = bind(k, "QueryFullProcessImageNameW", wt.BOOL, wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD))
close = bind(k, "CloseHandle", wt.BOOL, wt.HANDLE)


def identify(hwnd):
    pid = wt.DWORD()
    owner(hwnd, ct.byref(pid))
    process = open_process(0x1000, False, pid.value)
    if not process:
        raise RuntimeError("Window owner unavailable")
    try:
        size = wt.DWORD(32768)
        name = ct.create_unicode_buffer(size.value)
        if not image_name(process, 0, name, ct.byref(size)) or Path(name.value).name.lower() != "pegete.smi.exe":
            raise RuntimeError("Expected a Pegete.SMI window")
    finally:
        close(process)
    if root_of(hwnd, 2) != hwnd or u.IsIconic(hwnd):
        raise RuntimeError("Choose a visible top-level SMI window")
    return pid.value


def snapshot(hwnd):
    pid = identify(hwnd)
    frame, client, origin = wt.RECT(), wt.RECT(), wt.POINT()
    if not (get_rect(hwnd, ct.byref(frame)) and get_client(hwnd, ct.byref(client)) and to_screen(hwnd, ct.byref(origin))):
        raise RuntimeError("Window geometry unavailable")
    image = ImageGrab.grab(window=hwnd).convert("RGB")
    if image.size == (client.right, client.bottom):
        x, y = origin.x, origin.y
    elif image.size == (frame.right - frame.left, frame.bottom - frame.top):
        x, y = frame.left, frame.top
    else:
        raise RuntimeError("Capture dimensions do not match window or client")
    return image, [hwnd, pid, x, y, *image.size]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["capture", "click", "double", "right", "drag"])
    p.add_argument("handle", type=int)
    p.add_argument("png", type=Path)
    p.add_argument("points", type=int, nargs="*")
    a = p.parse_args()
    image, stamp = snapshot(a.handle)
    if a.action == "capture":
        info = PngImagePlugin.PngInfo()
        info.add_text("smi-window", json.dumps(stamp))
        with a.png.open("xb") as stream:
            image.save(stream, format="PNG", pnginfo=info)
        print(a.png.resolve(), image.size)
        return
    if len(a.points) != (4 if a.action == "drag" else 2):
        p.error("Supply x y, plus end_x end_y for drag")
    coords = list(zip(a.points[::2], a.points[1::2]))
    with Image.open(a.png) as reference:
        if json.loads(reference.info["smi-window"]) != stamp:
            raise RuntimeError("Window changed. Capture again.")
        for x, y in coords:
            if not (0 <= x < image.width and 0 <= y < image.height):
                raise ValueError("Point outside capture")
            region = (max(x-12, 0), max(y-12, 0), min(x+13, image.width), min(y+13, image.height))
            if ImageChops.difference(reference.crop(region).convert("RGB"), image.crop(region)).getbbox():
                raise RuntimeError("Target pixels changed. Inspect a new capture.")

    def move(point):
        x, y = stamp[2] + point[0], stamp[3] + point[1]
        if foreground() != a.handle or root_of(hit_test(wt.POINT(x, y)), 2) != a.handle:
            raise RuntimeError("SMI must be foreground and the target unobstructed")
        if not u.SetCursorPos(x, y):
            raise RuntimeError("Pointer unavailable")

    down, up = (8, 16) if a.action == "right" else (2, 4)
    for i in range(2 if a.action == "double" else 1):
        move(coords[0])
        u.mouse_event(down, 0, 0, 0, 0)
        try:
            if a.action == "drag":
                (x, y), (end_x, end_y) = coords
                steps = max(2, math.ceil(math.hypot(end_x-x, end_y-y)/10))
                for step in range(1, steps+1):
                    move((round(x+(end_x-x)*step/steps), round(y+(end_y-y)*step/steps)))
                    time.sleep(0.012)
        finally:
            u.mouse_event(up, 0, 0, 0, 0)
        if a.action == "double" and i == 0:
            time.sleep(0.06)
    print("Input delivered. Inspect a new capture before continuing.")


if __name__ == "__main__":
    main()
