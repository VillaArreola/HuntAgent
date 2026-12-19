"""Configuracion segura de procesos auxiliares en Windows."""

from __future__ import annotations

import subprocess
import sys

import pytesseract

WINDOWS_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def hidden_subprocess_kwargs() -> dict[str, int]:
    """Evita que los procesos auxiliares abran consolas fugaces."""
    if sys.platform == "win32" and WINDOWS_NO_WINDOW:
        return {"creationflags": WINDOWS_NO_WINDOW}
    return {}


def configure_hidden_tesseract() -> None:
    """Configura una sola vez los procesos OCR para que no muestren consola."""
    module = pytesseract.pytesseract
    if getattr(module, "_hunt_hidden_subprocess_configured", False):
        return
    if sys.platform != "win32" or not WINDOWS_NO_WINDOW:
        return
    original = module.subprocess_args

    def hidden_args(include_stdout: bool = True) -> dict[str, object]:
        kwargs = original(include_stdout)
        kwargs.update(hidden_subprocess_kwargs())
        return kwargs

    module.subprocess_args = hidden_args
    module._hunt_hidden_subprocess_configured = True


configure_hidden_tesseract()
