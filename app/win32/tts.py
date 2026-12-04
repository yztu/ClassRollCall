# -*- coding: utf-8 -*-
"""Windows SAPI5 voice output via ctypes (zero external dependencies)."""
import ctypes
import sys

_VOICE = None


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


_CLSID_SPVOICE = _GUID(
    0x96749377, 0x3391, 0x11D2,
    (ctypes.c_ubyte * 8)(0x9E, 0xE3, 0x00, 0xC0, 0x4F, 0x79, 0x73, 0x96),
)
_IID_ISPVOICE = _GUID(
    0x6C44DF74, 0x72B9, 0x4992,
    (ctypes.c_ubyte * 8)(0xA1, 0xEC, 0xEF, 0x99, 0x6E, 0x04, 0x22, 0xD4),
)

_COINIT_APARTMENTTHREADED = 0x2
_RPC_E_CHANGED_MODE = -2147417850
_CLSCTX_ALL = 0x17
_SPF_ASYNC = 1
_SPF_PURGEBEFORESPEAK = 2


def _get_voice():
    global _VOICE
    if _VOICE is not None:
        return _VOICE
    if sys.platform != "win32":
        return None
    try:
        ole32 = ctypes.windll.ole32
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        ole32.CoInitializeEx.restype = ctypes.c_long
        ole32.CoCreateInstance.argtypes = [
            ctypes.POINTER(_GUID),
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.POINTER(_GUID),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        ole32.CoCreateInstance.restype = ctypes.c_long

        hr_init = ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED)
        if hr_init < 0 and hr_init != _RPC_E_CHANGED_MODE:
            return None

        p_voice = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(_CLSID_SPVOICE),
            None,
            _CLSCTX_ALL,
            ctypes.byref(_IID_ISPVOICE),
            ctypes.byref(p_voice),
        )
        if hr < 0 or not p_voice.value:
            return None

        vtable = ctypes.cast(p_voice, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        speak_proto = ctypes.WINFUNCTYPE(
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_ulong,
            ctypes.c_void_p,
        )
        speak_fn = speak_proto(vtable[20])
        _VOICE = (p_voice, speak_fn)
        return _VOICE
    except Exception:
        return None


def speak(text):
    if not text:
        return False
    voice = _get_voice()
    if voice is None:
        return False
    p_voice, speak_fn = voice
    try:
        hr = speak_fn(p_voice, str(text), _SPF_ASYNC | _SPF_PURGEBEFORESPEAK, None)
        return hr >= 0
    except Exception:
        return False


def stop():
    if _VOICE is None:
        return True
    p_voice, speak_fn = _VOICE
    try:
        hr = speak_fn(p_voice, None, _SPF_ASYNC | _SPF_PURGEBEFORESPEAK, None)
        return hr >= 0
    except Exception:
        return False
