"""Cifragem local com DPAPI do Windows (decisão D6).

Os dados só podem ser decifrados pelo mesmo usuário do Windows, na mesma máquina.
Não há senha para guardar nem chave no disco.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

_PREFIX = b"DPAPI1:"
_ENTROPY = b"JobRadar.profile.v1"
_CRYPTPROTECT_UI_FORBIDDEN = 0x1


class CryptoError(RuntimeError):
    pass


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _require_windows() -> None:
    if sys.platform != "win32":
        raise CryptoError("A cifragem DPAPI só está disponível no Windows.")


def _blob(data: bytes) -> tuple[_DataBlob, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _call(fn_name: str, data: bytes) -> bytes:
    _require_windows()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    blob_in, _keep_in = _blob(data)
    entropy, _keep_e = _blob(_ENTROPY)
    out = _DataBlob()
    fn = getattr(crypt32, fn_name)
    if fn_name == "CryptProtectData":
        ok = fn(ctypes.byref(blob_in), ctypes.c_wchar_p("JobRadar"), ctypes.byref(entropy),
                None, None, _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out))
    else:
        ok = fn(ctypes.byref(blob_in), None, ctypes.byref(entropy),
                None, None, _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out))
    if not ok:
        raise CryptoError(f"{fn_name} falhou (erro do Windows {ctypes.GetLastError()}).")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def protect(plain: bytes) -> bytes:
    return _PREFIX + _call("CryptProtectData", plain)


def unprotect(data: bytes) -> bytes:
    if not data.startswith(_PREFIX):
        raise CryptoError("Dado não está no formato cifrado esperado.")
    return _call("CryptUnprotectData", data[len(_PREFIX):])
