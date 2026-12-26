"""Acceso a BlueStacks mediante ADB, sin decisiones de caza."""

from __future__ import annotations

import logging
import queue
import re
import statistics
import struct
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np

from hunt_config import HuntConfig
from hunt_process import hidden_subprocess_kwargs

LOGGER = logging.getLogger("hunt_agent")


def bluestacks_ports(path: Path) -> list[int]:
    """Usar el puerto efectivo de cada instancia, o el estático si falta."""
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError as exc:
        LOGGER.warning("No se pudo leer la configuración de BlueStacks: %s", exc)
        return []
    ports: dict[str, dict[str, int]] = {}
    for line in lines:
        match = re.fullmatch(r'bst\.instance\.([^.]+)\.(status\.)?adb_port\s*=\s*"?([0-9]{1,5})"?', line.strip())
        if match:
            instance, status, value = match.groups()
            if 0 < int(value) <= 65535:
                ports.setdefault(instance, {})[status or "default"] = int(value)
    return sorted({entry.get("status.") or entry["default"] for entry in ports.values()})


class TapShell:
    """Canal secuencial con acuse de recibo. Nunca reenvía un toque dudoso."""

    def __init__(self, command: list[str]):
        self.replies: queue.Queue[bytes] = queue.Queue()
        self.process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, **hidden_subprocess_kwargs(),
        )
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        try:
            self._send("echo HUNT_READY", b"HUNT_READY")
        except Exception:
            self.close()
            raise

    def _read(self) -> None:
        assert self.process.stdout is not None
        try:
            for line in self.process.stdout:
                if line.strip():
                    self.replies.put(line.strip())
        finally:
            self.replies.put(b"")

    def _send(self, command: str, expected: bytes) -> None:
        assert self.process.stdin is not None
        self.process.stdin.write((command + "\n").encode("ascii"))
        self.process.stdin.flush()
        try:
            reply = self.replies.get(timeout=3.0)
        except queue.Empty as exc:
            raise RuntimeError("ADB no confirmó el comando a tiempo") from exc
        if reply != expected:
            raise RuntimeError("Respuesta inesperada del canal ADB")

    def tap(self, x: int, y: int) -> None:
        self._send(f"input tap {x:d} {y:d}; echo HUNT_TAP_$?", b"HUNT_TAP_0")

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        self.reader.join(timeout=1)
        if self.process.stdin:
            self.process.stdin.close()
        if self.process.stdout:
            self.process.stdout.close()


class AdbController:
    def __init__(self, config: HuntConfig):
        self.config = config
        self.device = config.device
        self._verified = False
        self.shell: TapShell | None = None
        self.raw_enabled = config.fast_mode

    def start_taps(self) -> None:
        if self.config.fast_mode and self.shell is None:
            try:
                self.shell = TapShell(self._command("shell", "-T"))
                LOGGER.info("Canal ADB persistente listo")
            except (OSError, RuntimeError) as exc:
                LOGGER.warning("Se usará ADB convencional para los toques: %s", exc)

    def close(self) -> None:
        if self.shell is not None:
            self.shell.close()
            self.shell = None

    def _command(self, *args: str) -> list[str]:
        return [str(self.config.adb_path), "-s", self.device, *args]

    def run(
        self, *args: str, timeout: float = 20.0, retry: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        last_error: Exception | None = None
        attempts = self.config.adb_retries if retry else 1
        for attempt in range(1, attempts + 1):
            try:
                return subprocess.run(
                    self._command(*args),
                    check=True,
                    capture_output=True,
                    timeout=timeout,
                    **hidden_subprocess_kwargs(),
                )
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                last_error = exc
                LOGGER.warning(
                    "ADB fallo (%d/%d) en %s: %s",
                    attempt,
                    attempts,
                    " ".join(args),
                    exc,
                )
                if attempt < attempts:
                    time.sleep(0.5)
        raise RuntimeError(f"ADB fallo despues de {attempts} intentos") from last_error

    def connect(self) -> str:
        """Conecta HD-Adb al dispositivo local sin ejecutar acciones en el juego."""
        if not self.config.adb_path.exists():
            raise FileNotFoundError(f"No existe ADB: {self.config.adb_path}")
        command = [str(self.config.adb_path), "connect", self.device]
        last_error: Exception | None = None
        for attempt in range(1, self.config.adb_retries + 1):
            try:
                result = subprocess.run(
                    command,
                    check=True,
                    capture_output=True,
                    timeout=20.0,
                    **hidden_subprocess_kwargs(),
                )
                output = (result.stdout + result.stderr).decode(errors="replace").strip()
                LOGGER.info("Conexion ADB: %s", output or "comando completado")
                return output
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                last_error = exc
                LOGGER.warning(
                    "Conexion ADB fallo (%d/%d): %s",
                    attempt,
                    self.config.adb_retries,
                    exc,
                )
                if attempt < self.config.adb_retries:
                    time.sleep(0.5)
        raise RuntimeError("No se pudo conectar ADB a BlueStacks") from last_error

    def _available(self, device: str) -> bool:
        self.device = device
        try:
            if self.run("get-state", timeout=4, retry=False).stdout.strip() == b"device":
                return True
        except RuntimeError:
            pass
        try:
            self.connect()
            return self.run("get-state", timeout=4, retry=False).stdout.strip() == b"device"
        except RuntimeError:
            return False

    def verify(self, choose: Callable[[list[int]], int | None] | None = None) -> None:
        if not self.config.adb_path.exists():
            raise FileNotFoundError(f"No existe ADB: {self.config.adb_path}")
        preferred = self.device if self._verified else self.config.device
        if not self._available(preferred):
            if self._verified or preferred != "127.0.0.1:5555":
                raise RuntimeError(f"Dispositivo no disponible: {preferred}")
            candidates = [port for port in bluestacks_ports(self.config.bluestacks_conf)
                          if port != 5555 and self._available(f"127.0.0.1:{port}")]
            self.device = preferred
            if not candidates:
                raise RuntimeError("Abre BlueStacks y habilita ADB en la instancia.")
            if len(candidates) == 1:
                port = candidates[0]
            elif choose:
                port = choose(candidates)
                if port not in candidates:
                    raise RuntimeError("Selección de instancia cancelada.")
            else:
                raise RuntimeError(f"Varias instancias activas. Usa --adb-port con uno de {candidates}")
            self.device = f"127.0.0.1:{port}"
        self._verified = True
        LOGGER.info("BlueStacks conectado por ADB: %s", self.device)

    def decode_raw(self, data: bytes) -> np.ndarray:
        width, height = self.config.screen_width, self.config.screen_height
        header = len(data) - width * height * 4
        if header not in (12, 16) or struct.unpack_from("<III", data) != (width, height, 1):
            raise ValueError("Captura RAW incompatible con RGBA 1080x1920")
        rgba = np.frombuffer(data, np.uint8, offset=header).reshape(height, width, 4)
        # Un cuerpo truncado en 4 bytes puede confundirse con la cabecera antigua.
        if header == 12 and rgba[0, 0, 3] != 255:
            raise ValueError("Cabecera RAW ambigua")
        return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)

    def capture_action(self) -> np.ndarray:
        if self.raw_enabled:
            try:
                raw = self.run("exec-out", "screencap", timeout=4.0, retry=False)
                return self.decode_raw(raw.stdout)
            except (ValueError, RuntimeError, cv2.error) as exc:
                LOGGER.warning("Se vuelve a PNG en esta sesión: %s", exc)
                self.raw_enabled = False
        return self.capture()

    def capture(self) -> np.ndarray:
        result = self.run("exec-out", "screencap", "-p")
        image = cv2.imdecode(np.frombuffer(result.stdout, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError("ADB devolvio una captura vacia o ilegible")
        return image

    def benchmark_captures(self, count: int) -> None:
        """Alterna ambos formatos sin enviar comandos de entrada al juego."""
        self.verify()
        self.raw_enabled = True
        times: dict[str, list[float]] = {"PNG": [], "RAW": []}
        for _ in range(count):
            for method, capture in (("PNG", self.capture), ("RAW", self.capture_action)):
                start = time.perf_counter()
                image = capture()
                times[method].append((time.perf_counter() - start) * 1000)
                if not self.raw_enabled:
                    raise RuntimeError("RAW no disponible. El modo rápido usará PNG")
                if image.shape[:2] != (self.config.screen_height, self.config.screen_width):
                    raise RuntimeError("Resolución de captura incompatible")
        for method, samples in times.items():
            LOGGER.info(
                "%s | %d capturas | media %.0f ms | mediana %.0f ms",
                method, count, statistics.mean(samples), statistics.median(samples),
            )

    def tap(self, point: tuple[int, int]) -> None:
        LOGGER.info("tap%s", point)
        if self.shell is not None:
            self.shell.tap(*point)
        else:
            self.run("shell", "input", "tap", str(point[0]), str(point[1]),
                     retry=not self.config.fast_mode)

    def swipe(
        self,
        start: tuple[int, int],
        end: tuple[int, int],
        duration_ms: int,
    ) -> None:
        LOGGER.info("swipe%s -> %s en %d ms", start, end, duration_ms)
        self.run(
            "shell",
            "input",
            "swipe",
            str(start[0]),
            str(start[1]),
            str(end[0]),
            str(end[1]),
            str(duration_ms),
        )

    def back(self) -> None:
        LOGGER.info("Android Back")
        self.run("shell", "input", "keyevent", "4")
