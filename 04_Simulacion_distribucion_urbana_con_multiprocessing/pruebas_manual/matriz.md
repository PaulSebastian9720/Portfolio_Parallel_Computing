# Práctica 04 · Matriz de validación

**Corte del 20 de diciembre de 2026 · 16 verificadas.** Los estados describen evidencia, no puntos de la rúbrica.

La sección 7 permite pruebas automáticas o procedimientos reproducibles. Para V2 a V6 usamos pruebas del motor con el JSON original o cambios en memoria. Esto permite verificar los cálculos sin depender de la interfaz. La interfaz evaluada es Vía con Qt. V15 se verificó desde una copia limpia del [commit evaluado](https://github.com/PaulSebastian9720/Portfolio_Parallel_Computing/commit/55b1cd824dfa9759c4ab944a6e9293c117df8725).

- [95 pruebas en una copia local limpia](../resultados/validacion_final.txt) y [pruebas de Vía](../pruebas/test_panel.py).
- [Entorno y protocolo](../resultados/entorno.md) y [capturas](../resultados/capturas/).

## Modelo y equivalencia

| ID · guía | Procedimiento | Resultado esperado | Resultado observado | Estado |
|---|---|---|---|---|
| V1 · §7.1 | Fijar los minutos de una ruta pequeña. Ver cálculo A. | Las 12:00 cuentan como puntual. El retraso se acumula y cada tardanza cuesta USD 15. | Dos puntuales y dos tardías. Tres minutos de retraso, media de 0,75 min y costo de USD 150. | Verificada |
| V2 · §2 | Interceptar las llamadas al generador real del día 0 en los dos extremos de probabilidad. | 12 secuencias de viaje, incidente y descarga en orden V1, V2. | Coincidieron las 36 llamadas, sus rangos y el orden en cada caso. Semilla 2026. | Verificada |
| V3 · §7.2 | Usar 10 000 días, lote 100, semilla 2026 y el JSON original en secuencial y con 1 y 2 trabajadores. | Cinco acumuladores iguales, tolerancia absoluta de 1e-9 en los promedios. | En los tres modos hubo 59 522 y 58 894 entregas puntuales por ruta, 8 500 jornadas puntuales, 17 842 min acumulados y USD 1 223 760. Coincidieron los indicadores. | Verificada |
| V4 · §7.3 | Observar los envíos del coordinador real y contrastar los tres modos con 23 días y lote 10. | Tres lotes de 10, 10 y 3. Cubrir los días 0 a 22 una vez. | Los rangos fueron 0–9, 10–19 y 20–22. Hubo 271 puntuales y 5 tardías, 276 en total. Se registraron 18 jornadas puntuales, 92 min de retraso y USD 2 835. | Verificada |
| V5 · §7.4 | Día 0 con probabilidad 0. Ver cálculo B. | Ningún tramo recibe demora. | 12 puntuales, 0 min de retraso y USD 120. Esto describe el día de prueba. | Verificada |
| V6 · §7.4 | Repetir el día 0 con probabilidad 1. | Añadir 20 min por tramo, 120 por ruta. | 8 puntuales y 4 tardías. Retraso total de 265 min y costo de USD 180. | Verificada |
| V16 · §5 | Probar 100 jornadas controladas con 94, 95 y 96 jornadas puntuales. En cada día fallido solo llega tarde un pedido. | La meta se alcanza desde 95 jornadas, independientemente del porcentaje por entrega. | La decisión fue no, sí y sí, aunque en los tres casos más del 99 % de las entregas fue puntual. Con ejecución incompleta la meta quedó sin evaluar. | Verificada |

**Pruebas** · [Simulación](../pruebas/test_simulacion.py) para V1, V2, V5, V6 y V16. [Motor](../pruebas/test_motor.py) para V3 y V4, en especial `test_equivalencia` y `test_reparto_de_23_dias`. [Trabajadores](../pruebas/test_trabajador.py) para el lote corto y los identificadores recibidos.

### A. Reloj y penalización calculados a mano

En `test_limite_inclusivo_y_reinicio_del_reloj` se reemplazan las rutas **solo en memoria**. Los rangos fijos obligan a sortear el mismo mínimo y máximo. Se usa un minuto de descarga, sin incidentes. El límite está a 240 minutos de las 08:00.

| Vehículo y parada | Hora inicial | Viaje + descarga | Fin | Retraso | Recargo |
|---|---|---:|---|---:|---:|
| V1 · 1 | 08:00 | 239 + 1 | 12:00 | 0 min | USD 0 |
| V1 · 2 | 12:00 | 0 + 1 | 12:01 | 1 min | USD 15 |
| V1 · 3 | 12:01 | 0 + 1 | 12:02 | 2 min | USD 15 |
| V2 · 1 | 08:00 | 239 + 1 | 12:00 | 0 min | USD 0 |

El segundo vehículo parte con reloj propio. El promedio incluye las entregas sin retraso, por lo que (0 + 1 + 2 + 0) / 4 = 0,75 min. El costo es 2 × 60 + 2 × 15 = USD 150.

### B. Mismos sorteos, dos probabilidades extremas

Para el día 0, sumar viajes y descargas en el orden del archivo da los siguientes minutos desde la salida. Con probabilidad 1 se añaden 20 × número de parada al reloj acumulado de cada vehículo.

| Ruta | Viajes | Descargas | Fin sin incidentes | Fin con incidente en cada tramo |
|---|---|---|---|---|
| V1 | 16, 20, 18, 18, 23, 19 | 18, 11, 19, 19, 17, 10 | 34, 65, 102, 139, 179, 208 | 54, 105, 162, 219, 279, 328 |
| V2 | 29, 16, 17, 21, 16, 25 | 14, 20, 13, 15, 18, 15 | 43, 79, 109, 145, 179, 219 | 63, 119, 169, 225, 279, 339 |

Con todos los incidentes, las últimas dos entregas de cada ruta pasan de 240 min. Sus retrasos suman 39 + 88 + 39 + 99 = 265 min. El costo es 120 + 4 × 15 = USD 180.

## Control, errores y cierre

| ID · guía | Procedimiento | Resultado esperado | Resultado observado | Estado |
|---|---|---|---|---|
| V7 · §7.4 | Cancelar tras observar avance en una ejecución de un millón de jornadas. | Conservar días completos, excluir la ejecución de la comparación y no evaluar la meta. | En tres pruebas gráficas previas quedaron 8 904, 9 400 y 10 419 días. La cantidad varía. Se verificó el estado cancelado y la exclusión. | Verificada |
| V8 · §7.4 | Ingresar días 0 y abc, semilla −1, trabajadores 0, lote vacío, probabilidad 1,5 y demora −3. | Identificar el campo y evitar el inicio. | Los siete valores fueron rechazados. La prueba gráfica previa verificó que no se llamó al motor. | Verificada |
| V9 · §7.4 | Cerrar con los dos trabajadores activos y comprobar `active_children()` al terminar. | Estado cerrado, sin hijos vivos. | La última prueba gráfica registró PID 4765 y 4766 con código 0. Se confirmó el cierre sin hijos activos. | Verificada |
| V10 · §4 | Simular error de cálculo, fallo al iniciar el segundo hijo, salida abrupta y lotes duplicados, ausentes o incompletos. | Notificar error, cerrar los hijos y no informar éxito. | El motor rechazó todos los casos. Detectó el código 7 de la salida abrupta y permitió reiniciar tras recibir un resumen inválido. | Verificada |
| V11 · §6 | Iniciar con archivo ausente, JSON truncado y objeto vacío en un directorio temporal. Sustituir ventana y diálogo por dobles de prueba. | Avisar antes de iniciar el bucle gráfico y conservar el original. | Los tres casos activaron un aviso específico, cerraron la raíz y devolvieron código 1. El original quedó idéntico byte a byte. | Verificada |
| V12 · §6 | Comprobar repintado, interacción y movimiento de la ventana definitiva durante trabajo activo. | La ventana responde, el progreso cambia y se puede cancelar. | La prueba en Qt movió y redimensionó la ventana mientras avanzaba la barra. Se canceló con 27.600 días en secuencial y 29.000 en paralelo. Ambas conservaron los días completos y quedaron sin hijos activos. Ver las capturas de avance y cancelación. | Verificada |

**Pruebas** · [Arranque](../pruebas/test_arranque.py), [configuración](../pruebas/test_configuracion.py), [motor](../pruebas/test_motor.py), [controles](../pruebas/test_interfaz.py) e [integración](../pruebas/test_integracion_gui.py). Se repitió la suite completa con el panel final.

## Reproducibilidad y experimentos

| ID · guía | Procedimiento | Resultado esperado | Resultado observado | Estado |
|---|---|---|---|---|
| V13 · §8 | Revisar el CSV oficial por tamaño, modo, trabajadores y repetición. | 18 filas completas, 20 columnas, 3 repeticiones por combinación y resultados equivalentes por tamaño. | Se validaron las 18 filas de [mediciones.csv](../resultados/mediciones.csv), 20 columnas, seis grupos de tres y equivalencia exacta de indicadores y acumuladores por tamaño. | Verificada |
| V14 · §8 | Recalcular las métricas a partir de las filas oficiales y cruzarlas con el informe. | Coincidencia de los tres tiempos, promedio, extremos, rendimiento, aceleramiento y eficiencia. | Se recalcularon las seis filas de [resumen.csv](../resultados/resumen.csv) con diferencias inferiores a 1e-9. Las 6 filas (tres tiempos, promedio, mínimo, máximo, días/s, S y E) se contrastaron con el texto de Practica04_Revisada.pdf, tablas 2 y 3, con el redondeo indicado. | Verificada |
| V15 · §10 | Repetir las instrucciones del README desde una copia sin entorno previo y luego desde el commit evaluado. | Instalación, pruebas y arranque siguiendo las instrucciones. | Se extrajo el commit 55b1cd8 con `git archive` y se instaló con `uv sync --offline --frozen --extra panel` desde la caché local. Pasaron 95 pruebas con Python 3.12.13. Vía abrió y cerró correctamente. El resumen y ambas gráficas fueron idénticos byte a byte. | Verificada |

El ensayo de instalación usó el intérprete ya disponible en la Mac. No verifica una descarga en otra máquina. La huella del caso consta en el entorno de medición. Los tiempos de la suite de pruebas no son mediciones del simulador.
