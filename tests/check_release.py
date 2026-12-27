"""Prueba de distribución sin toques. Ejecutar tras compilar en Windows."""

import hashlib
import json
import os
import re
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
    assets = Path(__file__).resolve().parents[1] / "assets"
    ocr = json.loads((assets / "ocr-windows.json").read_text())
    ocr["licenses/NOTICE.txt"] = hashlib.sha256((assets / "ocr-notices.txt").read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="hunt release ") as temp:
        root = Path(temp) / "Caza portable"
        with zipfile.ZipFile(package) as archive:
            guides = {"README.md": ("LEEME.txt", "docs/hunt-agent.png", "docs/almacenamiento.png"),
                      "README-EN.md": ("README-EN.txt", "docs/hunt-agent-en.png", "docs/limits-en.png")}
            setup = {"assets/Display_resolution.png", "assets/Phone_setting.png", "assets/ADB_setting.png"}
            docs = set(guides).union(setup, *guides.values())
            files = ["HuntAgent.exe", *docs] + [f"tesseract/{name}" for name in ocr]
            if sorted(archive.namelist()) != sorted(files) or archive.testzip():
                raise RuntimeError("Contenido inesperado en el ZIP")
            for name in docs:
                if archive.read(name) != (assets.parent / name).read_bytes():
                    raise RuntimeError(f"Documentación incorrecta en el ZIP: {name}")
            for name, resources in guides.items():
                readme = archive.read(name).decode("utf-8")
                links = set(re.findall(r"\]\(([^)#]+)", readme))
                required = setup.union(resources, set(guides) - {name})
                if required - links or links - docs:
                    raise RuntimeError(f"Enlaces incorrectos en {name}: {(required - links) | (links - docs)}")
            for name, expected_hash in ocr.items():
                if hashlib.sha256(archive.read(f"tesseract/{name}")).hexdigest() != expected_hash:
                    raise RuntimeError(f"Archivo OCR incorrecto: {name}")
            archive.extractall(root)

        exe = root / "HuntAgent.exe"
        contents = CArchiveReader(str(exe))
        names = {key.replace("\\", "/") for key in contents.toc}
        manifest = json.loads((assets / "templates.json").read_text())
        expected = {"assets/templates.json"} | {f"assets/{name}.png" for name in manifest}
        actual = {key for key in names if key.lower().endswith((".csv", ".png", ".json", ".log"))}
        if actual != expected or any(
            part in key.lower() for key in names
            for part in ("capturas_caza/", "images-hunt/", "perfiles_caza", "registro_caza")
        ):
            raise RuntimeError("El ejecutable contiene recursos inesperados o incompletos")

        def verify() -> None:
            log_path = root / "logs/hunt_agent.log"
            offset = log_path.stat().st_size if log_path.exists() else 0
            subprocess.run(
                [str(exe), "--check-assets"], check=True, timeout=60, cwd=temp,
                creationflags=subprocess.CREATE_NO_WINDOW,
                env={**os.environ, "PATH": os.path.join(os.environ["SystemRoot"], "System32"),
                     "PYTHONHOME": "", "PYTHONPATH": "", "TESSDATA_PREFIX": str(root / "invalid")},
            )
            log = log_path.read_bytes()[offset:].decode("utf-8")
            if f"OCR inglés verificado: {root / 'tesseract/tesseract.exe'}" not in log:
                raise RuntimeError("El ejecutable no usó el OCR portable")
            if "32 plantillas verificadas" not in log:
                raise RuntimeError("La verificación de recursos no terminó")

        verify()
        sentinels = {
            "perfiles_caza.json": b"{}", "registro_caza.csv": b"historial de prueba",
            "preferencias.json": b'{"automatic_captures": false}',
            "registro_errores.csv": b"errores de prueba",
            "capturas_caza/manual/ejemplo.png": b"captura de prueba",
        }
        for name, data in sentinels.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(data)
        with zipfile.ZipFile(package) as archive:
            archive.extractall(root)
        verify()
        if any((root / name).read_bytes() != data for name, data in sentinels.items()):
            raise RuntimeError("Se modificaron datos locales durante la actualización")
    print("ZIP correcto. OCR portable, 32 plantillas, instalación limpia y actualización verificadas.")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
