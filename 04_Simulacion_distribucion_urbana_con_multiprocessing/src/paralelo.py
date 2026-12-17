"""Coordinador de procesos. La GUI llama a avanzar sin esperar a los hijos."""

import multiprocessing as mp
from queue import Empty, Full
from time import perf_counter

from src.resultados import Acumulador
from src.simulador import simular_dia
from src.trabajador import ejecutar_trabajador


class CoordinadorParalelo:
    def __init__(self, caso):
        self.inicio = perf_counter()
        self.fin = None
        self.caso = caso
        self.resultados = Acumulador(caso)
        self.estado = "ejecutando"
        self.error = None
        self.contexto = mp.get_context("spawn")
        self.evento = self.contexto.Event()
        self.capacidad = min(64, 4 * caso["trabajadores"])
        self.tareas = self.contexto.Queue(maxsize=self.capacidad)
        self.mensajes = self.contexto.Queue()
        self.procesos = {}
        self.salidas = set()
        self.codigos = {}
        self.pendientes = {}
        self.siguiente = 0
        self.centinelas = 0
        self._crear_procesos()

    def _crear_procesos(self):
        # Limitar el trabajo de arranque en cada ciclo de la ventana.
        faltan = self.caso["trabajadores"] - len(self.procesos)
        for _ in range(min(2, faltan)):
            proceso = self.contexto.Process(
                target=ejecutar_trabajador,
                args=(self.caso, self.tareas, self.mensajes, self.evento, simular_dia),
            )
            try:
                proceso.start()
            except Exception as exc:
                self._fallar(f"No se pudo iniciar un trabajador: {exc}")
                return
            self.procesos[proceso.pid] = proceso

    def _despachar(self):
        dias = self.caso["dias"]
        lote = self.caso["tamano_lote"]
        try:
            while len(self.pendientes) < self.capacidad and self.siguiente < dias:
                inicio = self.siguiente
                fin = min(inicio + lote, dias)
                identificador = inicio // lote
                self.tareas.put_nowait((identificador, inicio, fin))
                self.pendientes[identificador] = fin - inicio
                self.siguiente = fin
            while self.siguiente == dias and self.centinelas < len(self.procesos):
                self.tareas.put_nowait(None)
                self.centinelas += 1
        except Full:
            pass  # Volver a intentar en la siguiente consulta.

    def cancelar(self):
        # Si solo falta confirmar el cierre, ya no hay trabajo que cancelar.
        if self.estado == "ejecutando" and self.resultados.dias < self.caso["dias"]:
            self.estado = "cancelando"
            self.evento.set()

    def _fallar(self, detalle):
        self.error = self.error or detalle
        self.estado = "cancelando"
        self.evento.set()

    def _recibir(self, mensaje):
        pid = mensaje["pid"]
        tipo = mensaje["tipo"]
        if pid not in self.procesos or pid in self.salidas:
            self._fallar(f"Mensaje inesperado del proceso {pid}")
        elif tipo == "error":
            self._fallar(f"Proceso {pid}, lote {mensaje['id_lote']}: {mensaje['detalle']}")
        elif tipo == "salida":
            self.salidas.add(pid)
            if self.estado == "ejecutando" and mensaje["motivo"] != "centinela":
                self._fallar(f"Salida inesperada del proceso {pid}")
        elif tipo == "lote":
            lote = mensaje["id_lote"]
            dias = mensaje["dias_completados"]
            esperados = self.pendientes.get(lote)
            if esperados is None:
                self._fallar(f"Lote {lote} desconocido o duplicado")
            elif not 0 < dias <= esperados or (dias < esperados and self.estado == "ejecutando"):
                self._fallar(f"Cantidad de días incorrecta en el lote {lote}")
            else:
                self.resultados.agregar(mensaje["totales"], dias)
                del self.pendientes[lote]
        else:
            self._fallar(f"Mensaje desconocido del proceso {pid}")

    def avanzar(self):
        if self.fin is not None:
            return
        if self.estado == "ejecutando" and len(self.procesos) < self.caso["trabajadores"]:
            self._crear_procesos()
            # No repartir lotes ni centinelas hasta completar el grupo solicitado.
            if self.estado == "ejecutando" and len(self.procesos) < self.caso["trabajadores"]:
                return

        # Tras la salida del hijo, la cola ya recibió sus últimos mensajes.
        for pid, proceso in self.procesos.items():
            if pid not in self.codigos and proceso.exitcode is not None:
                self.codigos[pid] = proceso.exitcode
                if proceso.exitcode:
                    self._fallar(f"El proceso {pid} terminó con código {proceso.exitcode}")

        for _ in range(128):
            try:
                mensaje = self.mensajes.get_nowait()
            except Empty:
                break
            try:
                self._recibir(mensaje)
            except (KeyError, TypeError, ValueError) as exc:
                # Seguir drenando la cola hasta cerrar incluso si falla el protocolo.
                self._fallar(f"Respuesta inválida de un trabajador: {exc}")
        else:
            return  # Seguir drenando antes de comprobar las confirmaciones.

        for pid in self.codigos:
            if pid not in self.salidas:
                self._fallar(f"El proceso {pid} terminó sin confirmar su salida")
        if len(self.codigos) == len(self.procesos):
            self._finalizar()
        elif self.estado == "ejecutando":
            self._despachar()

    def _finalizar(self):
        if self.estado == "ejecutando" and (
            self.pendientes or self.resultados.dias != self.caso["dias"]
        ):
            self._fallar("Faltan jornadas o lotes por consolidar")
        for proceso in self.procesos.values():
            proceso.join()
            proceso.close()
        for cola in (self.tareas, self.mensajes):
            cola.close()
            cola.join_thread()
        self.fin = perf_counter()
        self.estado = "cancelada" if self.evento.is_set() else "completa"
        if self.error:
            self.estado = "error"

    def resumen(self):
        return {
            "estado": self.estado,
            "dias_completados": self.resultados.dias,
            "segundos": (self.fin or perf_counter()) - self.inicio,
            "error": self.error,
            "pids": list(self.procesos),
            "indicadores": self.resultados.indicadores(self.estado == "completa"),
        }
