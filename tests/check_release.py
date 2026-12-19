"""Prueba de distribución sin toques. Ejecutar tras compilar en Windows."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader


def check(package: Path) -> None:
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    if digest != Path(str(package) + ".sha256").read_text(encoding="ascii").split()[0]:
        raise RuntimeError("El SHA-256 no coincide")
    with tempfile.TemporaryDirectory(prefix="hunt-release-") as temp:
        root = Path(temp)
        with zipfile.ZipFile(package) as archive:
            if sorted(archive.namelist()) != ["HuntAgent.exe", "LEEME.txt"] or archive.testzip():
                raise RuntimeError("Contenido inesperado en el ZIP")
            archive.extractall(root)

        exe = root / "HuntAgent.exe"
        contents = CArchiveReader(str(exe))
        names = {key.replace("\\", "/") for key in contents.toc}
        manifest = json.loads((Path(__file__).resolve().parents[1] / "assets/templates.json").read_text())
        expected = {"assets/templates.json"} | {f"assets/{name}.png" for name in manifest}
        actual = {key for key in names if key.lower().endswith((".csv", ".png", ".json", ".log"))}
        if actual != expected or any(
            part in key.lower() for key in names
            for part in ("capturas_caza/", "images-hunt/", "perfiles_caza", "registro_caza")
        ):
            raise RuntimeError("El ejecutable contiene recursos inesperados o incompletos")

        def verify() -> None:
            subprocess.run(
                [str(exe), "--check-assets"], check=True, timeout=60, cwd=root,
                creationflags=subprocess.CREATE_NO_WINDOW,
                env={**os.environ, "PATH": os.path.join(os.environ["SystemRoot"], "System32"),
                     "PYTHONHOME": "", "PYTHONPATH": ""},
            )

        verify()
        if "32 plantillas verificadas" not in (root / "logs/hunt_agent.log").read_text(encoding="utf-8"):
            raise RuntimeError("La verificación de recursos no terminó")
        sentinels = {
            "perfiles_caza.json": b"{}", "registro_caza.csv": b"historial de prueba",
            "preferencias.json": b'{"automatic_captures": false}',
            "registro_errores.csv": b"errores de prueba",
        }
        for name, data in sentinels.items():
            (root / name).write_bytes(data)
        with zipfile.ZipFile(package) as archive:
            archive.extractall(root)
        verify()
        if any((root / name).read_bytes() != data for name, data in sentinels.items()):
            raise RuntimeError("Se modificaron datos locales durante la actualización")
    print("ZIP correcto. 32 plantillas integradas, instalación limpia y actualización verificadas.")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
