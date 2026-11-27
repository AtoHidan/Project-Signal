"""Foreground-window checks only. No process injection or input hooks."""
import os,ctypes
from ctypes import wintypes


def windows():
    api=ctypes.windll.user32
    api.GetForegroundWindow.restype=wintypes.HWND
    for name in ('IsWindow','IsIconic','IsWindowVisible','SetForegroundWindow'):
        getattr(api,name).argtypes=[wintypes.HWND]
    api.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    api.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    return api


def foreground_game(extra=''):
    if os.name!='nt':return None
    import psutil
    from .capture import GAMES
    api=windows()
    hwnd=api.GetForegroundWindow()
    if not hwnd or api.IsIconic(hwnd) or not api.IsWindowVisible(hwnd):return None
    pid=wintypes.DWORD();api.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
    if pid.value==os.getpid():return None
    try:name=psutil.Process(pid.value).name().lower()
    except psutil.Error:return None
    names={**GAMES,**{n.strip().lower():n.strip() for n in extra.split(',') if n.strip()}}
    if name not in names:return None
    rect=wintypes.RECT();api.GetWindowRect(hwnd,ctypes.byref(rect))
    return {'hwnd':int(hwnd),'pid':pid.value,'name':names[name],'rect':(rect.left,rect.top,rect.right,rect.bottom)}


def context_active(hwnd,overlay_hwnd):
    if os.name!='nt':return False
    api=windows()
    if not api.IsWindow(hwnd) or api.IsIconic(hwnd) or not api.IsWindowVisible(hwnd):return False
    return int(api.GetForegroundWindow() or 0) in (int(hwnd),int(overlay_hwnd))


def restore(hwnd,overlay_hwnd):
    if os.name=='nt':
        api=windows()
        if int(api.GetForegroundWindow() or 0)==int(overlay_hwnd) and api.IsWindow(hwnd) and not api.IsIconic(hwnd):api.SetForegroundWindow(hwnd)
