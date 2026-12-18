"""pygame-ce interface: main menu (menu.py), game screen (app.py), drawing toolkit
(painter.py) and theme / HiDPI scale (theme.py)."""

from .app import App
from .menu import GenSettings

__all__ = ["App", "GenSettings"]
