"""C1P · Proceso trabajador del modo multiproceso.

``ejecutar_trabajador`` es el destino (target) de cada ``Process``. No contiene
lógica Monte Carlo: recibe ``simular_dia`` (función importable que aporta el
simulador) y solo reparte, acumula, informa y obedece la cancelación.

Protocolo (DECISIONES.md):
- Tarea = (id_lote, inicio, fin) -> días ``range(inicio, fin)``. ``None`` = centinela.
- Mensajes = dicts con ``tipo`` y ``pid``:
    "lote"   + id_lote, dias_completados, totales (suma por clave de simular_dia)
    "error"  + id_lote (o None), detalle
    "salida" + motivo  (siempre se envía, en ``finally``)
- El trabajador no toca la GUI ni cierra las colas del proceso principal.
"""
import os
import queue
import traceback

# Cuánto espera tareas.get() antes de volver a mirar el evento de cancelación.
ESPERA_SEGUNDOS = 0.1


def _acumular(totales, dia):
    if not isinstance(dia, dict):
        raise TypeError(f"simular_dia debe devolver un diccionario, no {type(dia).__name__}")
    for clave, valor in dia.items():
        totales[clave] = totales.get(clave, 0) + valor


def ejecutar_trabajador(caso, tareas, resultados, cancelar, simular_dia):
    """Consume lotes de ``tareas`` hasta recibir el centinela o la cancelación."""
    pid = os.getpid()
    id_lote = None
    motivo = "centinela"
    try:
        while True:
            if cancelar.is_set():                 # se revisa también entre lotes
                motivo = "cancelada"
                break
            try:
                tarea = tareas.get(timeout=ESPERA_SEGUNDOS)   # espera acotada, sin empty()/qsize()
            except queue.Empty:
                continue                          # sin tareas: volver a mirar el evento
            if tarea is None:                     # centinela: fin normal
                break

            id_lote, inicio, fin = tarea
            totales = {}
            completados = 0
            for id_dia in range(inicio, fin):
                if cancelar.is_set():             # cancelación cooperativa entre jornadas
                    break
                _acumular(totales, simular_dia(caso, id_dia))
                completados += 1

            if completados > 0:                   # lote completo o parcial por cancelación
                resultados.put({
                    "tipo": "lote", "pid": pid, "id_lote": id_lote,
                    "dias_completados": completados, "totales": totales,
                })
            id_lote = None
            if completados < fin - inicio:        # se interrumpió: no tomar más lotes
                motivo = "cancelada"
                break
    except Exception as exc:                      # informar por mensaje; no morir en silencio
        motivo = "error"
        resultados.put({
            "tipo": "error", "pid": pid, "id_lote": id_lote,
            "detalle": f"{type(exc).__name__}: {exc}",
            "traza": traceback.format_exc(),
        })
    finally:
        resultados.put({"tipo": "salida", "pid": pid, "motivo": motivo})
