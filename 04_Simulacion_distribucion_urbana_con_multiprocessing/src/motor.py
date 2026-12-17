"""Punto de entrada compartido por la interfaz y las pruebas de integración."""

from src.paralelo import CoordinadorParalelo
from src.secuencial import EjecutorSecuencial


class Motor:
    def __init__(self):
        self.ejecucion = None
        self.cerrando = False

    def iniciar(self, modo, caso):
        if self.cerrando or (self.ejecucion and self.ejecucion.fin is None):
            raise RuntimeError("No se puede iniciar otra ejecución en este momento.")
        if modo == "secuencial":
            self.ejecucion = EjecutorSecuencial(caso)
        elif modo == "multiproceso":
            self.ejecucion = CoordinadorParalelo(caso)
        else:
            raise ValueError(f"Modo desconocido: {modo}")

    def consultar(self):
        if self.ejecucion is None:
            return dict(estado="cerrado" if self.cerrando else "listo",
                        dias_completados=0, segundos=0, error=None, pids=[], indicadores={})
        self.ejecucion.avanzar()
        resumen = self.ejecucion.resumen()
        if self.cerrando:
            resumen["estado"] = "cerrado" if self.ejecucion.fin is not None else "cerrando"
        return resumen

    def cancelar(self):
        if self.ejecucion:
            self.ejecucion.cancelar()

    def cerrar(self):
        self.cerrando = True
        self.cancelar()
