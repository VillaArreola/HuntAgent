# Hunt Agent

**v1.2.0 · Windows x64 · BlueStacks 5**

Hunt Agent automatiza la caza de monstruos de nivel 1 a 6 en **Call of Spartan** usando una instancia local de BlueStacks 5. **La caza requiere supervisión.** Si el agente pide una intervención, revisa el juego y usa **Continuar** o **Volver al mapa**. Si se detiene por completo, corrige el problema antes de reiniciar.

Desde el panel puedes elegir el nivel, limitar la distancia y los teletransportes, guardar perfiles y seguir el progreso de la meta diaria.

*Hunt Agent is a Call of Spartan auto hunt bot for BlueStacks 5. It hunts level 1–6 monsters under player supervision.*

![Panel de Hunt Agent durante una sesión simulada de nivel 5](docs/hunt-agent.png)

*Sesión de ejemplo con datos simulados.*

## Primera caza

1. Extrae todo el contenido de `HuntAgent-v1.2.0-Windows.zip` en una carpeta donde puedas escribir. Conserva la carpeta **tesseract** junto al ejecutable.
2. Prepara BlueStacks con los ajustes de la tabla. Abre el juego en el mapa, sin diálogos pendientes.
3. Abre **HuntAgent.exe**. El panel espera a que pulses **Iniciar caza**. El ejecutable incluye Python y las 32 plantillas de reconocimiento.
4. Para probar una sola marcha, usa **Meta diaria 0**, **Marchas 1** en *Límites y herramientas* y **Tope RTP 0**. Revisa el nivel, las tropas y el coste antes de iniciar. La prueba puede gastar lanzas si encuentra un objetivo válido.
5. Usa **Detener seguro** para terminar. Evita controlar la misma instancia desde dos programas a la vez.

| Requisito | Configuración prevista |
| --- | --- |
| Windows 10 u 11 | 64 bits |
| BlueStacks 5 | Resolución vertical de **1080 × 1920** en Android |
| ADB local habilitado | Puerto preferido 5555 con `C:\Program Files\BlueStacks_nxt\HD-Adb.exe` |
| Tesseract OCR en inglés | Incluido en el ZIP. Se prueba con una muestra antes de cazar. |

Si 5555 no responde, el agente consulta los puertos locales de `C:\ProgramData\BlueStacks_nxt\bluestacks.conf`. Si hay varias alternativas disponibles, el panel pide elegir una. **Conectar BlueStacks** muestra el puerto activo. Durante la caza el agente mantiene la misma instancia. En la consola puedes indicar el puerto con `--adb-port 5565`.

La automatización realiza acciones reales en tu cuenta al iniciar la caza. Revisa las reglas del juego y mantén ADB accesible solo desde tu equipo.

## Cómo configurar una sesión

- **Radar**. Si el nivel ya coincide, la barra queda intacta. Para cambiarlo, el agente toca la posición del nivel y comprueba el resultado. Puede hacer un segundo toque de corrección. Si el nivel sigue sin confirmarse, se detiene antes de buscar.
- **Rápido**. Agiliza los toques y el reconocimiento de pantallas. El tiempo de marcha depende del juego. Si las transiciones del emulador son lentas, prueba **Clásico**.
- **Meta diaria**. Con una meta positiva tienen prioridad las bajas estimadas del nivel elegido. Se omiten los topes de marchas y búsquedas. Con meta 0 vuelven a aplicarse ambos. El contador usa el día local y se comparte entre los perfiles de la misma carpeta.
- **Tope RTP**. Limita los teletransportes aleatorios por sesión incluso con meta diaria. Con meta positiva, *Auto* permite hasta la meta multiplicada por los golpes por baja. Escribe **0** para impedir su consumo.
- **Estadísticas**. El gasto estimado suma las lanzas configuradas por marcha confirmada. Las bajas se estiman a partir de los golpes indicados y el promedio de tiempo depende de las bajas estimadas. Ajusta los valores si cambia tu daño.
- **Presupuesto**. Multiplica la meta por los golpes por baja y las lanzas por golpe. La fila **Pendiente** descuenta bajas de hoy del nivel elegido y golpes parciales compatibles. Con meta 0 usa el límite de marchas de la sesión. Los stacks de 50,000 se redondean hacia arriba y el cálculo ignora el inventario disponible. Un coste de 0 desactiva la estimación.
- **Tiempo activo**. Cuenta el tiempo de la sesión, incluidos los viajes de las tropas. Se pausa durante las intervenciones manuales, se congela al terminar y vuelve a cero al iniciar otra caza. El promedio y la estimación restante aparecen a partir de la segunda baja.

Por ejemplo, para 100 bajas de nivel 5 a 3 golpes de 5,194 lanzas necesitas **1,558,200 lanzas (32 stacks)**. Tras 40 bajas completas quedan **934,920 lanzas (19 stacks)**.

| Ejemplo | Golpes por baja | Lanzas por golpe | Gasto estimado por baja |
| --- | ---: | ---: | ---: |
| Nivel 3 | 1 | 2.190 | 2.190 |
| Nivel 5 | 2 | 5.194 | 10.388 |
| Nivel 5 | 3 | 5.194 | 15.582 |

## Opciones de navegación

En la pestaña **Caza** puedes activar estas opciones por separado en modo Rápido o Clásico. Ambas empiezan desactivadas, también al cargar un perfil anterior. Guarda el perfil para conservarlas. Si modificas una sesión en curso, usa **Reiniciar** para aplicar los cambios.

- **Variar clics y tiempos** (`--randomize-actions`) desplaza cada toque permitido hasta 3 píxeles por eje y añade de 0 a 80 ms a la espera calculada. Se aplica a la lupa, Buscar, la ficha del monstruo y la navegación por la ciudad y la mochila. El nivel, los ataques y las confirmaciones de gasto conservan sus puntos exactos. Con `--debug` el registro incluye el punto y la espera adicional.
- **Visitar ciudad en marcha** (`--visit-city`) da un 25 % de probabilidad de visita por marcha propia mientras el agente espera tropas. Solo entra si detecta la marcha activa y el botón **Go Home**. En la mitad de las visitas desplaza la vista 80 píxeles dentro de la ciudad. Si no reconoce **Kingdom** en inglés, interrumpe la caza. Al volver al mapa exige dos lecturas de cola libre. Una visita puede retrasar la siguiente búsqueda si las tropas regresan mientras el agente está dentro de la ciudad.

## Capturas, privacidad y actualizaciones

En [Límites y herramientas](docs/almacenamiento.png) puedes ver el espacio ocupado, desactivar **Capturas automáticas** o usar **Limpiar capturas**. Al abrir el panel y después de cada guardado se conservan las últimas **10 capturas de error y 20 de depuración**. La depuración se activa con `--debug`. La limpieza respeta las capturas manuales y el texto del historial de errores.

| Datos junto al ejecutable | Uso |
| --- | --- |
| `perfiles_caza.json` y `preferencias.json` | Perfiles y preferencia de capturas |
| `registro_caza.csv` y `registro_errores.csv` | Estadísticas e historial de errores |
| `capturas_caza/manual/` | Imágenes guardadas con el botón Captura |
| `logs/` | Diagnóstico con rotación de hasta tres archivos de 5 MiB, incluido el activo |

Para actualizar, cierra Hunt Agent y extrae el ZIP completo en la misma carpeta. Para migrar a otra carpeta, copia allí los JSON y CSV de la tabla que quieras conservar. Puedes guardar tus capturas manuales por separado. Evita compartir tu carpeta de uso diario, ya que las imágenes y los registros pueden identificar tu cuenta.

## Preguntas frecuentes

**¿El panel indica que ADB está desconectado?** Comprueba que BlueStacks está abierto y que ADB está habilitado. Pulsa **Conectar BlueStacks** y revisa que el puerto corresponda a tu instancia.

**¿Falla la comprobación de OCR?** Extrae de nuevo la carpeta **tesseract** completa. Si falta o falla, Hunt Agent también prueba `C:\Program Files\Tesseract-OCR\tesseract.exe` con su modelo inglés.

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

La compilación usa Tesseract x64 5.5.0.20241111 de UB Mannheim instalado en `C:\Program Files\Tesseract-OCR`. Puedes indicar otra carpeta de origen con `-TesseractDir`. Solo se empaquetan los archivos aprobados en `assets/ocr-windows.json` tras comprobar sus hashes. Al cambiar de versión revisa las dependencias DLL, el modelo inglés, los hashes y los avisos de terceros.

El script ejecuta las pruebas, comprueba las plantillas, compila con PyInstaller y valida el ZIP y su SHA-256 en una carpeta temporal. Verifica el OCR portable y simula una actualización con datos de prueba. Los avisos de terceros se incluyen en `tesseract/licenses/NOTICE.txt`.
