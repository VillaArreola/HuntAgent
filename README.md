# Hunt Agent

**v1.0.0 · Windows x64 · BlueStacks 5**

Hunt Agent automatiza la caza de monstruos de nivel 1 a 6 en **Call of Spartan** usando una instancia local de BlueStacks 5. **La v1.0.0 requiere supervisión.** Si un error o una alerta detiene la sesión, te alertara para que soluciones y reinicies la caza. El objetivo de la próxima versión es agregar un manejo de erroes para que automaticamente pueda reiniciar la caza.

Desde el panel puedes elegir el nivel, limitar la distancia y los teletransportes, guardar perfiles y seguir el progreso de la meta diaria.

*Hunt Agent is a Call of Spartan auto hunt bot for BlueStacks 5. It hunts level 1–6 monsters under player supervision.*

![Panel de Hunt Agent durante una sesión simulada de nivel 5](docs/hunt-agent.png)

*Sesión de ejemplo con datos simulados.*

## Primera caza

1. En **Releases** descarga `HuntAgent-v1.0.0-Windows.zip`. Los archivos **Source code** sirven para desarrollar. Extrae el ZIP en una carpeta donde puedas escribir.
2. Prepara BlueStacks y Tesseract con los ajustes de la tabla. Abre el juego en el mapa, sin diálogos pendientes.
3. Abre **HuntAgent.exe**. El panel espera a que pulses **Iniciar caza**. El ejecutable incluye Python y las 32 plantillas de reconocimiento.
4. Para probar una sola marcha, usa **Meta diaria 0**, **Marchas 1** en *Límites y herramientas* y **Tope RTP 0**. Revisa el nivel, las tropas y el coste antes de iniciar. La prueba puede gastar lanzas si encuentra un objetivo válido.
5. Usa **Detener seguro** para terminar. Evita controlar la misma instancia desde dos programas a la vez.

| Requisito | Configuración prevista |
| --- | --- |
| Windows 10 u 11 | 64 bits |
| BlueStacks 5 | Resolución vertical de **1080 × 1920** en Android |
| ADB local habilitado | `127.0.0.1:5555` con `C:\Program Files\BlueStacks_nxt\HD-Adb.exe` |
| Tesseract OCR con idioma inglés | `C:\Program Files\Tesseract-OCR\tesseract.exe` |

La automatización realiza acciones reales en tu cuenta al iniciar la caza. Revisa las reglas del juego y mantén ADB accesible solo desde tu equipo.

## Cómo configurar una sesión

- **Radar**. Al iniciar la caza se seleccionan monstruos y se comprueba el nivel. No hace falta hacer una búsqueda manual previa.
- **Rápido**. Agiliza los toques y el reconocimiento de pantallas. El tiempo de marcha depende del juego. Si las transiciones del emulador son lentas, prueba **Clásico**.
- **Meta diaria**. Con una meta positiva tienen prioridad las bajas estimadas del nivel elegido. Se omiten los topes de marchas y búsquedas. Con meta 0 vuelven a aplicarse ambos. El contador usa el día local y se comparte entre los perfiles de la misma carpeta.
- **Tope RTP**. Limita los teletransportes aleatorios por sesión incluso con meta diaria. Con meta positiva, *Auto* permite hasta la meta multiplicada por los golpes por baja. Escribe **0** para impedir su consumo.
- **Estadísticas**. El gasto estimado suma las lanzas configuradas por marcha confirmada. Las bajas se estiman a partir de los golpes indicados y el promedio de tiempo depende de las bajas estimadas. Ajusta los valores si cambia tu daño.

| Ejemplo | Golpes por baja | Lanzas por golpe | Gasto estimado por baja |
| --- | ---: | ---: | ---: |
| Nivel 3 | 1 | 2.190 | 2.190 |
| Nivel 5 | 2 | 5.194 | 10.388 |
| Nivel 5 | 3 | 5.194 | 15.582 |

## Capturas, privacidad y actualizaciones

En [Límites y herramientas](docs/almacenamiento.png) puedes ver el espacio ocupado, desactivar **Capturas automáticas** o usar **Limpiar capturas**. Al abrir el panel y después de cada guardado se conservan las últimas **10 capturas de error y 20 de depuración**. La depuración se activa con `--debug`. La limpieza respeta las capturas manuales y el texto del historial de errores.

| Datos junto al ejecutable | Uso |
| --- | --- |
| `perfiles_caza.json` y `preferencias.json` | Perfiles y preferencia de capturas |
| `registro_caza.csv` y `registro_errores.csv` | Estadísticas e historial de errores |
| `capturas_caza/manual/` | Imágenes guardadas con el botón Captura |
| `logs/` | Diagnóstico con rotación de hasta tres archivos de 5 MiB, incluido el activo |

Para actualizar, cierra Hunt Agent y reemplaza **HuntAgent.exe** en la misma carpeta. Para migrar a otra carpeta, copia allí los JSON y CSV de la tabla que quieras conservar. Puedes guardar tus capturas manuales por separado. Evita compartir tu carpeta de uso diario, ya que las imágenes y los registros pueden identificar tu cuenta.

## Preguntas frecuentes

**¿El panel indica que ADB está desconectado?** Comprueba que BlueStacks está abierto, que ADB está habilitado y que el puerto de la instancia coincide con la tabla. Pulsa **Conectar BlueStacks**.

**¿No reconoce el radar?** Comprueba la resolución de Android, cierra ventanas superpuestas y vuelve al mapa. Puedes guardar una captura manual con la caza detenida y consultar **Ver errores**.

**¿Por qué aparece “Retirada” en un error?** La imagen ya se eliminó por la política de almacenamiento. El registro de texto sigue disponible.

## Desarrollo y compilación

Entorno probado con Python 3.14 de 64 bits y PowerShell en Windows. Desde la raíz del proyecto ejecuta

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_hunt*.py"
.\.venv\Scripts\python.exe hunt_agent.py --check-assets
```

Con BlueStacks abierto puedes comprobar el reconocimiento y medir las capturas sin enviar toques al juego.

```powershell
.\.venv\Scripts\python.exe hunt_agent.py --dry-run --fast --no-captures
.\.venv\Scripts\python.exe hunt_agent.py --benchmark-captures 5
```

Abre el panel desde el código con `.\.venv\Scripts\pythonw.exe Iniciar_Caza.pyw`. Para generar una distribución cambia `VERSION` en `hunt_config.py` cuando corresponda, cierra el ejecutable y ejecuta

```powershell
.\build_hunt_exe.ps1
```

El script ejecuta las pruebas, comprueba las plantillas, compila con PyInstaller y valida el ZIP en una carpeta temporal. También simula una actualización con datos de prueba. Para publicar una versión en GitHub Releases, adjunta el ZIP de `dist/` y su archivo `.sha256`. El ZIP contiene únicamente **HuntAgent.exe** y **LEEME.txt**.
