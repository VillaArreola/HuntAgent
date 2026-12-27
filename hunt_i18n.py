"""Textos del panel. Los perfiles, el OCR y los registros conservan sus valores originales."""

import re

LANGUAGES = {"es": "Español", "en": "English"}

ENGLISH = {
    "Idioma": "Language",
    "Caza de monstruos": "Monster hunting",
    "El idioma solo se aplicará en esta sesión.": "Language changed for this session only.",
    "Listo para iniciar": "Ready to start",
    "Conexión ADB no comprobada": "ADB connection not checked",
    "Conectar BlueStacks": "Connect BlueStacks",
    "Elegir perfil": "Select profile",
    "Cargar": "Load",
    "Guardar": "Save",
    "Eliminar": "Delete",
    "Caza": "Hunt",
    "Límites y herramientas": "Limits and tools",
    "Nivel": "Level",
    "Meta diaria": "Daily goal",
    "Golpes / baja": "Hits / kill",
    "Lanzas / golpe": "Spears / hit",
    "Sin filtro": "No filter",
    "Distancia": "Distance",
    "Tope RTP": "RTP limit",
    "Catapultas": "Catapults",
    "Caballería + catapultas": "Cavalry + catapults",
    "Todos": "All",
    "Rápido": "Fast",
    "Clásico": "Classic",
    "RTP desde bolsa": "RTP from bag",
    "Una opción al azar cada 3–10 marchas confirmadas": "One random option every 3–10 confirmed marches",
    "Variar toques": "Vary taps",
    "Pausa en formación": "Pause at formation",
    "Visitar ciudad en marcha": "Visit city during march",
    "Mover mapa exterior": "Pan world map",
    "Marchas": "Marches",
    "Búsquedas": "Searches",
    "Con meta diaria, se omiten estos dos límites. Con meta 0 se aplican ambos. "
    "El tope de teletransportes sigue activo. Usa 0 para evitar su consumo.":
        "A daily goal overrides these two limits. Set the goal to 0 to use both. "
        "The teleport limit still applies. Set it to 0 to prevent teleports.",
    "Captura": "Screenshot",
    "Ver errores": "View errors",
    "Borrar registros": "Clear records",
    "{} automáticas · {:.1f} MB": "{} automatic · {:.1f} MB",
    "El cambio de capturas solo se aplicará en esta sesión.": "Screenshot setting changed for this session only.",
    "Limpiar capturas": "Clear screenshots",
    "¿Eliminar {} capturas automáticas? Las manuales y los registros se conservarán.":
        "Delete {} automatic screenshots? Manual screenshots and records will be kept.",
    "{} capturas eliminadas · {:.1f} MB liberados": "{} screenshots deleted · {:.1f} MB freed",
    "Capturas automáticas": "Automatic screenshots",
    "Siempre visible": "Always on top",
    "Tiempo activo": "Active time",
    "Presupuesto": "Budget",
    "Lanzas": "Spears",
    "Stacks de 50K": "50K stacks",
    "Pendiente": "Remaining",
    "Bajas estimadas": "Estimated kills",
    "Promedio / baja": "Average / kill",
    "Lanzas sesión": "Session spears",
    "Lanzas hoy": "Spears today",
    "Total lanzas": "Total spears",
    "Lupa a marcha": "Search to march",
    "Total bajas": "Total kills",
    "Total marchas": "Total marches",
    "Iniciar caza": "Start hunt",
    "Detener seguro": "Stop safely",
    "Reiniciar": "Restart",
    "Continuar": "Continue",
    "Volver al mapa": "Return to map",
    "META DIARIA    /    NIVEL {}": "DAILY GOAL    /    LEVEL {}",
    "{} hoy": "{} today",
    "Sin meta": "No goal",
    "Meta cumplida": "Goal reached",
    "Faltan {}": "{} left",
    "Restan ~{}": "~{} remaining",
    "Meta completa": "Full goal",
    "Tope de marchas": "March limit",
    "RTP automático · hasta {:,} por sesión. Escribe 0 para desactivar.":
        "Auto RTP · up to {:,} per session. Enter 0 to disable.",
    "Tope manual de RTP. Escribe Auto para usar {:,} por sesión.":
        "Manual RTP limit. Enter Auto for up to {:,} per session.",
    "Selecciona un perfil": "Select a profile",
    "El perfil seleccionado es inválido": "Invalid profile",
    "Perfil cargado: {}": "Profile loaded: {}",
    "Guardar perfil": "Save profile",
    "Nombre del perfil:": "Profile name:",
    "Reemplazar perfil": "Replace profile",
    "El perfil '{}' ya existe. ¿Deseas reemplazarlo?": "Profile '{}' already exists. Replace it?",
    "Perfil guardado: {}": "Profile saved: {}",
    "No se pudo guardar": "Could not save",
    "Revisa el log de actividad.": "Check the activity log.",
    "Eliminar perfil": "Delete profile",
    "¿Eliminar el perfil '{}'?": "Delete profile '{}'?",
    "Perfil eliminado: {}": "Profile deleted: {}",
    "{} debe ser un número entero": "{} must be an integer",
    "{} debe ser al menos {}": "{} must be at least {}",
    "Elegir instancia": "Select instance",
    "Puerto ADB de BlueStacks ({})": "BlueStacks ADB port ({})",
    "El agente ya está usando la conexión ADB": "The agent is already using the ADB connection",
    "Espera a que termine la captura diagnóstica": "Wait for the diagnostic screenshot to finish",
    "Conectando a BlueStacks...": "Connecting to BlueStacks...",
    "Comprobando ADB": "Checking ADB",
    "Detén el agente antes de tomar una captura manual": "Stop the agent before taking a manual screenshot",
    "Espera a que termine la conexión ADB": "Wait for the ADB connection to finish",
    "Guardando captura diagnóstica...": "Saving diagnostic screenshot...",
    "Historial de errores": "Error history",
    "Fecha": "Date",
    "Tipo": "Type",
    "Mensaje": "Message",
    "Retirada": "Removed",
    "Sin captura": "No screenshot",
    "Sin errores registrados": "No errors recorded",
    "Golpes por monstruo": "Hits per monster",
    "Lanzas por golpe": "Spears per hit",
    "Cazando nivel {}   ·   {} golpes por baja   ·   Tope de {:,} teleports":
        "Hunting level {}   ·   {} hits per kill   ·   Teleport limit {:,}",
    "Conectando automáticamente...": "Connecting automatically...",
    "Comprobando la pantalla otra vez...": "Checking the screen again...",
    "Deteniendo de forma segura...": "Stopping safely...",
    "Deteniendo para reiniciar...": "Stopping to restart...",
    "Detén el agente antes de borrar los registros": "Stop the agent before clearing records",
    "El registro ya está vacío": "Records are already empty",
    "Se eliminará todo el historial de caza y el conteo volverá a cero.\n\n"
    "Los logs y las capturas no se borrarán. Esta acción no se puede deshacer.\n\n"
    "¿Deseas continuar?":
        "All hunt history will be deleted and counters will reset to zero.\n\n"
        "Logs and screenshots will be kept. This action cannot be undone.\n\nContinue?",
    "No se pudo borrar": "Could not delete",
    "No se pudo eliminar {}:\n{}": "Could not delete {}:\n{}",
    "Registros borrados. El conteo comienza desde cero.": "Records cleared. Counters reset to zero.",
    "Cerrando después de detener de forma segura...": "Closing after a safe stop...",
    "Detenido de forma segura": "Stopped safely",
    "Meta diaria cumplida": "Daily goal reached",
    "Sesión completada": "Session complete",
    "Ejecución detenida. Revisa la actividad.": "Hunt stopped. Check the activity log.",
    "ADB conectado: {}": "ADB connected: {}",
    "ADB no conectado": "ADB disconnected",
    "Conexión fallida: {}": "Connection failed: {}",
    "Captura guardada: {}": "Screenshot saved: {}",
    "Fallo de captura: {}": "Screenshot failed: {}",
    "ATENCIÓN: {}": "ATTENTION: {}",
    "Revisa BlueStacks": "Check BlueStacks",
    "refresco de ciudad": "city refresh",
    "espera de cola": "queue check",
    "teleport ciudad": "city teleport",
    "cerrar Marching Queue": "close Marching Queue",
    "volver a la ficha tras usar war spear": "return to monster details after using War spear",
    "cerrar ficha tras caducidad": "close expired target details",
    "Abre BlueStacks y habilita ADB en la instancia.": "Open BlueStacks and enable ADB for this instance.",
    "Selección de instancia cancelada.": "Instance selection canceled.",
    "ADB devolvio una captura vacia o ilegible": "ADB returned an empty or unreadable screenshot",
    "No se pudo conectar ADB a BlueStacks": "Could not connect ADB to BlueStacks",
    "Otro objetivo caduca antes de llegar. Vuelve al mapa para continuar.":
        "Another target will expire before arrival. Return to the map to continue.",
    "No se confirmó el regreso. Vuelve al mapa y pulsa Continuar.":
        "Could not confirm your return. Go back to the map and press Continue.",
    "Error inesperado en el agente; revisa el log de actividad": "Unexpected agent error. Check the activity log.",
}


def english_detail(text: str) -> str:
    """Traducir avisos del agente sin modificar los datos de diagnóstico."""
    if text in ENGLISH:
        return ENGLISH[text]
    for pattern, template in (
        (r"No existe ADB: (.+)", "ADB not found: {}"),
        (r"Dispositivo no disponible: (.+)", "Device unavailable: {}"),
        (r"No se pudo escribir (.+)", "Could not write {}"),
        (r"No se confirmo (\S+) despues de (\d+) intentos; pantalla=(\S+)",
         "Could not confirm {} after {} attempts. Current screen: {}"),
        (r"Pantalla (\S+) bloquea (.+)", "Screen {} is blocking {}"),
        (r"Selecciona Monstruo Lv(\d+) en la lupa antes de continuar\.",
         "Select Monster Lv{} in the search panel before continuing."),
    ):
        match = re.fullmatch(pattern, text)
        if match:
            return template.format(*(ENGLISH.get(value, value) for value in match.groups()))
    return text


# Plantillas de actividad del panel. Se traducen antes de interpolar los valores.
ACTIVITY = {
    "BlueStacks conectado por ADB: %s": "BlueStacks connected via ADB: %s",
    "swipe%s -> %s en %d ms": "swipe%s -> %s in %d ms",
    "No se pudo leer la configuración de BlueStacks: %s": "Could not read BlueStacks configuration: %s",
    "Canal ADB persistente listo": "Persistent ADB channel ready",
    "Conexion ADB: %s": "ADB connection: %s",
    "Se usará ADB convencional para los toques: %s": "Using standard ADB for taps: %s",
    "ADB fallo (%d/%d) en %s: %s": "ADB failed (%d/%d) on %s: %s",
    "Conexion ADB fallo (%d/%d): %s": "ADB connection failed (%d/%d): %s",
    "Se vuelve a PNG en esta sesión: %s": "Switching to PNG for this session: %s",
    "Hunt Agent %s | %d plantillas verificadas": "Hunt Agent %s | %d templates verified",
    "%s; esperando intervencion desde el panel": "%s. Waiting for input from the panel",
    "Continuando despues de la intervencion manual": "Resuming after manual intervention",
    "Busqueda completada: %d": "Search complete: %d",
    "No se pudo abrir el monstruo con ninguno de los puntos seguros":
        "Could not open the monster at any safe tap point",
    "War spear x50000 poseido: se usara el boton azul en %s":
        "War spear x50000 available. Using the blue button at %s",
    "Use 1 completado; se reintentara Attack": "Used 1 item. Retrying Attack",
    "Ataque enviado y confirmado: %d/%d (el limite cuenta marchas, no muertes)":
        "Attack sent and confirmed: %d/%d (limit counts marches, not kills)",
    "No se confirmo la vista requerida durante %s": "Could not confirm the required view during %s",
    "Refrescando la marcha: entrar y salir de la ciudad":
        "Refreshing the march by entering and leaving the city",
    "Esperando que termine la marcha de caza (maximo %.0f s)":
        "Waiting for the hunt march to finish (up to %.0f s)",
    "Random Teleport reconocido; Use seguro en %s": "Random Teleport detected. Safe Use button at %s",
    "Random Teleport confirmado: %d/%d": "Random Teleport confirmed: %d/%d",
    "No se confirmo el mapa despues del Random Teleport de ciudad":
        "Could not confirm the map after using Random Teleport from the city",
    "Distancia del objetivo: %d km (limite=%d km)": "Target distance: %d km (limit=%d km)",
    "Modo de sesión: %s": "Session mode: %s",
    "Lanzas por marcha: %d | Tope de teleports: %d": "Spears per march: %d | Teleport limit: %d",
    "Configuracion de caza: nivel=%d, marchas_por_monstruo=%d, modo=%s, distancia_maxima=%s, meta_diaria=%s, teleport=%s":
        "Hunt settings: level=%d, marches_per_monster=%d, mode=%s, max_distance=%s, daily_goal=%s, teleport=%s",
    "Lanzas estimadas de sesión: %d | Promedio por baja: %s":
        "Estimated spears this session: %d | Average per kill: %s",
    "Resumen: ataques_enviados=%d, monstruos_sesion=%d, ataques_historicos=%d, monstruos_historicos=%d, teleports=%d, rechazos_distancia=%d, busquedas=%d, items_spear_usados=%d, meta_diaria=%d/%s":
        "Summary: attacks_sent=%d, session_monsters=%d, total_attacks=%d, total_monsters=%d, teleports=%d, distance_rejections=%d, searches=%d, spear_items_used=%d, daily_goal=%d/%s",
    "Marcha %d | opción: %s | próxima selección tras la marcha %d":
        "March %d | option: %s | next selection after march %d",
    "Captura guardada: %s": "Screenshot saved: %s",
    "%s; se detiene": "%s. Stopping",
    "Recuperacion manual: Android Back y nuevo intento": "Manual recovery: Android Back and retry",
    "Cerrando Marching Queue antes de continuar": "Closing Marching Queue before continuing",
    "Ya existe una marcha activa; se espera antes de abrir la lupa":
        "Waiting for the active march before opening search",
    "Radar sin monstruos del nivel seleccionado | aviso=%.3f":
        "No monsters at the selected radar level | notice=%.3f",
    "El juego abrio directamente el inventario War spear":
        "The game opened the War spear inventory directly",
    "La fila de 50K no tiene un Use azul. Se detiene sin tocar Buy and Use ni diamantes":
        "No blue Use button in the 50K row. Stopping without tapping Buy and Use or spending diamonds",
    "La recuperacion regreso al mapa durante el uso de War spear; se reiniciara la busqueda":
        "Returned to the map during War spear recovery. Restarting search",
    "Rendimiento %s | lupa a marcha %.2f s | radar a marcha %.2f s | captura media %.0f ms":
        "Performance (%s) | search to march %.2f s | radar to march %.2f s | average screenshot %.0f ms",
    "Nombre de la marcha: %s": "March name: %s",
    "Vista %s: mapa=%s lista=%d/%d (%d/%d)": "View %s: map=%s ready=%d/%d (%d/%d)",
    "Revisando una ventana antes del refresco": "Checking a window before refreshing",
    "Limite de teleports alcanzado: %d": "Teleport limit reached: %d",
    "Random Teleport no esta visible con un Use azul; se detiene sin hacer scroll ni comprar":
        "Random Teleport with a blue Use button is not visible. Stopping without scrolling or buying",
    "No se reconocio el marcador para centrar My City": "Could not find the marker to center My City",
    "No se confirmo My City despues de tocar el marcador":
        "Could not confirm My City after tapping the marker",
    "No se reconocio el boton Random Teleport de la ciudad":
        "Could not find the city's Random Teleport button",
    "No se reconocio el Use azul del Random Teleport de ciudad":
        "Could not find the blue Use button for the city's Random Teleport",
    "No se pudo leer la distancia del objetivo (OCR=%r); se asume que está cerca y se continúa la caza":
        "Could not read target distance (OCR=%r). Assuming it is nearby and continuing the hunt",
    "Se detiene antes de hacer taps para no perder el historial de caza":
        "Stopping before any taps to preserve hunt history",
    "Meta diaria ya alcanzada: nivel=%d, monstruos=%d/%d":
        "Daily goal already reached: level=%d, monsters=%d/%d",
    "Tiempo activo de caza: %s": "Active hunt time: %s",
    "Monstruo=%s | catapulta fear=%.3f restraint=%.3f | caballeria fear=%.3f | modo=%s | decision=%s":
        "Monster=%s | catapult fear=%.3f restraint=%.3f | cavalry fear=%.3f | mode=%s | decision=%s",
    "Meta diaria alcanzada: nivel=%d, monstruos=%d/%d": "Daily goal reached: level=%d, monsters=%d/%d",
    "Se alcanzo el limite de busquedas sin completar la caza":
        "Search limit reached before completing the hunt",
    "Recurso invalido: %s": "Invalid resource: %s",
    "Estado %s: %s (%d/%d)": "State %s: %s (%d/%d)",
    "%s; se probara otro punto": "%s. Trying another location",
    "Variación | %s | toque %s": "Variation | %s | tap %s",
    "No se encontro la fila final War spear x50000; se detiene":
        "Could not find the last War spear x50000 row. Stopping",
    "El juego regreso al mapa tras confirmar War spear; se reiniciara la busqueda":
        "Returned to the map after confirming War spear. Restarting search",
    "Back regreso al mapa tras usar War spear; se reiniciara la busqueda":
        "Back returned to the map after using War spear. Restarting search",
    "Pausa adicional en formación: %d ms": "Additional formation pause: %d ms",
    "Se alcanzo el limite seguro de items war spear por ataque":
        "Reached the safe limit of War spear items per attack",
    "De vuelta en el mapa. Comprobando la marcha.": "Back on the map. Checking march status.",
    "Marcha activa durante %.0f s; refresco de ciudad %d/%d":
        "March active for %.0f s. City refresh %d/%d",
    "La cola de caza siguio ocupada durante %.0f s; se detiene sin buscar otro monstruo":
        "Hunt queue busy for %.0f s. Stopping without searching for another monster",
    "Random Teleport de ciudad confirmado: %d/%d": "City Random Teleport confirmed: %d/%d",
    "Sin resultados en el radar; se intentara Random Teleport":
        "No radar results. Trying Random Teleport",
    "Objetivo demasiado lejano; se intentara Random Teleport":
        "Target too far away. Trying Random Teleport",
    "Radar confirmado: monstruo Lv%d": "Radar confirmed: monster Lv%d",
    "No se pudo leer el nombre de la marcha confirmada": "Could not read the name of the confirmed march",
    "Oferta de packs reconocida. Cerrando desde el margen exterior.":
        "Pack offer detected. Closing it by tapping outside.",
    "Marcha ocupada: %.0f s | barra=%.3f icono=%.3f": "March busy: %.0f s | bar=%.3f icon=%.3f",
    "Posible cola libre %d/%d | barra=%.3f icono=%.3f": "Queue may be free %d/%d | bar=%.3f icon=%.3f",
    "La cola quedo tapada por otra pantalla; se requiere recuperacion":
        "Another screen is covering the queue. Recovery required",
    "Cola de caza disponible despues de %.1f s": "Hunt queue available after %.1f s",
    "Visita a la ciudad durante la marcha activa": "Visiting the city during the active march",
    "Movimiento del mapa exterior durante la marcha activa":
        "Panning the world map during the active march",
    "Reiniciando el ciclo de caza desde el mapa": "Restarting the hunt cycle from the map",
    "Detencion segura solicitada desde el panel": "Safe stop requested from the panel",
    "Registro de caza borrado desde el panel: %s": "Hunt records cleared from the panel: %s",
    "Captura diagnostica guardada: %s": "Diagnostic screenshot saved: %s",
    "Error inesperado en el agente": "Unexpected agent error",
    "No se pudo conectar BlueStacks": "Could not connect to BlueStacks",
    "No se pudo guardar la captura diagnóstica": "Could not save diagnostic screenshot",
    "No se pudo borrar el registro de caza": "Could not clear hunt records",
    "Registro de caza cargado: %d ataques, %d monstruos historicos":
        "Hunt records loaded: %d attacks, %d total monsters",
    "Registro actualizado: monstruo=%s nivel=%d | marcha=%d/%d | contabilizado=%s | monstruos_historicos=%d":
        "Record updated: monster=%s level=%d | march=%d/%d | counted=%s | total_monsters=%d",
    "Registro de caza listo: 0 ataques, 0 monstruos historicos":
        "Hunt records ready: 0 attacks, 0 total monsters",
    "Registro de caza invalido en %s: %s": "Invalid hunt record in %s: %s",
    "No se pudo guardar el ataque en %s: %s": "Could not save attack to %s: %s",
    "OCR no disponible. Extrae la carpeta tesseract completa junto a HuntAgent.exe.":
        "OCR unavailable. Extract the entire tesseract folder next to HuntAgent.exe.",
    "OCR inglés verificado: %s": "English OCR verified: %s",
    "Fallo del OCR en %s: %s": "OCR failed at %s: %s",
    "No se pudieron cargar los perfiles: %s": "Could not load profiles: %s",
    "No se pudieron guardar los perfiles: %s": "Could not save profiles: %s",
    "No se pudo guardar el registro de error: %s": "Could not save error record: %s",
    "Registro de errores invalido en %s: %s": "Invalid error record in %s: %s",
    "Preferencias ilegibles. Capturas automáticas desactivadas.":
        "Unreadable preferences. Automatic screenshots disabled.",
    "Limpieza de capturas: %d retiradas (%.1f MB)": "Screenshot cleanup: %d removed (%.1f MB)",
    "No se pudo revisar la carpeta de capturas: %s": "Could not check screenshot folder: %s",
    "No se guardó la captura: %s": "Screenshot not saved: %s",
    "No se pudo retirar %s: %s": "Could not remove %s: %s",
    "rápido": "fast",
    "clásico": "classic",
    "solo_catapultas": "catapults_only",
    "caballeria_y_catapultas": "cavalry_and_catapults",
    "todos_los_monstruos": "all_monsters",
    "todos": "all",
    "sin_meta": "no_goal",
    "sin_filtro": "no_filter",
    "bolsa": "bag",
    "ciudad": "city",
    "ATACAR": "ATTACK",
    "pendiente": "pending",
    "omitido": "skipped",
    "SI": "YES",
}
