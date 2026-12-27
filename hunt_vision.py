"""Reconocimiento visual y OCR de las pantallas de caza."""

from __future__ import annotations

import hashlib
import logging
import os
import json
import re

import cv2
import numpy as np
import pytesseract

from hunt_config import HuntConfig, RADAR_LEVEL_X
from hunt_models import Match, ScreenState
from hunt_process import configure_hidden_tesseract

configure_hidden_tesseract()
LOGGER = logging.getLogger("hunt_agent")

class Vision:
    def __init__(self, config: HuntConfig):
        self.config = config
        self.templates: dict[str, np.ndarray] = {}

    def prepare_ocr(self) -> bool:
        """Probar el motor y el modelo antes de autorizar una sesión."""
        sample = np.full((96, 320), 255, dtype=np.uint8)
        cv2.putText(sample, "12345", (20, 72), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 3, cv2.LINE_AA)
        for path in (self.config.portable_ocr, self.config.tesseract_path):
            data = path.parent / "tessdata"
            if not path.is_file() or not (data / "eng.traineddata").is_file():
                continue
            pytesseract.pytesseract.tesseract_cmd = str(path)
            os.environ["TESSDATA_PREFIX"] = str(data)
            try:
                text = pytesseract.image_to_string(sample, lang="eng", config="--psm 7", timeout=8)
                if text.strip() != "12345":
                    raise RuntimeError("No se pudo leer la muestra")
            except (RuntimeError, OSError, pytesseract.TesseractNotFoundError) as exc:
                LOGGER.warning("Fallo del OCR en %s: %s", path, exc)
                continue
            LOGGER.info("OCR inglés verificado: %s", path)
            return True
        LOGGER.error("OCR no disponible. Extrae la carpeta tesseract completa junto a HuntAgent.exe.")
        return False

    def load(self) -> list[str]:
        """Comprueba cada plantilla del paquete antes de permitir una marcha."""
        root = self.config.assets_dir
        self.templates.clear()
        try:
            manifest = json.loads((root / "templates.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return [f"No se pudo leer el manifiesto de plantillas: {exc}"]
        if not isinstance(manifest, dict) or len(manifest) != 32:
            return ["El manifiesto debe incluir las 32 plantillas"]
        errors = []
        for name, expected in manifest.items():
            if not re.fullmatch("[a-z0-9_]+", name):
                errors.append(f"Nombre de plantilla inválido: {name}")
                continue
            try:
                data = (root / f"{name}.png").read_bytes()
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError("contenido dañado")
                template = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if template is None:
                    raise ValueError("PNG ilegible")
                self.templates[name] = template
            except (ValueError, OSError, cv2.error) as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def find(
        self,
        image: np.ndarray,
        name: str,
        roi: tuple[int, int, int, int] | None = None,
        threshold: float | None = None,
    ) -> Match | None:
        template = self.templates.get(name)
        if template is None:
            return None
        source = image
        offset_x = offset_y = 0
        if roi is not None:
            x1, y1, x2, y2 = roi
            source = image[y1:y2, x1:x2]
            offset_x, offset_y = x1, y1
        if source.shape[0] < template.shape[0] or source.shape[1] < template.shape[1]:
            return None
        result = cv2.matchTemplate(source, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, location = cv2.minMaxLoc(result)
        minimum = self.config.template_threshold if threshold is None else threshold
        if score < minimum:
            return None
        return Match(
            name=name,
            score=float(score),
            x=location[0] + offset_x,
            y=location[1] + offset_y,
            width=template.shape[1],
            height=template.shape[0],
        )

    def find_scaled(
        self,
        image: np.ndarray,
        name: str,
        roi: tuple[int, int, int, int],
        threshold: float = 0.65,
    ) -> Match | None:
        template = self.templates.get(name)
        if template is None:
            return None
        x1, y1, x2, y2 = roi
        source = image[y1:y2, x1:x2]
        best: Match | None = None
        for scale in (1.0, 1.5, 1.65, 1.75, 1.85, 2.0):
            candidate = (
                template if scale == 1.0 else cv2.resize(
                    template, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
                )
            )
            height, width = candidate.shape[:2]
            if source.shape[0] < height or source.shape[1] < width:
                continue
            _, score, _, location = cv2.minMaxLoc(
                cv2.matchTemplate(source, candidate, cv2.TM_CCOEFF_NORMED)
            )
            if score >= threshold and (best is None or score > best.score):
                best = Match(name, float(score), location[0] + x1, location[1] + y1, width, height)
        return best

    def city_teleport_button(self, image: np.ndarray) -> Match | None:
        roi = self.config.city_teleport_dialog_roi
        teleport = self.find_scaled(image, "city_teleport_button", roi)
        enter = self.find_scaled(image, "city_enter_button", roi)
        if teleport is None or enter is None:
            return None
        if teleport.center[0] >= enter.center[0] or abs(teleport.center[1] - enter.center[1]) > 80:
            return None
        return teleport

    def city_teleport_use(self, image: np.ndarray) -> Match | None:
        title = self.find(
            image, "city_teleport_title", (250, 650, 850, 950), threshold=0.65
        )
        use = self.find(
            image, "city_teleport_use", self.config.city_teleport_use_roi,
            threshold=0.72,
        )
        return use if title and use and self.is_blue_button(image, use) else None

    def random_teleport_inventory_use(self, image: np.ndarray) -> Match | None:
        row = self.find(
            image, "random_teleport_row", self.config.random_teleport_row_roi,
            threshold=0.70,
        )
        use = self.find(
            image, "random_teleport_use", self.config.random_teleport_use_roi,
            threshold=0.78,
        )
        if row is None or use is None or row.x > 120:
            return None
        if not (row.y + 110 <= use.center[1] <= row.y + 235):
            return None
        title = pytesseract.image_to_string(
            image[row.y:row.y + 80, 60:620], config="--psm 6"
        ).casefold()
        if not re.search(r"\brandom\s+teleport\b", title):
            return None
        owned = pytesseract.image_to_string(
            image[row.y + 10:row.y + 90, 770:1020], config="--psm 7"
        )
        count = re.search(r"own\s*([\d,]+)", owned, re.IGNORECASE)
        if count is None or int(count.group(1).replace(",", "")) <= 0:
            return None
        return use if self.is_blue_button(image, use) else None

    def score(
        self,
        image: np.ndarray,
        name: str,
        roi: tuple[int, int, int, int],
    ) -> tuple[float, tuple[int, int]]:
        template = self.templates[name]
        x1, y1, x2, y2 = roi
        source = image[y1:y2, x1:x2]
        if source.shape[0] < template.shape[0] or source.shape[1] < template.shape[1]:
            return 0.0, (x1, y1)
        result = cv2.matchTemplate(source, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, location = cv2.minMaxLoc(result)
        return float(score), (location[0] + x1, location[1] + y1)

    def find_all(
        self,
        image: np.ndarray,
        name: str,
        roi: tuple[int, int, int, int],
        threshold: float,
    ) -> list[Match]:
        """Devuelve coincidencias separadas, eliminando picos duplicados."""
        template = self.templates[name]
        x1, y1, x2, y2 = roi
        source = image[y1:y2, x1:x2]
        result = cv2.matchTemplate(source, template, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(result >= threshold)
        candidates = sorted(
            ((float(result[y, x]), int(x + x1), int(y + y1)) for y, x in zip(ys, xs)),
            reverse=True,
        )
        matches: list[Match] = []
        minimum_distance = min(template.shape[:2]) // 2
        for score, x, y in candidates:
            if any(abs(x - item.x) < minimum_distance and abs(y - item.y) < minimum_distance for item in matches):
                continue
            matches.append(
                Match(name, score, x, y, template.shape[1], template.shape[0])
            )
        return matches

    def usable_spear_buttons(self, image: np.ndarray) -> list[Match]:
        """Busca solo botones azules Use; excluye visualmente Buy and Use."""
        matches = self.find_all(
            image,
            "spear_use_button",
            self.config.spear_items_roi,
            threshold=0.78,
        )
        blue_matches: list[Match] = []
        for match in matches:
            if self.is_blue_button(image, match):
                blue_matches.append(match)
        return blue_matches

    def spear_inventory_warning_visible(self, image: np.ndarray) -> bool:
        """Reconoce el segundo aviso pequeno que aparece sobre el inventario."""
        x1, y1, x2, y2 = self.config.spear_inventory_warning_confirm_roi
        crop = image[y1:y2, x1:x2]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        blue_ratio = np.mean(
            (hsv[:, :, 0] >= 85)
            & (hsv[:, :, 0] <= 115)
            & (hsv[:, :, 1] >= 100)
            & (hsv[:, :, 2] >= 70)
        )
        return bool(blue_ratio >= 0.12)

    def spear_50k_visible(self, image: np.ndarray) -> bool:
        """Detecta el icono rojizo de 50K cuando la lista llego al final."""
        x1, y1, x2, y2 = self.config.spear_50k_icon_roi
        crop = image[y1:y2, x1:x2]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        red_ratio = np.mean(
            (hsv[:, :, 0] <= 12)
            & (hsv[:, :, 1] >= 70)
            & (hsv[:, :, 2] >= 60)
        )
        return bool(red_ratio >= 0.10)

    def spear_50k_use_button(self, image: np.ndarray) -> Match | None:
        """Devuelve solamente el Use azul de la fila final de 50K."""
        if not self.spear_50k_visible(image):
            return None
        matches = self.find_all(
            image,
            "spear_use_button",
            self.config.spear_50k_button_roi,
            threshold=0.78,
        )
        blue_matches = [match for match in matches if self.is_blue_button(image, match)]
        return max(blue_matches, key=lambda match: match.center[1], default=None)

    @staticmethod
    def is_blue_button(image: np.ndarray, match: Match) -> bool:
        crop = image[
            match.y : match.y + match.height,
            match.x : match.x + match.width,
        ]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        blue_ratio = np.mean(
            (hsv[:, :, 0] >= 85)
            & (hsv[:, :, 0] <= 115)
            & (hsv[:, :, 1] >= 100)
            & (hsv[:, :, 2] >= 70)
        )
        return bool(blue_ratio >= 0.35)

    def ocr(self, image: np.ndarray) -> str:
        return pytesseract.image_to_string(image, config="--psm 11").strip()

    def monster_name(self, image: np.ndarray) -> str:
        crop = image[540:625, 180:650]
        text = pytesseract.image_to_string(crop, config="--psm 13", timeout=3).strip()
        match = re.search(r"lv\.?\s*\d*\s+([A-Za-z][A-Za-z '\-]+)", text, re.IGNORECASE)
        return match.group(1).strip() if match else text[:40] or "desconocido"

    def monster_distance_km(self, image: np.ndarray) -> tuple[int | None, str]:
        """Lee la etiqueta KM del objetivo centrado antes de abrir su ficha."""
        x1, y1, x2, y2 = self.config.monster_distance_roi
        crop = image[y1:y2, x1:x2]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        enlarged = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        _, thresholded = cv2.threshold(
            gray,
            0,
            255,
            cv2.THRESH_BINARY + cv2.THRESH_OTSU,
        )
        readings: list[str] = []
        # El texto blanco con borde oscuro suele leerse mejor en color. Las
        # variantes procesadas quedan como respaldo para mapas mas claros.
        for candidate, page_mode in (
            (crop, 7),
            (gray, 7),
            (enlarged, 7),
            (thresholded, 7),
            (crop, 13),
        ):
            text = pytesseract.image_to_string(
                candidate,
                config=f"--psm {page_mode}",
            ).strip()
            readings.append(text)
            match = re.search(r"\bKM\s*[.:]?\s*(\d{1,3})\b", text, re.IGNORECASE)
            if match:
                return int(match.group(1)), text
        return None, " | ".join(repr(text) for text in readings)

    def _active_button(
        self, image: np.ndarray, name: str, roi: tuple[int, int, int, int],
    ) -> Match | None:
        match = self.find(image, name, roi)
        if match is None:
            return None
        # La correlación también reconoce botones oscurecidos detrás de un aviso.
        crop = image[match.y:match.y + match.height, match.x:match.x + match.width]
        return match if crop.mean() >= 0.72 * self.templates[name].mean() else None

    def cancel_button(self, image: np.ndarray) -> Match | None:
        cancel = self._active_button(image, "cancel_button", (160, 1150, 530, 1370))
        return cancel if cancel and self.is_blue_button(image, cancel) else None

    def expiry_cancel(self, image: np.ndarray) -> Match | None:
        cancel = self.cancel_button(image)
        if not cancel:
            return None
        try:
            text = pytesseract.image_to_string(
                image[812:975, 205:879], config="--psm 6", timeout=3,
            )
        except (OSError, RuntimeError):
            return None
        text = " ".join(text.casefold().split())
        if all(part in text for part in (
            "march time is greater", "survival time", "proceed with attack",
        )):
            return cancel
        return None

    def radar_selection(self, image: np.ndarray) -> tuple[bool, int | None] | None:
        """El borde dorado identifica la pestaña activa. Nunca inferir Lv1 por defecto."""
        if not self._active_button(image, "search_button", self.config.search_button_roi):
            return None
        if not self.find(image, "monster_tab", (48, 1435, 206, 1580), 0.83):
            return None
        border = image[1440:1570, 49:56]
        if cv2.mean(border)[1] < 140 or cv2.mean(border)[2] < 205:
            return False, None
        handle = self.find(image, "level_handle", (70, 1695, 740, 1810), 0.88)
        if handle is not None:
            for level, x in enumerate(RADAR_LEVEL_X, 1):
                if abs(handle.center[0] - x) <= 13:
                    return True, level
        return True, None

    def quick_state(self, image: np.ndarray, target: ScreenState) -> ScreenState:
        """Sólo autoriza el próximo paso conocido o una excepción verificada."""
        if target is ScreenState.SEARCH:
            if self._active_button(image, "search_button", self.config.search_button_roi):
                return target
        elif target in (ScreenState.MAP, ScreenState.MARCHING):
            visible = (
                self._active_button(image, "go_home_label", (0, 1780, 210, 1920))
                or self._active_button(image, "search_icon", (0, 1100, 180, 1350))
            )
            if visible and not self.find(image, "search_button", self.config.search_button_roi):
                return ScreenState.MARCHING if self.hunt_queue_status(image)[0] else ScreenState.MAP
        elif target in (ScreenState.FORMATION, ScreenState.MONSTER_INFO):
            if self.find(image, "teleport_confirm", self.config.teleport_confirm_roi):
                if target is ScreenState.FORMATION and self.expiry_cancel(image):
                    return ScreenState.EXPIRING_MONSTER
                return ScreenState.UNKNOWN
            if self.find(image, "no_spears_confirm", self.config.no_spears_confirm_roi):
                if target is ScreenState.FORMATION and self.find(
                    image, "no_spears_text", (200, 750, 880, 980),
                ):
                    return ScreenState.NO_SPEARS_WARNING
                return ScreenState.UNKNOWN
            if target is ScreenState.FORMATION:
                if self._active_button(image, "challenge_button", self.config.challenge_button_roi):
                    return target
            elif self._active_button(image, "attack_button", self.config.attack_button_roi):
                return target
        return ScreenState.UNKNOWN

    def classify(self, image: np.ndarray) -> ScreenState:
        # Se revisan primero las ventanas mas especificas.
        notice = self.find(image, "teleport_notice_text", (150, 750, 930, 1050))
        confirm = self.find(image, "teleport_confirm", self.config.teleport_confirm_roi)
        if notice and confirm:
            return ScreenState.TELEPORT_CONFIRM
        if confirm and self.expiry_cancel(image):
            return ScreenState.EXPIRING_MONSTER
        if self.find(image, "no_spears_confirm", self.config.no_spears_confirm_roi):
            return ScreenState.NO_SPEARS_WARNING
        if self.find(image, "spear_inventory_title", (200, 0, 850, 180)):
            return ScreenState.SPEAR_INVENTORY
        if self.find(image, "items_tab_selected", self.config.items_tab_roi):
            return ScreenState.ITEMS_INVENTORY
        if self.find(image, "store_tab_selected", (0, 130, 580, 300)):
            return ScreenState.ITEMS_STORE
        if self.find(image, "challenge_button", self.config.challenge_button_roi):
            return ScreenState.FORMATION
        if self.find(image, "attack_button", self.config.attack_button_roi):
            return ScreenState.MONSTER_INFO
        if self.find(image, "search_button", self.config.search_button_roi):
            return ScreenState.SEARCH
        queue_active, _, _ = self.hunt_queue_status(image)
        if queue_active:
            return ScreenState.MARCHING
        if self.map_visible(image):
            return ScreenState.MAP
        try:
            top_text = pytesseract.image_to_string(
                image[20:160, 150:930],
                config="--psm 7",
            ).casefold()
        except Exception:
            top_text = ""
        if "marching queue" in top_text:
            return ScreenState.MARCH_QUEUE
        # Diagnostico especifico para no confundir Favorites con un mapa.
        header = image[300:500, 300:900]
        try:
            text = pytesseract.image_to_string(header, config="--psm 6").casefold()
        except Exception:
            text = ""
        if "favorite" in text or "favorit" in text:
            return ScreenState.FAVORITES
        return ScreenState.UNKNOWN

    def hunt_queue_status(self, image: np.ndarray) -> tuple[bool, float, float]:
        """Detecta una marcha de caza por cualquiera de sus dos indicadores."""
        timer_score, _ = self.score(image, "march_indicator", (0, 210, 200, 330))
        icon_score, _ = self.score(image, "hunt_queue_icon", (880, 340, 1080, 570))
        active = (
            timer_score >= self.config.queue_indicator_threshold
            or icon_score >= self.config.queue_indicator_threshold
        )
        return active, timer_score, icon_score

    def exterior_ready(self, image: np.ndarray) -> bool:
        """Go Home debe estar activo, sin la lupa ni una ventana encima."""
        home = self._active_button(image, "go_home_label", (0, 1780, 210, 1920))
        return bool(home and home.score >= 0.90
                    and not self.find(image, "search_button", self.config.search_button_roi)
                    and not self.find(image, "attack_button", self.config.attack_button_roi))

    def kingdom_button_visible(self, image: np.ndarray, *, dimmed: bool = False) -> bool:
        """Confirma el botón de regreso sin confundir una ventana con la ciudad."""
        if self.map_visible(image):
            return False
        label = image[1874:1919, 8:180]
        if dimmed:
            peak = float(np.percentile(label, 99))
            if not 35 <= peak <= 195:
                return False
            label = cv2.convertScaleAbs(label, alpha=255 / peak)
        mask = cv2.inRange(label, (160, 185, 185), (255, 255, 255))
        enlarged = cv2.resize(255 - mask, None, fx=2, fy=2)
        crop = cv2.copyMakeBorder(enlarged, 15, 15, 15, 15, cv2.BORDER_CONSTANT, value=255)
        try:
            text = pytesseract.image_to_string(crop, config="--psm 7", timeout=2)
        except (RuntimeError, OSError):
            return False
        return text.strip().casefold() == "kingdom"

    def city_pack_visible(self, image: np.ndarray) -> bool:
        """Tocar fuera solo si se reconoce la oferta y Kingdom queda detrás."""
        if not self.kingdom_button_visible(image, dimmed=True):
            return False
        try:
            offer = pytesseract.image_to_string(
                image[210:1710, 80:1000], config="--psm 11", timeout=3,
            ).casefold()
        except (RuntimeError, OSError):
            return False
        return bool(re.search(r"\b(?:pack|bundle|special offer|limited offer|recharge)\b", offer)
                    or re.search(r"[$€£]\s*\d+[.,]\d{2}\b", offer))

    def map_visible(self, image: np.ndarray) -> bool:
        # La mochila tambien aparece dentro de la ciudad, por lo que no puede
        # usarse para distinguir mapa de ciudad durante un Random Teleport.
        search_icon = self.find(image, "search_icon", (0, 1100, 180, 1350))
        go_home = self.find(image, "go_home_label", (0, 1780, 210, 1920))
        return search_icon is not None or go_home is not None

    def catapult_fear(self, image: np.ndarray) -> tuple[bool, float, float]:
        fear_score, _ = self.score(image, "catapult_fear", self.config.fear_roi)
        restraint_score, _ = self.score(image, "catapult_restraint", self.config.restraint_roi)
        return fear_score >= self.config.catapult_threshold, fear_score, restraint_score

    def cavalry_fear(self, image: np.ndarray) -> tuple[bool, float]:
        score, _ = self.score(image, "cavalry_fear", self.config.cavalry_fear_roi)
        return score >= self.config.catapult_threshold, score

    def no_monsters_visible(self, image: np.ndarray) -> tuple[bool, float]:
        score, _ = self.score(image, "no_monsters_notice", (0, 400, 1080, 580))
        return score >= self.config.template_threshold, score
