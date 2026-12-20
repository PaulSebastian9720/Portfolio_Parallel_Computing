# Entorno y protocolo de medición

El 19 de diciembre de 2026 se usó un Mac Apple M5 con 10 núcleos físicos y 10 lógicos, 24 GiB de RAM y macOS 27.2.1 (26B131). CPython 3.12.13 arm64, uv 0.11.32, PySide6 Essentials y shiboken6 6.11.3. Método de inicio `spawn`.

## Ejecuciones de la sección 8

Desde la raíz de la práctica se preparó el entorno con `uv sync --frozen --extra panel`. El comando `.venv/bin/python -m src.mediciones` abrió una sesión nueva de Vía con la ventana real Qt. El lanzador aplicó la configuración y activó los botones del Dashboard. Se ejecutó primero el tamaño de 10.000 días y después el de 100.000. Para cada tamaño se repitió tres veces la secuencia de secuencial, un trabajador y dos trabajadores, una ejecución a la vez. Semilla 2026, lote 100, probabilidad 0,10 y demora de 20 minutos. El archivo del caso conservó su SHA-256 `1a6c3ddaac08762f3dce6af965af742d8ef75c66bc790cb77cf02638d30a821f`.

El motor inicia `time.perf_counter()` al entrar al constructor de cada ejecutor. Incluye la preparación y consolidación, la atención de la ventana durante el cálculo y, en multiproceso, el arranque, envío de lotes, recepción de mensajes y cierre de procesos y colas. En ambos modos se usa un QTimer con intervalo cero y se limita el refresco de progreso a diez veces por segundo más la actualización final. Quedan fuera del tiempo la carga del JSON, el ejemplo inicial, la reconstrucción visual posterior de jornadas, las capturas, las pausas entre ejecuciones, la exportación y las gráficas.

## Verificación

El lanzador contrastó los cinco acumuladores y los nueve indicadores en cada una de las nueve ejecuciones de cada tamaño. Todos coincidieron. Los totales que siguen se registraron al completar la tercera repetición con dos trabajadores.

| Días | Puntuales V1 | Puntuales V2 | Jornadas puntuales | Retraso total (min) | Costo total (USD) |
|---:|---:|---:|---:|---:|---:|
| 10.000 | 59.522 | 58.894 | 8.500 | 17.842 | 1.223.760 |
| 100.000 | 595.085 | 588.959 | 84.838 | 181.315 | 12.239.340 |

El [CSV original](mediciones.csv) contiene 18 filas de datos. El [resumen](resumen.csv) presenta tres tiempos, promedio aritmético, mínimo, máximo y días por segundo (N / promedio). Para cada tamaño se divide el promedio secuencial entre el promedio paralelo y se obtiene el aceleramiento. La eficiencia porcentual es 100 por el aceleramiento dividido entre el número de trabajadores. Se recalcularon las seis filas por separado con tolerancia absoluta de 1e-9. La pantalla de rendimiento muestra la última ejecución completa de cada modo. Para el análisis de las tres repeticiones se usan [tiempos](tiempos.png) y [aceleramiento](aceleramiento.png).

Las [capturas de progreso y cancelación](capturas/) proceden de pruebas funcionales de un millón de días fuera de las 18 mediciones. Los Dashboard, la comparación, el historial y la configuración corresponden a la sesión de medición, una vez detenido el cronómetro. Los registros del historial personal de pruebas del usuario se excluyeron.

La [verificación en copia limpia](validacion_final.txt) incluye instalación con caché local de uv, 95 pruebas, regeneración idéntica del resumen y de las figuras, y apertura y cierre de Vía. Falta repetirla desde el commit que se entregue.
