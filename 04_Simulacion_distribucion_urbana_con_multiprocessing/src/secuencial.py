"""Referencia secuencial. Cada llamada a avanzar devuelve el control a la GUI."""

from time import perf_counter

from src.resultados import Acumulador
from src.simulador import simular_dia


class EjecutorSecuencial:
    def __init__(self, caso):
        self.inicio = perf_counter()
        self.caso = caso
        self.resultados = Acumulador(caso)
        self.estado = "ejecutando"
        self.error = None
        self.fin = None

    def avanzar(self):
        if self.estado != "ejecutando":
            return
        # Acotar también por tiempo si el usuario elige un lote muy grande.
        limite = perf_counter() + 0.01
        inicio = self.resultados.dias
        fin = min(inicio + self.caso["tamano_lote"], self.caso["dias"])
        for id_dia in range(inicio, fin):
            try:
                self.resultados.agregar(simular_dia(self.caso, id_dia))
            except Exception as exc:
                self.fin = perf_counter()
                self.estado = "error"
                self.error = f"Error al simular el día {id_dia}: {type(exc).__name__}: {exc}"
                return
            if perf_counter() >= limite:
                break
        if self.resultados.dias == self.caso["dias"]:
            self.fin = perf_counter()
            self.estado = "completa"

    def cancelar(self):
        if self.estado == "ejecutando":
            self.fin = perf_counter()
            self.estado = "cancelada"

    def resumen(self):
        return {
            "estado": self.estado,
            "dias_completados": self.resultados.dias,
            "segundos": (self.fin or perf_counter()) - self.inicio,
            "error": self.error,
            "pids": [],
            "indicadores": self.resultados.indicadores(self.estado == "completa"),
        }
