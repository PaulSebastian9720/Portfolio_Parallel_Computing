"""Pruebas de C1P (src/trabajador.py) con procesos reales (spawn).
Ejecutar desde la raíz: python -m unittest pruebas.test_trabajador -v
"""
import multiprocessing as mp
import queue
import threading
import time
import unittest

from pathlib import Path

from src.configuracion import cargar_caso
from src.simulador import simular_dia
from src.trabajador import ejecutar_trabajador

JSON_CASO = Path(__file__).resolve().parent.parent / "caso_distribucion.json"

CASO = {"descripcion": "caso de prueba"}


# Funciones importables que sustituyen al simulador (no hacen Monte Carlo).
def dia_falso(caso, id_dia):
    return {"puntuales_v1": id_dia % 7, "puntuales_v2": 1, "jornadas_puntuales": id_dia % 2,
            "retraso_min": id_dia, "costo_usd": 120 + id_dia}


def dia_lento(caso, id_dia):
    time.sleep(0.01)
    return dia_falso(caso, id_dia)


def dia_que_falla(caso, id_dia):
    if id_dia == 5:
        raise RuntimeError("fallo simulado en el día 5")
    return dia_falso(caso, id_dia)


def dia_no_dict(caso, id_dia):
    return 42


def esperados(dias):
    tot = {}
    for d in dias:
        for k, v in dia_falso(CASO, d).items():
            tot[k] = tot.get(k, 0) + v
    return tot


class Banco(unittest.TestCase):
    """Cola de tareas, de resultados y evento reales (contexto spawn)."""

    def setUp(self):
        self.ctx = mp.get_context("spawn")
        self.tareas = self.ctx.Queue()
        self.resultados = self.ctx.Queue()
        self.cancelar = self.ctx.Event()
        self.procesos = []
        self.addCleanup(self._limpiar)

    def _limpiar(self):
        for p in self.procesos:
            if p.is_alive():            # solo red de seguridad de la prueba
                p.terminate()
            p.join(5)
        for q in (self.tareas, self.resultados):
            q.close()
            q.join_thread()

    def lanzar(self, n=1, funcion=dia_falso):
        for _ in range(n):
            p = self.ctx.Process(target=ejecutar_trabajador, args=(
                CASO, self.tareas, self.resultados, self.cancelar, funcion))
            p.start()
            self.procesos.append(p)

    def recoger(self, salidas, espera=30):
        """Drena resultados hasta ver ``salidas`` mensajes de salida (antes de join)."""
        msgs, vistas, limite = [], 0, time.monotonic() + espera
        while vistas < salidas:
            m = self.resultados.get(timeout=max(0.1, limite - time.monotonic()))
            msgs.append(m)
            vistas += m["tipo"] == "salida"
        return msgs

    def cerrar(self):
        for p in self.procesos:
            p.join(10)
            self.assertFalse(p.is_alive(), "el trabajador debe terminar")
            self.assertEqual(p.exitcode, 0)


class TestProcesosReales(Banco):
    def test_ultimo_lote_corto_y_centinela(self):
        for t in ((0, 0, 10), (1, 10, 20), (2, 20, 23), None):
            self.tareas.put(t)
        self.lanzar(1)
        msgs = self.recoger(1)
        self.cerrar()
        lotes = [m for m in msgs if m["tipo"] == "lote"]
        self.assertEqual([m["id_lote"] for m in lotes], [0, 1, 2])
        self.assertEqual([m["dias_completados"] for m in lotes], [10, 10, 3])
        self.assertEqual(sum(m["dias_completados"] for m in lotes), 23)
        suma = {}
        for m in lotes:
            for k, v in m["totales"].items():
                suma[k] = suma.get(k, 0) + v
        self.assertEqual(suma, esperados(range(23)))
        self.assertEqual(msgs[-1]["tipo"], "salida")
        self.assertEqual(msgs[-1]["motivo"], "centinela")
        self.assertTrue(all(m["pid"] == self.procesos[0].pid for m in msgs))

    def test_dos_trabajadores_sin_duplicados_ni_faltantes(self):
        n_lotes = 12
        for i in range(n_lotes):
            self.tareas.put((i, i * 10, min(i * 10 + 10, 115)))
        self.tareas.put(None)
        self.tareas.put(None)
        self.lanzar(2)
        msgs = self.recoger(2)
        self.cerrar()
        lotes = [m for m in msgs if m["tipo"] == "lote"]
        self.assertEqual(sorted(m["id_lote"] for m in lotes), list(range(n_lotes)))
        self.assertEqual(sum(m["dias_completados"] for m in lotes), 115)
        self.assertEqual(sum(m["totales"]["costo_usd"] for m in lotes),
                         esperados(range(115))["costo_usd"])
        self.assertEqual(sum(m["tipo"] == "salida" for m in msgs), 2)
        self.assertLessEqual({m["pid"] for m in msgs}, {p.pid for p in self.procesos})

    def test_centinela_inmediato(self):
        self.tareas.put(None)
        self.lanzar(1)
        msgs = self.recoger(1)
        self.cerrar()
        self.assertEqual([m["tipo"] for m in msgs], ["salida"])

    def test_cancelacion_con_avance_parcial(self):
        self.tareas.put((0, 0, 1000))          # 1000 días * 10 ms: no termina solo
        self.tareas.put((1, 1000, 2000))
        self.lanzar(1, dia_lento)
        time.sleep(0.4)
        self.cancelar.set()
        msgs = self.recoger(1)
        self.cerrar()
        lotes = [m for m in msgs if m["tipo"] == "lote"]
        self.assertEqual(len(lotes), 1, "solo el lote interrumpido, y parcial")
        parcial = lotes[0]
        self.assertEqual(parcial["id_lote"], 0)
        self.assertTrue(0 < parcial["dias_completados"] < 1000)
        self.assertEqual(parcial["totales"], esperados(range(parcial["dias_completados"])))
        self.assertEqual(msgs[-1]["motivo"], "cancelada")

    def test_espera_sin_tareas_y_cancelacion(self):
        self.lanzar(1)
        time.sleep(0.6)                         # cola vacía y sin centinela
        self.assertTrue(self.procesos[0].is_alive(), "debe seguir esperando tareas")
        self.cancelar.set()
        inicio = time.monotonic()
        msgs = self.recoger(1, espera=5)
        self.cerrar()
        self.assertLess(time.monotonic() - inicio, 3)
        self.assertEqual([m["tipo"] for m in msgs], ["salida"])
        self.assertEqual(msgs[0]["motivo"], "cancelada")

    def test_fallo_de_simulacion(self):
        self.tareas.put((0, 0, 5))              # bien
        self.tareas.put((1, 5, 10))             # falla en el día 5
        self.tareas.put((2, 10, 15))            # no debe procesarse
        self.tareas.put(None)
        self.lanzar(1, dia_que_falla)
        msgs = self.recoger(1)
        self.cerrar()
        tipos = [m["tipo"] for m in msgs]
        self.assertEqual(tipos, ["lote", "error", "salida"])
        error = msgs[1]
        self.assertEqual(error["id_lote"], 1)
        self.assertIn("RuntimeError", error["detalle"])
        self.assertIn("día 5", error["detalle"])
        self.assertEqual(msgs[2]["motivo"], "error")


class TestConSimuladorReal(Banco):
    """Integración con src.simulador.simular_dia y el JSON original (sin duplicar valores)."""

    def comparar(self, dias, lote, trabajadores):
        caso = cargar_caso(JSON_CASO)
        caso["dias"] = dias
        n_lotes = 0
        for ini in range(0, dias, lote):
            self.tareas.put((n_lotes, ini, min(ini + lote, dias)))
            n_lotes += 1
        for _ in range(trabajadores):
            self.tareas.put(None)
        for _ in range(trabajadores):
            p = self.ctx.Process(target=ejecutar_trabajador, args=(
                caso, self.tareas, self.resultados, self.cancelar, simular_dia))
            p.start()
            self.procesos.append(p)
        msgs = self.recoger(trabajadores)
        self.cerrar()
        lotes = [m for m in msgs if m["tipo"] == "lote"]
        self.assertEqual(sorted(m["id_lote"] for m in lotes), list(range(n_lotes)))
        self.assertEqual(sum(m["dias_completados"] for m in lotes), dias)
        suma = {}
        for m in lotes:
            for k, v in m["totales"].items():
                suma[k] = suma.get(k, 0) + v
        ref = {}
        for d in range(dias):
            for k, v in simular_dia(caso, d).items():
                ref[k] = ref.get(k, 0) + v
        self.assertEqual(suma, ref)       # conteos exactos, igual que el cálculo directo

    def test_23_dias_lotes_de_10_un_trabajador(self):
        self.comparar(23, 10, 1)

    def test_23_dias_lotes_de_10_dos_trabajadores(self):
        self.comparar(23, 10, 2)

    def test_1000_dias_lotes_de_100_dos_trabajadores(self):
        self.comparar(1000, 100, 2)


class TestEnProceso(unittest.TestCase):
    """Casos rápidos en el mismo proceso, con colas y evento de la biblioteca estándar."""

    def ejecutar(self, tareas, funcion=dia_falso, cancelado=False):
        t, r, ev = queue.Queue(), queue.Queue(), threading.Event()
        for x in tareas:
            t.put(x)
        if cancelado:
            ev.set()
        ejecutar_trabajador(CASO, t, r, ev, funcion)
        return [r.get_nowait() for _ in range(r.qsize())]

    def test_cancelado_antes_de_empezar(self):
        msgs = self.ejecutar([(0, 0, 10), None], cancelado=True)
        self.assertEqual([m["tipo"] for m in msgs], ["salida"])

    def test_lote_vacio_no_envia_resumen(self):
        msgs = self.ejecutar([(0, 5, 5), None])
        self.assertEqual([m["tipo"] for m in msgs], ["salida"])

    def test_resultado_no_diccionario_es_error(self):
        msgs = self.ejecutar([(7, 0, 3), None], funcion=dia_no_dict)
        self.assertEqual([m["tipo"] for m in msgs], ["error", "salida"])
        self.assertEqual(msgs[0]["id_lote"], 7)
        self.assertIn("TypeError", msgs[0]["detalle"])


if __name__ == "__main__":
    unittest.main()
