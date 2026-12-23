"""The window on the screen.  On Windows it has no frame; elsewhere it is an ordinary one."""

import os
import sys
from collections.abc import Callable

import cv2
import numpy as np


class ScreenError(RuntimeError):
    """There is no way to open a window here."""


class Screen:
    def __init__(
        self, name: str, size: tuple[int, int], on_mouse: Callable[[int, int, int, int], None]
    ):
        self._name = name
        if sys.platform == "linux" and not {"DISPLAY", "WAYLAND_DISPLAY"} & os.environ.keys():
            raise ScreenError("there is no screen here; use the run command instead")
        try:
            cv2.namedWindow(name, cv2.WINDOW_AUTOSIZE)
            self.show(np.zeros((size[1], size[0], 3), dtype=np.uint8))
            cv2.waitKey(50)  # lets the window appear, so that it can be changed
            cv2.setMouseCallback(name, lambda event, x, y, flags, _: on_mouse(event, x, y, flags))
        except cv2.error as error:
            raise ScreenError("cannot open a window here; use the run command instead") from error
        if sys.platform == "win32":
            _take_frame_away(name, size)

    def show(self, picture: np.ndarray) -> None:
        cv2.imshow(self._name, picture)

    def key(self) -> int | None:
        """The key pressed since last time, if any.  Also lets the window handle the mouse."""
        key = cv2.pollKey()
        return None if key == -1 else key & 0xFF

    @property
    def is_open(self) -> bool:
        """False once the person has closed the window."""
        try:
            return cv2.getWindowProperty(self._name, cv2.WND_PROP_VISIBLE) >= 1
        except cv2.error:
            return False

    def close(self) -> None:
        cv2.destroyAllWindows()
        cv2.pollKey()  # lets the system take the window away


def _take_frame_away(name: str, size: tuple[int, int]) -> None:
    """Leave only the picture of the window called *name*, in the middle of the screen."""
    import ctypes  # only here, as the calls below exist on Windows only

    style, extended_style, popup, visible = -16, -20, 0x80000000, 0x10000000
    raised_edge, sunken_edge = 0x100, 0x200
    keep_order, frame_changed = 0x0004, 0x0020
    shadow, no_shadow = 2, ctypes.c_int(1)

    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    window = ctypes.c_void_p(user32.FindWindowW(None, name))
    if not window:
        return
    user32.SetWindowLongW(window, style, ctypes.c_long(popup | visible))
    edges = user32.GetWindowLongW(window, extended_style) & ~(raised_edge | sunken_edge)
    user32.SetWindowLongW(window, extended_style, edges)
    x = (user32.GetSystemMetrics(0) - size[0]) // 2
    y = (user32.GetSystemMetrics(1) - size[1]) // 2
    corner = max(x, 0), max(y, 0)  # of a window larger than the screen, the first part shows
    user32.SetWindowPos(window, None, *corner, *size, keep_order | frame_changed)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        window, shadow, ctypes.byref(no_shadow), ctypes.sizeof(no_shadow)
    )
