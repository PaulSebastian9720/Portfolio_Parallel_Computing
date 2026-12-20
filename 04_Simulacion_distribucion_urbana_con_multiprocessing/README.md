# Práctica 04 · Simulación de distribución urbana con multiprocessing

Aplicación en Python con interfaz PySide6 (Qt) que estima, mediante simulación Monte Carlo, el porcentaje de entregas puntuales, la frecuencia de jornadas completamente puntuales y el costo promedio diario de una distribución urbana ficticia en Cuenca (2 vehículos, 12 clientes). Compara una ejecución **secuencial** con una **multiproceso** (`multiprocessing.Process`, `Queue`, `Event`, contexto `spawn`).

## Instalación y ejecución

Se probó en macOS con Apple Silicon y [uv](https://docs.astral.sh/uv/). Se usa Python 3.12.13 con Tkinter disponible para el módulo compartido de registros. El extra `panel` instala PySide6 Essentials y shiboken6 6.11.3 según `uv.lock`. Desde la carpeta de la práctica ejecuta

```bash
uv sync --frozen --extra panel
.venv/bin/python -m src.panel
```

En sesiones posteriores también se puede abrir con `uv run --frozen --extra panel python -m src.panel`. La versión anterior con Tkinter se conserva en `src.main`.

## Uso del panel Vía

1. El Dashboard abre con un ejemplo de hasta 10.000 días. Solo se registran las ejecuciones iniciadas con los botones.
2. En Configuración edita días, semilla, trabajadores, lote, probabilidad y demora. Pulsa **Aplicar cambios** y vuelve al Dashboard. La selección dura mientras la aplicación esté abierta. Los resultados anteriores se conservan hasta completar un cálculo nuevo. El JSON original se mantiene intacto.
3. **Secuencial** y **Multiproceso** usan la configuración aplicada. Si se pulsa uno desde Configuración, se validan directamente los campos visibles. Los trabajadores solo intervienen en multiproceso. **Cancelar** conserva los días completados y excluye la ejecución de la comparación y de la evaluación de la meta.
4. Elige V1 o V2 para filtrar y **Toda la flota** para volver. El mosaico verde distribuye las entregas en diez intervalos de la jornada seleccionada. El naranja muestra penalizaciones por bloques de hasta diez días de la centena visible. Al pasar el cursor se ven los datos. Los indicadores numéricos resumen todos los días.
5. **Rendimiento** compara el último resultado completo por modo y escenario. **Historial → Exportar CSV** guarda los registros de la sesión.

## Experimento de la sección 8

Consulta los [18 registros](resultados/mediciones.csv), el [resumen de seis grupos](resultados/resumen.csv), las gráficas de [tiempo](resultados/tiempos.png) y [aceleramiento y eficiencia](resultados/aceleramiento.png) y las [capturas](resultados/capturas/). El [entorno](resultados/entorno.md) detalla el protocolo. El resumen usa los tres tiempos por grupo.

- Para regenerar solo el resumen y las dos figuras desde el CSV, ejecuta `.venv/bin/python -m src.analisis`.
- Para repetir el experimento en una copia separada sin `resultados/mediciones.csv`, ejecuta `.venv/bin/python -m src.mediciones` en una sesión gráfica. Deja que termine sin intervenir. El lanzador se detiene si el CSV ya existe o si cambia la huella del caso.

## Pruebas
```bash
.venv/bin/python -m unittest discover -s pruebas -v
```
La suite completa requiere una sesión gráfica y crea procesos reales mediante `spawn`. Los procedimientos manuales están en `pruebas_manual/matriz.md`.

Para comprobar el motor y los datos sin abrir ventanas, ejecuta desde la raíz:

```bash
.venv/bin/python -m unittest -v pruebas.test_arranque pruebas.test_configuracion pruebas.test_exportacion pruebas.test_simulacion pruebas.test_trabajador pruebas.test_motor pruebas.test_interfaz.TestLogicaPura
```

Esta selección sigue necesitando que Python pueda importar Tkinter. El [registro de la validación](resultados/pruebas_sin_ventana.txt) y la [matriz de casos](pruebas_manual/matriz.md) distinguen las pruebas funcionales de las mediciones oficiales.

## Estructura
| Ruta | Contenido |
| --- | --- |
| `src/configuracion.py` | Carga y validación del JSON y de los seis parámetros |
| `src/simulador.py` | `simular_dia`: una jornada con ambos vehículos (`random.Random(semilla_base + id_dia)`) |
| `src/resultados.py` | `Acumulador`: totales e indicadores |
| `src/secuencial.py` | `EjecutorSecuencial`: referencia, en bloques cortos para no congelar la GUI |
| `src/paralelo.py` | `CoordinadorParalelo`: procesos, colas, evento, centinelas, cierre |
| `src/trabajador.py` | `ejecutar_trabajador`: destino de cada `Process` |
| `src/motor.py` | `Motor`: fachada que usa la interfaz |
| `src/interfaz.py` | Ventana Tkinter |
| `src/exportacion.py` | CSV de la sección 8 |
| `src/panel/` | Panel principal de Vía, vistas de rutas y componentes Qt |
| `src/main.py` | Entrada de la versión previa en Tkinter |
| `src/analisis.py` | Comprobación del CSV, métricas y gráficas |
| `src/mediciones.py` | Lanzador de las 18 ejecuciones en una sesión gráfica independiente |
| `pruebas/` | Pruebas automatizadas |
| `resultados/` | Entorno, mediciones, tablas, gráficas y capturas |
| `informe/diagramas/` | Diagramas de clases y de procesos (se regeneran con `.venv/bin/python informe/generar_diagramas.py`) |

## Diseño en breve
- Un **día** es un escenario independiente: se genera en el proceso que lo calcula a partir de `semilla_base + id_dia`, por lo que el resultado no depende del trabajador, del lote ni del PID.
- El proceso principal reparte **lotes** `(id_lote, inicio, fin)` por una `Queue` de tareas; cada trabajador devuelve **un resumen por lote** por la `Queue` de resultados. La cancelación es cooperativa (`Event`, consultado entre jornadas); el fin normal usa un centinela `None` por trabajador y `join()` tras drenar los mensajes. No se usan `Pool`, hilos ni `terminate()` como procedimiento normal.
- La interfaz Qt programa consultas al motor mediante `QTimer` con intervalo cero. Durante el cálculo actualiza los indicadores como máximo 10 veces por segundo y vuelve a actualizarlos al finalizar.

Diagramas: [`informe/diagramas/diagrama_clases.png`](informe/diagramas/diagrama_clases.png) y [`informe/diagramas/diagrama_procesos.png`](informe/diagramas/diagrama_procesos.png).

### Por qué se separan las responsabilidades

`Motor` presenta los mismos controles para los dos modos y evita iniciar dos ejecuciones simultáneas. `EjecutorSecuencial` calcula bloques cortos para devolver el control a la ventana. `CoordinadorParalelo` administra procesos y verifica cada lote. Ambos reutilizan `simular_dia` y `Acumulador`. Así, los porcentajes se calculan a partir de totales globales, incluso si el último lote tiene menos días. Las funciones que recibe un proceso se definen a nivel de módulo para que el intérprete iniciado con `spawn` pueda importarlas sin recibir componentes gráficos.

Una alternativa sería repartir las jornadas en grupos fijos por trabajador. Se eligió una cola de lotes porque permite que el primero que termina tome más días. A cambio, el programa debe enviar mensajes, comprobar identificadores y consolidar resultados. La semilla por jornada permite cambiar el reparto sin cambiar el escenario.

## Entorno de medición
Ver `resultados/entorno.md`.
