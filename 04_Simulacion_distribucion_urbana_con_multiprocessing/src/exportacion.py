"""C3 · Exportación de las ejecuciones a CSV (guía, sección 8).

Cada registro es un diccionario plano (lo arma la interfaz): los seis
parámetros, modo, repeticion, dias_completados, segundos, estado y los
indicadores. La exportación ocurre fuera del cronómetro de las mediciones.
"""
import csv
import os
import tempfile
from pathlib import Path

# Orden de columnas: tamaño, modo, trabajadores, lote, semilla, probabilidad, demora,
# repetición, días completados, segundos, estado y luego los indicadores.
COLUMNAS = (
    "dias", "modo", "trabajadores", "tamano_lote", "semilla_base",
    "probabilidad_incidente", "demora_incidente_minutos", "repeticion",
    "dias_completados", "segundos", "estado",
    "entregas_puntuales_pct", "jornadas_puntuales_pct", "retraso_promedio_min",
    "costo_promedio_usd", "v1_puntuales_pct", "v1_tardias",
    "v2_puntuales_pct", "v2_tardias", "cumple_meta",
)
# Obligatorias en todo registro; "trabajadores" puede ir vacío (secuencial) y los
# indicadores pueden faltar (ejecución cancelada sin días o con error).
OBLIGATORIAS = tuple(c for c in COLUMNAS[:11] if c != "trabajadores")
MODOS = ("secuencial", "multiproceso")


def _celda(valor):
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return valor            # csv escribe float con repr(): sin pérdida de precisión


def _validar(registro, i):
    if not isinstance(registro, dict):
        raise ValueError(f"El registro {i} debe ser un diccionario.")
    faltan = [c for c in OBLIGATORIAS if registro.get(c) is None]
    if faltan:
        raise ValueError(f"Al registro {i} le faltan campos: {', '.join(faltan)}.")
    if registro["modo"] not in MODOS:
        raise ValueError(f"Registro {i}: modo no válido {registro['modo']!r}.")
    if registro["modo"] == "multiproceso" and registro.get("trabajadores") in (None, ""):
        raise ValueError(f"Registro {i}: el modo multiproceso requiere 'trabajadores'.")


def exportar_csv(ruta, registros):
    """Escribe los registros en ``ruta`` (UTF-8, coma, punto decimal). Devuelve las filas escritas.

    Escribe en un archivo temporal y lo renombra al final: si algo falla, el archivo
    anterior queda intacto. Errores: ValueError (datos) u OSError (ruta/permiso).
    """
    registros = list(registros)
    for i, r in enumerate(registros, 1):
        _validar(r, i)
    destino = Path(ruta)
    if not destino.parent.is_dir():
        raise FileNotFoundError(f"No existe la carpeta de destino: {destino.parent}")
    fd, temporal = tempfile.mkstemp(dir=destino.parent, prefix=".exp_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            escritor = csv.writer(f)
            escritor.writerow(COLUMNAS)
            for r in registros:
                escritor.writerow([_celda(r.get(c)) for c in COLUMNAS])
        os.replace(temporal, destino)
    except BaseException:
        if os.path.exists(temporal):
            os.unlink(temporal)
        raise
    return len(registros)
