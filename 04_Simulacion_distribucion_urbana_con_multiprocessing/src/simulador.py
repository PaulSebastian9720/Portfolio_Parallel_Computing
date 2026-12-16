"""Simulación común para el proceso principal y los trabajadores."""

from random import Random

from src.configuracion import hora_a_minutos


def simular_dia(caso, id_dia, *, detalle=None):
    """Solo la reproducción solicita la lista de paradas, fuera del cronómetro."""
    azar = Random(caso["semilla_base"] + id_dia)
    salida = hora_a_minutos(caso["hora_salida"])
    limite = hora_a_minutos(caso["hora_limite"])
    puntuales = []
    tardias = retraso = 0

    for ruta in caso["rutas"]:
        reloj = salida
        a_tiempo = 0
        for parada in ruta["paradas"]:
            # Se conservan los tres sorteos incluso con probabilidad 0 o 1.
            inicio = reloj
            reloj += azar.randint(parada["viaje_min_minutos"], parada["viaje_max_minutos"])
            incidente = azar.random() < caso["probabilidad_incidente"]
            if incidente:
                reloj += caso["demora_incidente_minutos"]
            llegada = reloj
            reloj += azar.randint(caso["descarga_min_minutos"], caso["descarga_max_minutos"])
            if detalle is not None:
                detalle.append((ruta["vehiculo_id"], parada["cliente_id"], inicio,
                                llegada, reloj, incidente))
            if reloj <= limite:
                a_tiempo += 1
            else:
                tardias += 1
                retraso += reloj - limite
        puntuales.append(a_tiempo)

    return {
        "puntuales_v1": puntuales[0],
        "puntuales_v2": puntuales[1],
        "jornadas_puntuales": int(tardias == 0),
        "retraso_min": retraso,
        "costo_usd": (len(puntuales) * caso["costo_vehiculo_usd"]
                      + tardias * caso["penalizacion_entrega_tardia_usd"]),
    }
