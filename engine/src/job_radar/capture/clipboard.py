"""Leitura da área de transferência do Windows (só texto), sem dependências extras.

`sequence_number()` muda a cada cópia: é barato consultar e evita ler o conteúdo à toa.
"""

from __future__ import annotations

import ctypes
import sys
import time

CF_UNICODETEXT = 13


def available() -> bool:
    return sys.platform == "win32"


if available():
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    _user32.OpenClipboard.argtypes = [wintypes.HWND]
    _user32.OpenClipboard.restype = wintypes.BOOL
    _user32.CloseClipboard.restype = wintypes.BOOL
    _user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    _user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    _user32.GetClipboardData.argtypes = [wintypes.UINT]
    _user32.GetClipboardData.restype = wintypes.HANDLE
    _kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalLock.restype = wintypes.LPVOID
    _kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalUnlock.restype = wintypes.BOOL


def sequence_number() -> int:
    if not available():
        return 0
    return int(_user32.GetClipboardSequenceNumber())


def read_text(max_chars: int = 200_000) -> str | None:
    """Texto da área de transferência, ou None se não houver texto (ou ela estiver ocupada)."""
    if not available():
        return None
    for _ in range(5):  # outro programa pode estar com ela aberta por um instante
        if _user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return None
    try:
        if not _user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        handle = _user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = _kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)[:max_chars]
        finally:
            _kernel32.GlobalUnlock(handle)
    finally:
        _user32.CloseClipboard()
