# CENITEG · Referencias de obras civiles

Para el avance de extracción de tablas, montos generales y descargas ZIP/RAR,
ver [Guía de extracción del avance 7](GUIA_EXTRACCION_AVANCE_7.md).

## Procesamiento de PDFs (29 de octubre de 2026)

La pestaña **Procesar PDFs** permite cargar documentos internos o procesar las
descargas del scraper, conservar texto por página y registrar partidas candidatas
en las tablas de revisión de Silvana. Los documentos se priorizan por términos
de costos; los PDFs sin texto se identifican para posible OCR.

Ver **[GUIA_PROCESAMIENTO_PDF.md](GUIA_PROCESAMIENTO_PDF.md)** para la demo,
los formatos admitidos y las limitaciones. Actualizar dependencias con
`.\.venv\Scripts\python.exe -m pip install -r requirements-mvp.txt`.

Aplicación de escritorio para buscar obras en INFOBRAS y procedimientos en SEACE,
consultar documentos y guardar evidencia para el análisis de costos.

## Avance del 16 de octubre de 2026

- Pestañas INFOBRAS, SEACE y Guardados, integradas con los scrapers de Silvana.
- Búsqueda por término/código en INFOBRAS y por término/año en SEACE.
- Consulta de fichas, listado de documentos y descarga con procedencia y SHA-256.
- Historial local: las fichas y descargas guardadas se pueden abrir sin Internet.
- SQLite: procedimientos, documentos, consultas y versiones de descargas.
- Red y navegador fuera del hilo de la interfaz; progreso y errores visibles.
- Verificación del procedimiento y del documento antes de descargar.

**SEACE consulta la primera página de resultados y documentos.**
**Los montos mostrados son datos de las fuentes; aún no se calculan presupuestos.**
El alcance del piloto requiere metrados, APUs y validación civil.

Al consultar SEACE, la aplicación comprueba que sus scripts y controles estén
listos y que la respuesta corresponda a la búsqueda enviada. Una respuesta
HTTP 403 indica que el portal rechazó una solicitud o recurso; HTTP 429 indica
un límite de consultas. En esos casos muestra el motivo y no guarda una búsqueda
vacía como si fuera un resultado nuevo. La app no omite las validaciones del
portal; se debe comprobar el acceso en el navegador y volver a intentar cuando
esté disponible. Las consultas almacenadas siguen accesibles desde Guardados.

## Abrir en este equipo

Doble clic en `INICIAR_MVP.cmd` desde el Explorador. El entorno y el navegador
están preparados en la copia de trabajo de Oscar.
Ver `PRESENTACION_MVP.md` para el recorrido y los resultados comprobados.

## Preparar otro equipo Windows

1. Descargar el proyecto completo y extraer el ZIP a una carpeta local con
   permiso de escritura. No ejecutar los archivos desde dentro del ZIP.
2. Tener instalado Python 3.10 o superior para Windows, con pip y Tcl/Tk.
3. Con conexión a Internet, ejecutar **`PREPARAR_MVP.cmd`** con doble clic.
   Crea `.venv`, instala los paquetes de `requirements-ocr.txt` (que incluye
   `requirements-mvp.txt`), descarga Chromium y comprueba los componentes.
4. Revisar el resultado. Luego abrir **`INICIAR_MVP.cmd`**.

El archivo de preparación no instala Python ni Tesseract en Windows. Si falta
Tesseract o sus idiomas, muestra un aviso; las búsquedas y los PDFs digitales
siguen disponibles si las comprobaciones del entorno base finalizaron bien.
Para activar el OCR, instalar Tesseract con español (`spa`) y/o inglés (`eng`)
siguiendo su [documentación de instalación](https://tesseract-ocr.github.io/tessdoc/Installation.html).
La app busca Tesseract en PATH y en las ubicaciones habituales de Windows.
Para otra ubicación, definir `TESSERACT_CMD` con la ruta al ejecutable.
La lectura de RAR necesita `tar` con soporte RAR (`bsdtar`); ZIP no necesita
un programa externo.

Para repetir solo el diagnóstico, sin instalar ni descargar paquetes:

```powershell
.\PREPARAR_MVP.cmd --verificar
```

El diagnóstico comprueba las importaciones, las dependencias de Python, el
inicio de Chromium con una página local y una ejecución de OCR en una página
de prueba. No consulta los portales ni modifica los documentos o la base de
datos. La conexión y disponibilidad de INFOBRAS/SEACE se prueban desde la app.

Preparación manual equivalente, desde la raíz del repositorio:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) '.browsers'
.\.venv\Scripts\python.exe -m playwright install chromium
.\INICIAR_MVP.cmd
```

El lanzador usa `datos_locales/` para SQLite, documentos y logs,
y `.browsers/` para Chromium. Esas carpetas y `.venv/` se excluyen de Git.
Los datos de una computadora no se transfieren con el código.

Los comandos de Silvana siguen disponibles. Sin `CENITEG_DATA_DIR`, usan la
ubicación original `%USERPROFILE%\CenitegSolutions\costos_data`.
Para compartir datos con la interfaz de este lanzador:

```powershell
$env:CENITEG_DATA_DIR = Join-Path (Get-Location) 'datos_locales'
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) '.browsers'
```

## Caso piloto y verificaciones

```powershell
# Consultas reales y descargas públicas; guarda resultados para la interfaz.
.\.venv\Scripts\python.exe -m scripts.preparar_caso_piloto --fuente ambas --descargar --bases

# Pruebas locales, sin acceso a portales.
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Ventana temporal; usa el historial real del caso piloto.
.\.venv\Scripts\python.exe -m scripts.verificar_interfaz
```

El caso de captura usa INFOBRAS 507544 y SEACE
`AS-SM-16-2023-OEC/PERPG-GRMOQ-1` (CAMPAMENTOS, 2023).
La relación de alcance entre proyecto y servicio necesita revisión civil;
no se deduce un precio por m² del monto global del servicio.

## Código

- `sistema_costos/ui/references_app.py`: pantallas y cola de tareas de fondo.
- `sistema_costos/services/references_service.py`: búsqueda, consulta y descarga.
- `sistema_costos/database/references_repository.py`: historial y persistencia.
- `sistema_costos/scrapers/`: conectores, con validación antes de descargar.
- `tests/`: versiones, errores y selección de documentos.

Los módulos anteriores de Sodimac, ETL y exportación se conservan.
`requirements.txt` incluye sus dependencias y las del MVP con OCR.
`requirements-mvp.txt` contiene los paquetes mínimos sin OCR;
`requirements-ocr.txt` incluye esos mínimos y los paquetes Python del OCR.
La instalación de paquetes usa el [formato de requisitos de pip](https://pip.pypa.io/en/stable/user_guide/#requirements-files).
Chromium se prepara por separado con el [instalador de navegadores de Playwright](https://playwright.dev/python/docs/browsers).

## Procesamiento documental: avance del 3 de diciembre

La rama `feature/backend-extraccion-documental` parte de
`feature/frontend-recorrido-documentos` de Silvana (1 de diciembre), que incluye
los filtros del 30 de noviembre. Mantiene su navegación y añade estas mejoras:

Antes de publicar el avance, el 4 de diciembre se integró también `main`
(`5e12c0a`), con las mejoras de búsqueda de partidas, ayudas de documentos,
edición de metrado y preparación del botón de exportación de Silvana.
La verificación conjunta aprobó 172 pruebas locales.

Para la revisión del PR del backend se incorporaron después los cambios de los
PR #15 (biblioteca de documentos) y #16 (detalle, contexto y evidencia). Se
conservaron la biblioteca, el desplazamiento vertical y el detalle compartido.
El backend entrega también `procesado_en` para documentos nuevos y registros
anteriores. La verificación conjunta con estos cambios aprobó 210 pruebas.
La base de revisión es `feature/frontend-detalle-contexto-partida`: respeta la
secuencia #15, #16 y, por último, el PR del backend; no implica fusionarlos.

- Reutilización por SHA-256 del contenido, versión del extractor y opciones.
  Reabrir o volver a consultar no repite OCR si la extracción completa ya existe.
  Cada procedencia conserva su documento, obra y selección independientes.
- Guardado transaccional de documento, hallazgos, páginas y resumen. Un error
  durante el guardado revierte la operación; un fallo de OCR no sustituye una
  extracción anterior. Los errores OCR no se guardan como caché completa.
- Reprocesamiento explícito. Conserva revisiones y selecciones. Si una partida
  anterior desaparece, queda con `vigente=0`, se aparta de los hallazgos actuales
  y el estimador impide utilizarla hasta revisar la nueva extracción.
- Lectura de páginas mixtas con cabecera digital corta e imágenes. Conserva
  `texto_pdf` y `texto_ocr` separados. La detección automática es una heurística;
  para otros casos existe el modo `siempre`.
- Reconocimiento de páginas de continuación de la revista COSTO: exige el
  título y dos filas con componentes cuya suma coincide con P.U. (tolerancia
  S/ 0.05). No interpreta cualquier número de una página como precio.
- Más conceptos: presupuesto base/de obra, valor estimado, monto de oferta,
  monto adjudicado, gastos generales, utilidad e IGV. Un porcentaje sin importe
  monetario no se convierte en costo. Un `TOTAL` sin contexto queda en el texto.
- Mano de obra, materiales, equipos y parcial se conservan en campos propios
  cuando las columnas se reconocen. El estimador continúa usando P.U. por
  metrado; no vuelve a sumar componentes que ya están incluidos en P.U.

### Contrato para la interfaz

`ProcesamientoDocumentos.procesar(ruta, ..., reprocesar=False, opciones=None,
progreso=None)` devuelve el resumen existente y añade:

| Campo | Significado |
| --- | --- |
| `desde_cache`, `extraido_en`, `version_extractor`, `tiempo_segundos` | Reutilización, fecha original, versión y tiempo de la consulta |
| `tipos_monto`, `clasificacion` | Conceptos detectados; la clasificación no equivale a validación civil |
| `ocr_incompleto`, `avisos` | Fallos o límites de lectura |
| `contexto_origen` | Origen de obra/año/lugar: texto del documento, metadatos o ingreso manual |
| `hallazgos_anteriores_conservados` | Hallazgos históricos que ya no aparecen en la extracción actual |

Los candidatos incluyen `mano_obra_texto`, `materiales_texto`, `equipos_texto`
y `parcial_texto`. Los valores no encontrados siguen siendo `None`. En páginas,
`metodo` distingue `texto_pdf`, `ocr`, `mixto` y `sin_texto`.
El año procedente de metadatos puede ser el de publicación: no demuestra la
vigencia del precio. La moneda no se completa por ubicación del proyecto.

`progreso(evento)` recibe etapas reales: `lectura`, `ocr`, `pagina_completa`,
`cache` y `guardado`, con página/total cuando corresponda. Está disponible para
que el frontend conecte su indicador; todavía no hay una barra nueva en la UI.
El botón normal recupera el guardado y el estado lo indica. La API
`reprocesar=True`, el método `reprocesar()` del panel y la CLI fuerzan la lectura.

### Procesador independiente

Desde la raíz del repositorio, para probar sin modificar `datos_locales`:

```powershell
.\.venv\Scripts\python.exe -m scripts.procesar_pdf "C:\ruta\presupuesto.pdf" --datos-dir tmp\prueba_pdf --salida tmp\prueba_pdf\resultado.json --incluir-texto --progreso
```

Para repetir la lectura: `--reprocesar`. Opciones OCR: `--modo-ocr auto`,
`siempre` o `nunca`; `--psm 3`, `4`, `6` u `11`; `--dpi 150..400`.
El JSON incluye hallazgos, documento, página y evidencia; con `--incluir-texto`
también se exportan las páginas. El resumen se escribe por stdout y el progreso
por stderr. Los errores de entrada se devuelven como JSON y código de salida 1.

### Comparación de motores

RapidOCR queda como experimento independiente; el motor de la app sigue siendo
Tesseract. RapidOCR también realiza OCR. Sus coordenadas permiten experimentar
con la reconstrucción de filas, pero no resuelven automáticamente cualquier tabla.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr-evaluacion.txt
.\.venv\Scripts\python.exe -m scripts.comparar_ocr "C:\ruta\tabla-marzo-imagen.pdf" --referencia tests\fixtures\referencia_marzo_pagina6.json --salida tmp\comparacion_ocr
```

El experimento compara Tesseract PSM 3/6 con RapidOCR latino sobre la misma
página y resolución. Guarda tiempo, texto, hallazgos y celdas/coordenadas de
RapidOCR. Este último usa una reconstrucción experimental para **dos columnas
de COSTO**; no debe aplicarse sin ajuste a otros documentos.
La primera ejecución puede descargar modelos públicos, sin enviar el PDF.
Las tres filas de referencia son una muestra parcial: acertarlas no demuestra
precisión ni cobertura sobre toda la página. Los PDFs de prueba no se incluyen
en GitHub.

El [registro de validación del 3 de diciembre](docs/validacion_extraccion_2026-12-03.json)
contiene los resultados medidos, el alcance de las pruebas y los pendientes.

Referencias técnicas: [calidad y tablas en Tesseract](https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html)
y [salida con coordenadas de RapidOCR](https://rapidai.github.io/RapidOCRDocs/main/en/install_usage/rapidocr/usage/).

## Validación integrada del 11 de diciembre

La rama `feature/validacion-integrada-pdf` parte de `main` (`1adfe2c`) con los
cambios de Silvana hasta el PR #24. La revisión incluyó servicios reales,
procesos independientes, SQLite aislado y la aplicación en Windows.

El [registro de aceptación](docs/validacion_integrada_2026-12-11.json) distingue
lo comprobado de lo pendiente. El [catálogo de muestras](docs/catalogo_muestras_2026-12-11.json)
identifica archivos, huellas y procedencia. Los PDFs y sus textos de ensayo
permanecen fuera de Git. Las muestras COSTO digital, escaneada y mixta comparten
contenido; no son tres fuentes económicas independientes.

- Se comprobaron trece casos del recorrido de dos documentos: extracción,
  referencia parcial, reinicio entre procesos, consulta sin OCR, selecciones,
  revisiones, reprocesado, errores y cálculo de 2,5 m³ por PEN 607,51 = PEN 1518,78.
- Una muestra mixta con cabecera digital e imagen recuperó las tres filas de
  referencia. Se ampliaron los separadores de celdas OCR de COSTO sin corregir
  los números: siguen siendo obligatorias una unidad identificable y la suma
  de componentes compatible con el precio unitario. La evidencia original se conserva.
- Un escaneo original de INFOBRAS pasó de cero hallazgos a recuperar presupuesto
  total de PEN 258.733,66 en la página 2 y costo directo de PEN 240.123,66 en la 3.
  El extractor acepta ahora importes explícitos dentro de un párrafo, con salto
  de línea o ruido adicional, manteniendo la moneda y el tipo de monto.
- Si una página OCR con señales de resumen económico no produjo hallazgos,
  puede realizar una segunda lectura PSM 3. Se conservan por separado
  `texto_ocr`, `texto_ocr_alternativo`, `psm_ocr` y `psm_ocr_alternativo`.
  Un fallo de esa lectura se informa y no se guarda como extracción completa.
- La fuente de un hallazgo histórico sigue accesible para cotejo. Su condición
  de histórico continúa impidiendo usarlo como precio unitario en el cálculo.
- En Windows se revisaron biblioteca, consulta guardada, cotejo de fuente,
  metrado con coma decimal y reprocesamiento con progreso real.

La referencia del escaneo original está en
`tests/fixtures/referencia_resolucion_infobras.json`. Los gastos generales de
PEN 18.610,00 siguen pendientes: el OCR produjo `18.610.00`, que es ambiguo.
No se inventó el valor ni se completó restando el costo directo al presupuesto.
Las referencias visuales todavía requieren confirmación con el especialista civil.

Para repetir el recorrido controlado, desde la raíz del repositorio:

```powershell
.\.venv\Scripts\python.exe -m scripts.validar_flujo_pdf --digital "C:\ruta\03.-SUMPLEMENTO MARZO 2026.pdf" --escaneado "C:\ruta\tabla-marzo-imagen.pdf" --pagina-digital 6 --salida tmp\nuevo_ensayo_pdf
```

El escaneo de este ensayo es el derivado de la página 6 de COSTO; las filas
esperadas están en `tests/fixtures/referencia_marzo_pagina6.json`. Puede omitirse
`--pagina-digital 6` para recorrer el suplemento completo. La carpeta de salida
debe ser nueva para no sobrescribir una base de ensayo anterior. Se guardan
resumen, diagnósticos y eventos de cada proceso. El ensayo no acredita la
corrección de todas las filas detectadas ni reemplaza la revisión de ingeniería.

La suite local aprobó **368 pruebas**. Las búsquedas reales de «losa + Pataz»,
los nuevos ensayos de SEACE/INFOBRAS y la referencia técnica ampliada siguen pendientes.

## Siguientes validaciones del reparto

1. Ampliar el conjunto de PDFs digitales, escaneados, mixtos y sin costos;
   acordar con el civil más filas y campos de referencia.
2. Revisar los candidatos adicionales de RapidOCR antes de integrarlo en la app.
   Quedan pendientes pruebas de giro, inclinación y contraste de distintos escáneres.
3. Completar formatos APU y tablas que aún no se reconocen; comprobar costos
   generales con porcentajes y sus importes en documentos reales.
4. Completar búsqueda progresiva, descubrimiento de expedientes y comparación
   de partidas con atributos técnicos; no basta una palabra o un monto global.
5. Ampliar los casos del indicador de etapas ya conectado y validar un
   presupuesto por partidas con metrados y alcance revisados por el civil.
