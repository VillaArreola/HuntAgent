# Hunt Agent

[English guide](README-EN.md) · [English quick start](README-EN.txt) · [Guía rápida en español](LEEME.txt)

**v1.3.3 · Windows x64 · BlueStacks 5**

Hunt Agent automatiza la caza de monstruos de nivel 1 a 6 en **Call of Spartan** usando una instancia local de BlueStacks 5. **La caza requiere supervisión.** Si el agente pide una intervención, revisa el juego y usa **Continuar** o **Volver al mapa**. Si se detiene por completo, corrige el problema antes de reiniciar.

Desde el panel puedes elegir el nivel, limitar la distancia y los teletransportes, guardar perfiles y seguir el progreso de la meta diaria.

*Hunt Agent is a Call of Spartan auto hunt bot for BlueStacks 5. It hunts level 1–6 monsters under player supervision.*

*To switch to English, select **English** from the **Idioma** menu at the top right. Hunt Agent remembers your choice. [View the English panel with an 18 km limit](docs/hunt-agent-en.png).*

## Primera caza

**Solo tienes que abrir `HuntAgent.exe`.** El ZIP incluye Python, las 32 plantillas y Tesseract. No necesitas instalar nada adicional ni abrir ningún archivo dentro de `tesseract`.

1. Haz clic derecho en `HuntAgent-v1.3.3-Windows.zip` y elige **Extraer todo**. Elige una carpeta donde puedas escribir y deja la carpeta `tesseract` junto a `HuntAgent.exe`.
2. Abre BlueStacks 5 con ADB activado. Sigue la [guía visual de BlueStacks](#guía-visual-de-bluestacks). Deja Call of Spartan en inglés, en el mapa y sin ventanas superpuestas. Para la primera prueba, abre solo la instancia que quieras usar.
3. En la carpeta extraída, haz doble clic en **HuntAgent.exe**. El panel espera tu orden. Para comprobar la conexión sin iniciar una caza, pulsa **Conectar BlueStacks** y revisa el puerto.
4. Para probar como máximo una marcha, configura **Meta diaria 0** y **Tope RTP 0** en **Caza**. En **Límites y herramientas**, configura **Marchas 1**. Revisa el nivel y las tropas. La prueba puede gastar lanzas y usar objetos de lanzas del inventario.
5. Pulsa **Iniciar caza**. Hunt Agent conecta ADB y comprueba automáticamente Tesseract y las plantillas antes de cazar. Supervisa el juego y pulsa **Detener seguro** para terminar. Evita controlar la misma instancia desde dos programas a la vez.

![Panel de Hunt Agent durante una sesión simulada de nivel 5](docs/hunt-agent.png)

*Sesión de ejemplo con datos simulados. La captura muestra una meta de 100, distinta de la prueba de una marcha.*

| Requisito | Configuración prevista |
| --- | --- |
| Windows 10 u 11 | 64 bits |
| BlueStacks 5 | Pantalla **1920 × 1080** en horizontal a **240 DPI**. Captura del juego en vertical de **1080 × 1920**. |
| ADB local habilitado | Puerto preferido 5555 con `C:\Program Files\BlueStacks_nxt\HD-Adb.exe` |
| Tesseract OCR en inglés | Incluido en el ZIP. Se prueba con una muestra antes de cazar. |

Si 5555 no responde, el agente consulta los puertos locales de `C:\ProgramData\BlueStacks_nxt\bluestacks.conf`. Si hay varias alternativas disponibles, el panel pide elegir una. **Conectar BlueStacks** muestra el puerto activo. Durante la caza el agente mantiene la misma instancia. En la consola puedes indicar el puerto con `--adb-port 5565`.

La automatización realiza acciones reales en tu cuenta al iniciar la caza. Revisa las reglas del juego y mantén ADB accesible solo desde tu equipo.

## Guía visual de BlueStacks

Abre **Settings** en la instancia que vas a usar. Estas tres capturas muestran la configuración del equipo de referencia.

### 1. Pantalla

En **Display**, selecciona **Landscape**, **1920 × 1080** y **240 DPI (Medium)**. La captura muestra el cursor de BlueStacks y la escala de interfaz al **100 %**. Guarda los cambios y reinicia BlueStacks si te lo pide.

![Display con resolución horizontal de 1920 × 1080, densidad de 240 DPI y escala al 100 %](assets/Display_resolution.png)

### 2. Perfil de teléfono

En **Phone**, el equipo de referencia usa **Choose a predefined profile → Samsung Galaxy S22** y **Network provider → TMOBILE**. BlueStacks advierte que cambiar el perfil elimina datos del sistema Android. Si tu instancia ya funciona, puedes conservar su perfil.

![Phone con el perfil Samsung Galaxy S22 y el proveedor TMOBILE](assets/Phone_setting.png)

### 3. Conexión ADB

En **Advanced**, activa **Android Debug Bridge (ADB)**. En la captura aparece **127.0.0.1:5555**. Si tu instancia muestra otro puerto, compruébalo con **Conectar BlueStacks**. Las dos opciones de **Input debugging** están activadas en el ejemplo y sirven para visualizar los toques y la posición del puntero.

![Advanced con ADB en 127.0.0.1:5555 y las dos opciones de depuración de entrada activadas](assets/ADB_setting.png)

**Comprueba la orientación antes de cazar.** Con Call of Spartan abierto en el mapa y el agente detenido, pulsa **Límites y herramientas → Captura**. Revisa el PNG en `capturas_caza/manual/`. Aunque la pantalla base de BlueStacks esté en horizontal, la imagen que recibe el agente debe medir **1080 píxeles de ancho por 1920 de alto**.

## Cómo configurar una sesión

- **Idioma / Language**. Elige **Español** o **English** en la esquina superior derecha. El cambio es inmediato y se conserva al cerrar. El idioma del juego y el OCR se mantienen igual.
- **Distancia / Distance**. Elige **Sin filtro**, **10 km**, **15 km**, **18 km** o **20 km**. El límite incluye el valor elegido. Con 15 km, un objetivo a 15 km pasa el filtro y uno a 16 km se descarta. Si el OCR no puede leer la distancia, el agente considera que el objetivo está cerca.

- **Radar**. Si el nivel ya coincide, la barra queda intacta. Para cambiarlo, el agente toca la posición del nivel y comprueba el resultado. Puede hacer un segundo toque de corrección. Si el nivel sigue sin confirmarse, se detiene antes de buscar.
- **Rápido**. Agiliza los toques y el reconocimiento de pantallas. El tiempo de marcha depende del juego. Si las transiciones del emulador son lentas, prueba **Clásico**.
- **Meta diaria**. Con una meta positiva tienen prioridad las bajas estimadas del nivel elegido. Se omiten los topes de marchas y búsquedas. Con meta 0 vuelven a aplicarse ambos. El contador usa el día local y se comparte entre los perfiles de la misma carpeta.
- **Tope RTP**. Limita los teletransportes aleatorios por sesión incluso con meta diaria. Con meta positiva, *Auto* permite hasta la meta multiplicada por los golpes por baja. Escribe **0** para impedir su consumo.
- **Estadísticas**. El gasto estimado suma las lanzas configuradas por marcha confirmada. Las bajas se estiman a partir de los golpes indicados y el promedio de tiempo depende de las bajas estimadas. Ajusta los valores si cambia tu daño.
- **Presupuesto**. Multiplica la meta por los golpes por baja y las lanzas por golpe. La fila **Pendiente** descuenta bajas de hoy del nivel elegido y golpes parciales compatibles. Con meta 0 usa el límite de marchas de la sesión. Ambas filas muestran la cantidad exacta de stacks de 50,000 lanzas. Por ejemplo, **27.8 stacks** equivalen a 27 stacks completos y 40,000 lanzas adicionales. El cálculo ignora el inventario disponible. Un coste de 0 desactiva la estimación.
- **Tiempo activo**. Cuenta el tiempo de la sesión, incluidos los viajes de las tropas. Se pausa durante las intervenciones manuales, se congela al terminar y vuelve a cero al iniciar otra caza. El promedio y la estimación restante aparecen a partir de la segunda baja.

Por ejemplo, para 100 bajas de nivel 5 a 3 golpes de 5,194 lanzas necesitas **1,558,200 lanzas (31.164 stacks)**. Tras 40 bajas completas quedan **934,920 lanzas (18.6984 stacks)**.

| Ejemplo | Golpes por baja | Lanzas por golpe | Gasto estimado por baja |
| --- | ---: | ---: | ---: |
| Nivel 3 | 1 | 2.190 | 2.190 |
| Nivel 5 | 2 | 5.194 | 10.388 |
| Nivel 5 | 3 | 5.194 | 15.582 |

## Opciones de navegación

En **Caza** puedes activar cuatro opciones por separado en modo Rápido o Clásico. Todas empiezan desactivadas. Los perfiles de la versión 1.2 con la variación habilitada activan las dos primeras. El movimiento exterior requiere activación explícita. Guarda el perfil para conservar los ajustes y usa **Reiniciar** para aplicarlos durante una sesión.

Las cuatro opciones comparten **un intervalo aleatorio de 3 a 10 marchas confirmadas**. Al cumplirse el intervalo, el agente elige una sola opción entre las activadas y sortea el siguiente intervalo. Por ejemplo, si salen 3, 5 y 10, las selecciones ocurren tras las marchas 3, 8 y 18. Las búsquedas fallidas, los teletransportes y las marchas de otras sesiones no cuentan. Cada sesión empieza de cero.

| Opción | Cuándo se aplica si sale elegida | Qué cambia |
| --- | --- | --- |
| Variar toques (`--randomize-actions`) | Siguiente búsqueda | Hasta 3 píxeles por eje en un único toque de la lupa, Buscar o la ficha del monstruo. |
| Pausa en formación (`--vary-formation`) | Siguiente intento de ataque | De 0 a 80 ms adicionales antes de comprobar la selección de equipo. |
| Visitar ciudad en marcha (`--visit-city`) | Durante la espera de esa marcha | Entra y sale sin mover la vista interior. |
| Mover mapa exterior (`--pan-map`) | Durante la espera de esa marcha | Desplaza el mapa exterior 80 píxeles hacia la izquierda o la derecha. |

Si falta la pantalla necesaria, se omite la opción sin acumularla ni sustituirla. Para visitar la ciudad o mover el mapa se requiere una marcha activa y **Go Home** disponible. Se conservan los puntos exactos del radar y de las confirmaciones de gasto, las dos comprobaciones de cola libre y el refresco independiente para marchas atascadas.

Después de reconocer **Kingdom**, la visita añade de 0 a 80 ms antes de tocar la salida. La carga y la comprobación visual llevan tiempo adicional. Si aparece una promoción reconocida, se toca fuera del anuncio. El agente comprueba la pantalla antes de repetir el toque y pide intervención si no puede confirmar el regreso. Si las tropas regresan durante la visita, la próxima búsqueda puede demorarse.

## Capturas, privacidad y actualizaciones

Para empezar desde cero, detén la caza y pulsa **Borrar registros** junto a **Reiniciar**. Al confirmar se elimina todo el historial de caza de la carpeta, incluido el progreso diario de todos los perfiles. Los perfiles, las capturas y el historial de errores se conservan.

En [Límites y herramientas](docs/almacenamiento.png) puedes ver el espacio ocupado, desactivar **Capturas automáticas** o usar **Limpiar capturas**. Al abrir el panel y después de cada guardado se conservan las últimas **10 capturas de error y 20 de depuración**. La depuración se activa con `--debug`. La limpieza respeta las capturas manuales y el texto del historial de errores.

| Datos junto al ejecutable | Uso |
| --- | --- |
| `perfiles_caza.json` y `preferencias.json` | Perfiles, idioma del panel y preferencia de capturas |
| `registro_caza.csv` y `registro_errores.csv` | Estadísticas e historial de errores |
| `capturas_caza/manual/` | Imágenes guardadas con el botón Captura |
| `logs/` | Diagnóstico con rotación de hasta tres archivos de 5 MiB, incluido el activo |

Para actualizar, cierra Hunt Agent y extrae el ZIP completo en la misma carpeta. Para migrar a otra carpeta, copia allí los JSON y CSV de la tabla que quieras conservar. Puedes guardar tus capturas manuales por separado. Evita compartir tu carpeta de uso diario, ya que las imágenes y los registros pueden identificar tu cuenta.

## Preguntas frecuentes

**¿El panel indica que ADB está desconectado?** Comprueba que BlueStacks está abierto, que ADB está habilitado y que existe `C:\Program Files\BlueStacks_nxt\HD-Adb.exe`. Hunt Agent busca el programa en esa ruta fija. Pulsa **Conectar BlueStacks** y revisa que el puerto corresponda a tu instancia.

**¿Falla la comprobación de OCR?** Extrae de nuevo la carpeta **tesseract** completa. Si falta o falla, Hunt Agent también prueba `C:\Program Files\Tesseract-OCR\tesseract.exe` con su modelo inglés.

**¿No reconoce el radar?** Comprueba la resolución de Android, cierra ventanas superpuestas y vuelve al mapa. Puedes guardar una captura manual con la caza detenida y consultar **Ver errores**.

**¿Por qué aparece “Retirada” en un error?** La imagen ya se eliminó por la política de almacenamiento. El registro de texto sigue disponible.

## Desarrollo y compilación

Esta sección es para quienes quieran modificar el código o crear el ZIP. Si descargaste el ZIP de Windows, ya tienes lo necesario.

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
