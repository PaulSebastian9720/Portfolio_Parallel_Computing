"""C1 · Carga y validación del caso (JSON) y de los seis parámetros editables.

Nada del caso (rutas, horarios, costos, rangos) se define aquí: todo se lee
del JSON. Este módulo solo comprueba que lo leído sea coherente.
"""
import copy
import json
import math
import re
from pathlib import Path

# Los seis parámetros que la GUI puede cambiar (guía, sección 6).
PARAMETROS_EDITABLES = (
    "dias",
    "semilla_base",
    "trabajadores",
    "tamano_lote",
    "probabilidad_incidente",
    "demora_incidente_minutos",
)

# Estructura fija del caso de la guía: V1 y V2 con seis clientes cada uno (12 entregas).
VEHICULOS = ("V1", "V2")
PARADAS_POR_VEHICULO = 6

_HORA = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


# ---------------------------------------------------------------- utilidades
def hora_a_minutos(texto, nombre="hora"):
    """Convierte 'HH:MM' en minutos desde medianoche."""
    if not isinstance(texto, str) or not _HORA.match(texto):
        raise ValueError(f"'{nombre}' debe tener formato HH:MM (24 h), pero es {texto!r}.")
    h, m = texto.split(":")
    return int(h) * 60 + int(m)


def _entero(valor, nombre, minimo, estricto=False):
    """Entero >= minimo. Acepta int o texto como '25'; no bool ni 2.5.

    estricto=True (datos del archivo JSON): solo int; rechaza "15" y 15.0, porque
    el simulador usa el valor tal cual y randint exige enteros reales.
    """
    if isinstance(valor, bool):
        raise ValueError(f"'{nombre}' debe ser un número entero.")
    if estricto and not isinstance(valor, int):
        raise ValueError(f"'{nombre}' debe ser un número entero (no texto ni decimal), recibido {valor!r}.")
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, float):
        if not math.isfinite(valor) or valor != int(valor):
            raise ValueError(f"'{nombre}' debe ser un número entero, no {valor!r}.")
        numero = int(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not re.fullmatch(r"[+-]?\d+", texto):
            raise ValueError(f"'{nombre}' debe ser un número entero, no {valor!r}.")
        numero = int(texto)
    else:
        raise ValueError(f"'{nombre}' debe ser un número entero.")
    if numero < minimo:
        raise ValueError(f"'{nombre}' debe ser mayor o igual que {minimo} (recibido {numero}).")
    return numero


def _real(valor, nombre, minimo, maximo, estricto=False):
    """Real finito en [minimo, maximo]. Acepta coma decimal en texto ('0,10').

    estricto=True (archivo JSON): solo int o float, no texto.
    """
    if isinstance(valor, bool):
        raise ValueError(f"'{nombre}' debe ser un número.")
    if estricto and not isinstance(valor, (int, float)):
        raise ValueError(f"'{nombre}' debe ser un número (no texto), recibido {valor!r}.")
    if isinstance(valor, (int, float)):
        numero = float(valor)
    elif isinstance(valor, str):
        try:
            numero = float(valor.strip().replace(",", "."))
        except ValueError:
            raise ValueError(f"'{nombre}' debe ser un número, no {valor!r}.") from None
    else:
        raise ValueError(f"'{nombre}' debe ser un número.")
    if not math.isfinite(numero):
        raise ValueError(f"'{nombre}' debe ser un número finito.")
    if not (minimo <= numero <= maximo):
        raise ValueError(f"'{nombre}' debe estar entre {minimo} y {maximo} (recibido {numero}).")
    return numero


def _texto(valor, nombre):
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"'{nombre}' debe ser un texto no vacío.")
    return valor


# ------------------------------------------------------ parámetros editables
def validar_parametros(valores, estricto=False):
    """Valida y convierte los seis parámetros editables.

    ``valores`` es un diccionario (por ejemplo, con textos de la GUI). Devuelve
    un diccionario nuevo con los mismos nombres del JSON y tipos correctos.
    Claves que no sean de los seis se ignoran. Error -> ValueError.
    ``estricto=True`` se usa para los valores del JSON (sin textos ni decimales
    donde se esperan enteros); la GUI usa el modo normal.
    """
    if not isinstance(valores, dict):
        raise ValueError("Los parámetros deben entregarse como diccionario.")
    faltan = [k for k in PARAMETROS_EDITABLES if k not in valores]
    if faltan:
        raise ValueError("Faltan parámetros: " + ", ".join(faltan) + ".")
    return {
        "dias": _entero(valores["dias"], "dias", 1, estricto),
        "semilla_base": _entero(valores["semilla_base"], "semilla_base", 0, estricto),
        "trabajadores": _entero(valores["trabajadores"], "trabajadores", 1, estricto),
        "tamano_lote": _entero(valores["tamano_lote"], "tamano_lote", 1, estricto),
        "probabilidad_incidente": _real(
            valores["probabilidad_incidente"], "probabilidad_incidente", 0.0, 1.0, estricto),
        "demora_incidente_minutos": _entero(
            valores["demora_incidente_minutos"], "demora_incidente_minutos", 0, estricto),
    }


def combinar_caso(caso, parametros):
    """Devuelve una copia del caso con los parámetros ya validados aplicados.

    No modifica ``caso`` ni ``parametros``. Revalida por seguridad.
    """
    nuevo = copy.deepcopy(caso)
    nuevo.update(validar_parametros(parametros))
    return nuevo


# ------------------------------------------------------------ estructura JSON
def _validar_rutas(rutas):
    if not isinstance(rutas, list) or not rutas:
        raise ValueError("'rutas' debe ser una lista con los vehículos V1 y V2.")
    ids = [r.get("vehiculo_id") if isinstance(r, dict) else None for r in rutas]
    if ids != list(VEHICULOS):
        raise ValueError(
            f"El caso requiere exactamente los vehículos {', '.join(VEHICULOS)} en ese orden; "
            f"el archivo tiene {ids}.")
    vehiculos, clientes, depositos = set(), set(), set()
    for i, ruta in enumerate(rutas, 1):
        if not isinstance(ruta, dict):
            raise ValueError(f"La ruta {i} debe ser un objeto.")
        vid = _texto(ruta.get("vehiculo_id"), f"rutas[{i}].vehiculo_id")
        if vid in vehiculos:
            raise ValueError(f"Vehículo repetido: {vid}.")
        vehiculos.add(vid)
        paradas = ruta.get("paradas")
        if not isinstance(paradas, list) or len(paradas) != PARADAS_POR_VEHICULO:
            n = len(paradas) if isinstance(paradas, list) else 0
            raise ValueError(
                f"El vehículo {vid} debe tener {PARADAS_POR_VEHICULO} paradas; tiene {n}.")
        anterior = None
        for j, p in enumerate(paradas, 1):
            etiqueta = f"{vid}.paradas[{j}]"
            if not isinstance(p, dict):
                raise ValueError(f"{etiqueta} debe ser un objeto.")
            cid = _texto(p.get("cliente_id"), f"{etiqueta}.cliente_id")
            origen = _texto(p.get("origen_id"), f"{etiqueta}.origen_id")
            if cid in clientes:
                raise ValueError(f"Cliente repetido: {cid}.")
            clientes.add(cid)
            if anterior is None:
                depositos.add(origen)
            elif origen != anterior:
                raise ValueError(
                    f"{etiqueta}: el origen debe ser {anterior} (parada anterior), no {origen}.")
            vmin = _entero(p.get("viaje_min_minutos"), f"{etiqueta}.viaje_min_minutos", 0, True)
            vmax = _entero(p.get("viaje_max_minutos"), f"{etiqueta}.viaje_max_minutos", 0, True)
            if vmin > vmax:
                raise ValueError(f"{etiqueta}: viaje_min_minutos no puede superar viaje_max_minutos.")
            anterior = cid
    if len(depositos) != 1:
        raise ValueError("Todos los vehículos deben salir del mismo depósito.")


def _validar_caso(caso):
    if not isinstance(caso, dict):
        raise ValueError("El JSON debe contener un objeto en la raíz.")
    obligatorias = (
        "hora_salida", "hora_limite", "descarga_min_minutos", "descarga_max_minutos",
        "costo_vehiculo_usd", "penalizacion_entrega_tardia_usd",
        "meta_jornadas_puntuales", "rutas", *PARAMETROS_EDITABLES,
    )
    faltan = [k for k in obligatorias if k not in caso]
    if faltan:
        raise ValueError("Al JSON le faltan campos: " + ", ".join(faltan) + ".")
    salida = hora_a_minutos(caso["hora_salida"], "hora_salida")
    limite = hora_a_minutos(caso["hora_limite"], "hora_limite")
    if limite <= salida:
        raise ValueError("'hora_limite' debe ser posterior a 'hora_salida'.")
    dmin = _entero(caso["descarga_min_minutos"], "descarga_min_minutos", 0, True)
    dmax = _entero(caso["descarga_max_minutos"], "descarga_max_minutos", 0, True)
    if dmin > dmax:
        raise ValueError("'descarga_min_minutos' no puede superar 'descarga_max_minutos'.")
    _real(caso["costo_vehiculo_usd"], "costo_vehiculo_usd", 0.0, math.inf, True)
    _real(caso["penalizacion_entrega_tardia_usd"], "penalizacion_entrega_tardia_usd", 0.0, math.inf, True)
    _real(caso["meta_jornadas_puntuales"], "meta_jornadas_puntuales", 0.0, 1.0, True)
    validar_parametros(caso, estricto=True)  # los seis valores por defecto también deben ser válidos
    _validar_rutas(caso["rutas"])


def cargar_caso(ruta):
    """Lee y valida el JSON del caso. Devuelve el diccionario tal cual (mismo orden).

    - Archivo ausente o ilegible -> FileNotFoundError / OSError con mensaje claro.
    - JSON mal formado o datos inválidos -> ValueError con mensaje claro.
    El archivo nunca se modifica.
    """
    ruta = Path(ruta)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el archivo del caso: {ruta}")
    try:
        with ruta.open("r", encoding="utf-8") as f:
            caso = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"El archivo {ruta.name} no es un JSON válido: {e}") from e
    except UnicodeDecodeError as e:
        raise ValueError(f"El archivo {ruta.name} no está en UTF-8: {e}") from e
    _validar_caso(caso)
    return caso
