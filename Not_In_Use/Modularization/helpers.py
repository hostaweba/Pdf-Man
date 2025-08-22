import ctypes
import platform


# ---------------------------
# Helpers: blur on Windows (best-effort)
# ---------------------------
def try_set_window_acrylic(hwnd_int: int) -> bool:
    """Try SetWindowCompositionAttribute acrylic (Windows 10/11)."""
    if platform.system() != "Windows":
        return False
    try:
        class ACCENT_POLICY(ctypes.Structure):
            _fields_ = [("AccentState", ctypes.c_int),
                        ("AccentFlags", ctypes.c_int),
                        ("GradientColor", ctypes.c_int),
                        ("AnimationId", ctypes.c_int)]
        class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
            _fields_ = [("Attribute", ctypes.c_int),
                        ("Data", ctypes.c_void_p),
                        ("SizeOfData", ctypes.c_size_t)]
        ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
        WCA_ACCENT_POLICY = 19
        accent = ACCENT_POLICY()
        accent.AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND
        accent.AccentFlags = 0x20 | 0x40
        # ARGB: alpha<<24 | B<<16 | G<<8 | R
        accent.GradientColor = 0x8A000000  # subtle dark tint
        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = WCA_ACCENT_POLICY
        data.SizeOfData = ctypes.sizeof(accent)
        data.Data = ctypes.addressof(accent)
        user = ctypes.windll.user32
        setwincomp = getattr(user, "SetWindowCompositionAttribute", None)
        if not setwincomp:
            return False
        setwincomp(hwnd_int, ctypes.byref(data))
        return True
    except Exception:
        return False

def try_dwm_blur(hwnd_int: int) -> bool:
    """Try DwmEnableBlurBehindWindow fallback (older Windows)."""
    if platform.system() != "Windows":
        return False
    try:
        class DWM_BLURBEHIND(ctypes.Structure):
            _fields_ = [("dwFlags", ctypes.c_uint),
                        ("fEnable", ctypes.c_bool),
                        ("hRgnBlur", ctypes.c_void_p),
                        ("fTransitionOnMaximized", ctypes.c_bool)]
        DWM_BB_ENABLE = 0x00000001
        bb = DWM_BLURBEHIND()
        bb.dwFlags = DWM_BB_ENABLE
        bb.fEnable = True
        bb.hRgnBlur = None
        ctypes.windll.dwmapi.DwmEnableBlurBehindWindow(hwnd_int, ctypes.byref(bb))
        return True
    except Exception:
        return False