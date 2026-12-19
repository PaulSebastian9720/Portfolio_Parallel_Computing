"""Lectura de resultados y reconstrucción de días completos sin guardar N rutas."""

from dataclasses import dataclass

from src.configuracion import hora_a_minutos
from src.resultados import Acumulador
from src.simulador import simular_dia


def numero(x, decimales=0):
    return f"{x:,.{decimales}f}".translate(str.maketrans(",.", ".,"))


def hora(minutos):
    h, m = divmod(int(minutos), 60)
    return f"{h:02}:{m:02}"


@dataclass(frozen=True)
class Parada:
    vehiculo: str
    cliente: str
    inicio: int
    llegada: int
    fin: int
    incidente: bool

    def estado(self, minuto, limite):
        if minuto < self.inicio:
            return "Pendiente"
        if minuto < self.llegada:
            return "En tránsito"
        if minuto < self.fin:
            return "Descargando"
        return "Puntual" if self.fin <= limite else "Tardía"


def jornada(caso, dia):
    detalle = []
    simular_dia(caso, dia - 1, detalle=detalle)
    paradas = [Parada(*valores) for valores in detalle]
    return {v: [p for p in paradas if p.vehiculo == v] for v in ("V1", "V2")}


def resumen_ruta(ruta, minuto, limite):
    hechas = [p for p in ruta if p.fin <= minuto]
    tarde = sum(p.fin > limite for p in hechas)
    actual = next((p for p in ruta if p.fin > minuto), None)
    estado = actual.estado(minuto, limite) if actual else ("Con retraso" if tarde else "A tiempo")
    return len(hechas), tarde, estado


class Vista:
    """Mantiene separada la última ejecución completa de la reproducción."""

    def __init__(self, caso, resultados, ejemplo=False):
        self.caso = caso
        self.ejemplo = ejemplo
        self.dias = resultados.dias
        self.ind = resultados.indicadores(True)
        self.salida = hora_a_minutos(caso["hora_salida"])
        self.limite = hora_a_minutos(caso["hora_limite"])
        self.filtro = None
        self.seleccionar(1)

    @classmethod
    def muestra(cls, caso):
        # Vista inicial determinista sin cronómetro ni registro experimental.
        datos = Acumulador(caso)
        for i in range(min(10000, caso["dias"])):
            datos.agregar(simular_dia(caso, i))
        return cls(caso, datos, ejemplo=True)

    def seleccionar(self, dia):
        if not 1 <= dia <= self.dias:
            raise ValueError("Día fuera de la ejecución")
        self.dia = dia
        self.rutas = jornada(self.caso, dia)
        self.fin = max(r[-1].fin for r in self.rutas.values())
        self.minuto = self.fin

    @property
    def visibles(self):
        return [self.filtro] if self.filtro else list(self.rutas)

    def indicadores(self):
        vehiculos = self.visibles
        n = self.dias * sum(len(self.rutas[v]) for v in vehiculos)
        tarde = sum(self.ind[v.lower() + "_tardias"] for v in vehiculos)
        costo = len(vehiculos) * self.caso["costo_vehiculo_usd"]
        costo += tarde * self.caso["penalizacion_entrega_tardia_usd"] / self.dias
        return n, tarde, costo

    def barras(self):
        primero = (self.dia - 1) // 10 * 10 + 1
        serie = []
        for d in range(primero, min(primero + 10, self.dias + 1)):
            rutas = jornada(self.caso, d)
            entregas = [p for v in self.visibles for p in rutas[v]]
            tarde = sum(p.fin > self.limite for p in entregas)
            serie.append((d, len(entregas) - tarde, tarde))
        return serie

    def distribucion_entregas(self):
        """Diez intervalos de igual duración en la jornada seleccionada."""
        serie = [0] * 10
        duracion = max(1, self.fin - self.salida)
        for v in self.visibles:
            for parada in self.rutas[v]:
                indice = min(9, 10 * (parada.fin - self.salida) // duracion)
                serie[indice] += 1
        return serie

    def penalizaciones(self):
        """Hasta diez bloques de diez días en la centena visible."""
        inicio = (self.dia - 1) // 100 * 100 + 1
        ultimo = min(inicio + 99, self.dias)
        serie = [0] * ((ultimo - inicio) // 10 + 1)
        for d in range(inicio, ultimo + 1):
            rutas = jornada(self.caso, d)
            tarde = sum(p.fin > self.limite for v in self.visibles for p in rutas[v])
            serie[(d - inicio) // 10] += tarde * self.caso["penalizacion_entrega_tardia_usd"]
        return inicio, ultimo, serie
