import multiprocessing as mp
import os
from pathlib import Path
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from src.configuracion import cargar_caso
from src.motor import Motor
from src.simulador import simular_dia


def resumen_incompleto(caso, id_dia):
    return {"puntuales_v1": 6}


def omitir_lote(caso, tareas, mensajes, evento, simular):
    tareas.get(timeout=3)
    mensajes.put(dict(tipo="salida", pid=os.getpid(), motivo="centinela"))


def salida_abrupta(*args):
    os._exit(7)


def duplicar(*args):
    caso, tareas, mensajes, evento, simular = args
    lote, inicio, fin = tareas.get(timeout=3)
    for _ in range(2):
        mensajes.put(dict(tipo="lote", pid=os.getpid(), id_lote=lote,
                          dias_completados=1, totales=simular(caso, inicio)))
    mensajes.put(dict(tipo="salida", pid=os.getpid(), motivo="centinela"))


class PruebaMotor(unittest.TestCase):
    def setUp(self):
        self.caso = cargar_caso(Path(__file__).resolve().parents[1] / "caso_distribucion.json")
        self.motor = Motor()
        self.addCleanup(self.cerrar)

    def cerrar(self):
        self.motor.cerrar()
        self.esperar("cerrado")

    def esperar(self, esperado):
        limite = monotonic() + 10
        while monotonic() < limite:
            r = self.motor.consultar()
            if r["estado"] in ("cerrado", "completa", "cancelada", "error"):
                self.assertEqual(r["estado"], esperado, r)
                self.assertFalse(set(r["pids"]) & {p.pid for p in mp.active_children()})
                return r
            sleep(0.001)
        self.fail(f"Se agotó el tiempo de espera: {r}")

    def test_equivalencia(self):
        for dias, lote in [(23, 10), (10000, 100)]:
            caso = dict(self.caso, dias=dias, tamano_lote=lote)
            self.motor.iniciar("secuencial", caso)
            referencia = self.esperar("completa")
            totales = self.motor.ejecucion.resultados.totales
            for p in (1, 2):
                with self.subTest(dias=dias, trabajadores=p):
                    self.motor.iniciar("multiproceso", dict(caso, trabajadores=p))
                    r = self.esperar("completa")
                    self.assertEqual(len(set(r["pids"])), p)
                    self.assertEqual(r["dias_completados"], dias)
                    self.assertEqual(self.motor.ejecucion.resultados.totales, totales)
                    self.assertEqual(self.motor.ejecucion.codigos, dict.fromkeys(r["pids"], 0))
                    for k, valor in referencia["indicadores"].items():
                        self.assertAlmostEqual(r["indicadores"][k], valor, delta=1e-9)

    def test_reparto_de_23_dias(self):
        for p in (1, 2):
            with self.subTest(trabajadores=p):
                caso = dict(self.caso, dias=23, tamano_lote=10, trabajadores=p)
                self.motor.iniciar("multiproceso", caso)
                cola = self.motor.ejecucion.tareas
                with patch.object(cola, "put_nowait", wraps=cola.put_nowait) as enviar:
                    r = self.esperar("completa")
                enviados = [llamada.args[0] for llamada in enviar.call_args_list]
                self.assertEqual(enviados, [(0, 0, 10), (1, 10, 20), (2, 20, 23)] + [None] * p)
                self.assertEqual(r["dias_completados"], 23)
                self.assertEqual(self.motor.ejecucion.resultados.totales, {
                    "puntuales_v1": 138, "puntuales_v2": 133, "jornadas_puntuales": 18,
                    "retraso_min": 92, "costo_usd": 2835,
                })
                datos = r["indicadores"]
                self.assertEqual(datos["v1_tardias"] + datos["v2_tardias"], 5)
                self.assertAlmostEqual(datos["retraso_promedio_min"], 92 / 276, delta=1e-9)

    def test_cancelar_con_avance(self):
        self.motor.iniciar("multiproceso", dict(self.caso, dias=1000000))
        limite = monotonic() + 5
        while not self.motor.consultar()["dias_completados"]:
            self.assertLess(monotonic(), limite)
            sleep(0.001)
        self.motor.cancelar()
        r = self.esperar("cancelada")
        self.assertTrue(0 < r["dias_completados"] < 1000000)
        self.assertIsNone(r["indicadores"]["cumple_meta"])

    def test_cierre_activo(self):
        self.motor.iniciar("multiproceso", self.caso)
        self.motor.consultar()
        with self.assertRaises(RuntimeError):
            self.motor.iniciar("secuencial", self.caso)
        self.motor.cerrar()
        self.esperar("cerrado")
        self.assertEqual(set(self.motor.ejecucion.codigos.values()), {0})

    def test_error_del_simulador(self):
        self.motor.iniciar("multiproceso", dict(self.caso, semilla_base=None))
        self.assertIn("TypeError", self.esperar("error")["error"])

    def test_salida_inesperada(self):
        with patch("src.paralelo.ejecutar_trabajador", salida_abrupta):
            self.motor.iniciar("multiproceso", self.caso)
        self.assertIn("código 7", self.esperar("error")["error"])

    def test_lote_duplicado(self):
        with patch("src.paralelo.ejecutar_trabajador", duplicar):
            self.motor.iniciar("multiproceso", dict(self.caso, dias=1, trabajadores=1))
        self.assertIn("duplicado", self.esperar("error")["error"])

    def test_lote_faltante_con_salida_normal(self):
        with patch("src.paralelo.ejecutar_trabajador", omitir_lote):
            self.motor.iniciar("multiproceso", dict(self.caso, dias=1, trabajadores=1))
        self.assertIn("Faltan jornadas", self.esperar("error")["error"])

    def test_resumen_incompleto_no_modifica_totales(self):
        with patch("src.paralelo.simular_dia", resumen_incompleto):
            self.motor.iniciar("multiproceso", self.caso)
        r = self.esperar("error")
        self.assertIn("Respuesta inválida", r["error"])
        self.assertEqual(r["dias_completados"], 0)
        self.assertFalse(any(self.motor.ejecucion.resultados.totales.values()))
        self.motor.iniciar("multiproceso", dict(self.caso, dias=1))
        self.esperar("completa")

    def test_fallo_secuencial_conserva_dia_previo_y_permite_reinicio(self):
        primero = simular_dia(self.caso, 0)
        with patch("src.secuencial.simular_dia", side_effect=[primero, RuntimeError("prueba")]):
            self.motor.iniciar("secuencial", self.caso)
            r = self.esperar("error")
        self.assertIn("día 1", r["error"])
        self.assertEqual(r["dias_completados"], 1)
        self.assertIsNone(r["indicadores"]["cumple_meta"])
        self.assertEqual(self.motor.ejecucion.resultados.totales, primero)
        self.motor.iniciar("secuencial", dict(self.caso, dias=2))
        self.esperar("completa")

    def test_cancelacion_antes_del_primer_lote(self):
        self.motor.iniciar("multiproceso", self.caso)
        self.motor.cancelar()
        r = self.esperar("cancelada")
        self.assertEqual(r["dias_completados"], 0)
        self.assertEqual(r["indicadores"], {})

    def test_cancelacion_despues_de_consolidar_el_ultimo_dia(self):
        self.motor.iniciar("multiproceso", dict(self.caso, dias=1, trabajadores=1))
        coordinador = self.motor.ejecucion
        recibir = coordinador._recibir

        def cancelar_al_recibir(mensaje):
            recibir(mensaje)
            if mensaje["tipo"] == "lote":
                self.motor.cancelar()

        with patch.object(coordinador, "_recibir", cancelar_al_recibir):
            self.assertEqual(self.esperar("completa")["dias_completados"], 1)
        self.assertFalse(coordinador.evento.is_set())

    def test_fallo_al_iniciar_segundo_proceso(self):
        clase = mp.get_context("spawn").Process
        iniciar = clase.start
        iniciados = []

        def iniciar_solo_el_primero(proceso):
            if iniciados:
                raise OSError("fallo de arranque simulado")
            iniciar(proceso)
            iniciados.append(proceso.pid)

        with patch.object(clase, "start", iniciar_solo_el_primero):
            self.motor.iniciar("multiproceso", self.caso)
        r = self.esperar("error")
        self.assertIn("fallo de arranque simulado", r["error"])
        self.assertEqual(r["pids"], iniciados)
        self.assertEqual(self.motor.ejecucion.codigos, {iniciados[0]: 0})

    def test_extremos_y_repartos(self):
        for dias, lote, p, probabilidad in [(1, 10, 5, 0), (257, 1, 3, 1), (503, 37, 4, 0.35)]:
            with self.subTest(dias=dias, lote=lote, trabajadores=p):
                caso = dict(self.caso, dias=dias, tamano_lote=lote, trabajadores=p,
                            semilla_base=0, probabilidad_incidente=probabilidad)
                self.motor.iniciar("multiproceso", caso)
                r = self.esperar("completa")
                self.assertEqual(len(set(r["pids"])), p)
                acumulados = self.motor.ejecucion.resultados.totales
                self.motor.iniciar("secuencial", caso)
                referencia = self.esperar("completa")
                self.assertEqual(acumulados, self.motor.ejecucion.resultados.totales)
                self.assertEqual(r["indicadores"], referencia["indicadores"])
