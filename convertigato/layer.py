"""Ventanitas transparentes de Windows: se les pasa una imagen y esa es su forma."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
HANDLE = ctypes.c_void_p
for function, result, arguments in (
        (user32.GetDC, HANDLE, [HANDLE]), (user32.ReleaseDC, ctypes.c_int, [HANDLE, HANDLE]),
        (user32.GetWindowLongW, ctypes.c_long, [HANDLE, ctypes.c_int]), (user32.SetWindowLongW, ctypes.c_long, [HANDLE, ctypes.c_int, ctypes.c_long]),
        (user32.UpdateLayeredWindow, ctypes.c_int, [HANDLE, HANDLE, HANDLE, HANDLE, HANDLE, HANDLE, wintypes.COLORREF, HANDLE, wintypes.DWORD]),
        (user32.SetForegroundWindow, ctypes.c_int, [HANDLE]), (user32.GetAsyncKeyState, ctypes.c_short, [ctypes.c_int]),
        (gdi32.CreateCompatibleDC, HANDLE, [HANDLE]), (gdi32.SelectObject, HANDLE, [HANDLE, HANDLE]),
        (gdi32.DeleteDC, ctypes.c_int, [HANDLE]), (gdi32.DeleteObject, ctypes.c_int, [HANDLE]),
        (gdi32.CreateDIBSection, HANDLE, [HANDLE, HANDLE, wintypes.UINT, HANDLE, HANDLE, wintypes.DWORD])):
    function.restype, function.argtypes = result, arguments


class Header(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG), ("planes", wintypes.WORD), ("bits", wintypes.WORD),
                ("compression", wintypes.DWORD), ("image", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG), ("used", wintypes.DWORD),
                ("important", wintypes.DWORD)]


def pixels(image, size=None):
    """La imagen en el formato que pide Windows: BGRA con el color ya multiplicado por la transparencia."""
    from PIL import Image, ImageChops
    image = image.convert("RGBa")
    if size:
        image = image.resize(size, Image.LANCZOS)
    red, green, blue, alpha = image.split()
    red, green, blue = (ImageChops.darker(band, alpha) for band in (red, green, blue))
    return Image.merge("RGBA", (blue, green, red, alpha)).tobytes()


class Layer:
    """Una ventana sin bordes, siempre encima y fuera de Alt+Tab."""

    def __init__(self, name):
        import System.Windows.Forms as forms
        self.form = form = forms.Form()
        form.Text, form.FormBorderStyle, form.ShowInTaskbar = name, getattr(forms.FormBorderStyle, "None"), False
        form.AutoScaleMode = getattr(forms.AutoScaleMode, "None")
        form.TopMost, form.StartPosition = True, forms.FormStartPosition.Manual
        self.handle = form.Handle.ToInt64()
        user32.SetWindowLongW(self.handle, -20, user32.GetWindowLongW(self.handle, -20) | 0x80000 | 0x80)
        screen = user32.GetDC(None)
        self._dc = gdi32.CreateCompatibleDC(screen)
        user32.ReleaseDC(None, screen)

    def bitmap(self, width, height, data):
        header = Header(ctypes.sizeof(Header), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        memory = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(self._dc, ctypes.byref(header), 0, ctypes.byref(memory), None, 0)
        ctypes.memmove(memory, data, len(data))
        return bitmap

    def paint(self, bitmap, width, height, spot=None, alpha=255):
        old = gdi32.SelectObject(self._dc, bitmap)
        size, origin = (ctypes.c_long * 2)(width, height), (ctypes.c_long * 2)(0, 0)
        place = (ctypes.c_long * 2)(*spot) if spot else None
        user32.UpdateLayeredWindow(self.handle, None, place, size, self._dc, origin, 0, (ctypes.c_ubyte * 4)(0, 0, alpha, 1), 2)
        gdi32.SelectObject(self._dc, old)

    def front(self):
        user32.SetForegroundWindow(self.handle)


def free(bitmap):
    gdi32.DeleteObject(bitmap)
