import ctypes
from ctypes import wintypes


IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1
SM_CXICON, SM_CYICON = 11, 12
SM_CXSMICON, SM_CYSMICON = 49, 50


class WindowIcons:
    def __init__(self, path):
        self.path = str(path)
        self.handles = {}
        self.user32 = ctypes.windll.user32
        self.user32.GetDpiForWindow.argtypes = (wintypes.HWND,)
        self.user32.GetDpiForWindow.restype = wintypes.UINT
        self.user32.GetSystemMetricsForDpi.argtypes = (ctypes.c_int, wintypes.UINT)
        self.user32.LoadImageW.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                          ctypes.c_int, ctypes.c_int, wintypes.UINT)
        self.user32.LoadImageW.restype = wintypes.HICON
        self.user32.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        self.user32.SendMessageW.restype = wintypes.LPARAM
        self.user32.DestroyIcon.argtypes = (wintypes.HICON,)

    def attach(self, window):
        window.iconbitmap(self.path)

        def on_map(event):
            if event.widget is window:
                self.apply(window)

        window.bind("<Map>", on_map, add="+")

    def apply(self, window):
        handle = int(window.wm_frame(), 16)
        dpi = self.user32.GetDpiForWindow(handle)
        metrics = (
            (ICON_SMALL, SM_CXSMICON, SM_CYSMICON),
            (ICON_BIG, SM_CXICON, SM_CYICON),
        )
        for kind, width_metric, height_metric in metrics:
            width = self.user32.GetSystemMetricsForDpi(width_metric, dpi)
            height = self.user32.GetSystemMetricsForDpi(height_metric, dpi)
            size = (width, height)
            if size not in self.handles:
                icon = self.user32.LoadImageW(None, self.path, IMAGE_ICON, width, height, LR_LOADFROMFILE)
                if not icon:
                    continue
                self.handles[size] = icon
            self.user32.SendMessageW(handle, WM_SETICON, kind, self.handles[size])

    def close(self):
        # Windows keeps using these handles until the windows are destroyed.
        for icon in self.handles.values():
            self.user32.DestroyIcon(icon)
        self.handles.clear()
