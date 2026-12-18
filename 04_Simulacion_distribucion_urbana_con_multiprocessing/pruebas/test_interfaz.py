"""Pruebas de C2 (src/interfaz.py) con un motor de prueba (doble). Sin procesos reales.
Ejecutar desde la raíz: python -m unittest pruebas.test_interfaz -v
"""
import copy
import time
import tkinter as tk
import unittest
from pathlib import Path

from src import interfaz as ui
from src.configuracion import cargar_caso

CASO = cargar_caso(Path(__file__).resolve().parent.parent / "caso_distribucion.json")
IND = {"entregas_puntuales_pct": 98.68, "jornadas_puntuales_pct": 85.0, "retraso_promedio_min": 0.15,
       "costo_promedio_usd": 122.4, "v1_puntuales_pct": 99.0, "v1_tardias": 10,
       "v2_puntuales_pct": 98.0, "v2_tardias": 20, "cumple_meta": None}


def snap(estado, dias=0, seg=1.0, error=None, pids=(), ind=None):
    return {"estado": estado, "dias_completados": dias, "segundos": seg, "error": error,
            "pids": list(pids), "indicadores": ind if ind is not None else {}}


class MotorFalso:
    """Devuelve una lista de respuestas guiadas; la última se repite."""

    def __init__(self, guion=()):
        self.guion = list(guion)
        self.llamadas = []
        self.casos = []
        self.cerrado = False
        self.falla_inicio = None

    def iniciar(self, modo, caso):
        if self.falla_inicio:
            raise self.falla_inicio
        self.llamadas.append(("iniciar", modo))
        self.casos.append(caso)

    def consultar(self):
        if len(self.guion) > 1:
            return self.guion.pop(0)
        return self.guion[0] if self.guion else snap("listo")

    def cancelar(self):
        self.llamadas.append(("cancelar",))

    def cerrar(self):
        self.llamadas.append(("cerrar",))


def reg(modo, seg, p=2, estado="completa", dias=10000):
    return {"dias": dias, "semilla_base": 2026, "tamano_lote": 100, "probabilidad_incidente": 0.1,
            "demora_incidente_minutos": 20, "trabajadores": "" if modo == "secuencial" else p,
            "modo": modo, "repeticion": 1, "dias_completados": dias, "segundos": seg, "estado": estado}


class TestLogicaPura(unittest.TestCase):
    def test_consulta_sin_pausa_en_ambos_modos(self):
        # after(1) cuesta ~21 ms por ciclo en Tk 9/macOS y sesgaría los tiempos
        self.assertEqual(ui.INTERVALO_CONSULTA_MS, {"secuencial": 0, "multiproceso": 0})

    def test_comparar_aceleramiento_y_eficiencia(self):
        filas = ui.comparar([reg("secuencial", 4.0), reg("multiproceso", 3.0, 1),
                             reg("multiproceso", 2.0, 2)])
        mp = {f["procesos"]: f for f in filas if f["modo"] == "multiproceso"}
        self.assertAlmostEqual(mp[2]["aceleramiento"], 2.0)
        self.assertAlmostEqual(mp[2]["eficiencia"], 1.0)
        self.assertAlmostEqual(mp[1]["aceleramiento"], 4 / 3)
        self.assertEqual(filas[0]["modo"], "secuencial")

    def test_comparar_excluye_cancelados_y_configs_distintas(self):
        filas = ui.comparar([reg("secuencial", 4.0), reg("multiproceso", 1.0, 2, estado="cancelada"),
                             reg("multiproceso", 2.0, 2, dias=500)])
        self.assertEqual([f["modo"] for f in filas], ["multiproceso", "secuencial"])
        self.assertTrue(all(f["aceleramiento"] is None for f in filas))   # nada comparable

    def test_registro_secuencial_sin_trabajadores(self):
        p = {"dias": 10, "semilla_base": 1, "trabajadores": 2, "tamano_lote": 5,
             "probabilidad_incidente": 0.1, "demora_incidente_minutos": 20}
        r = ui.construir_registro(p, "secuencial", 1, snap("completa", 10, 0.5, ind=IND))
        self.assertEqual(r["trabajadores"], "")
        self.assertEqual(p["trabajadores"], 2, "no modifica los parámetros originales")
        self.assertEqual(r["v2_tardias"], 20)
        r = ui.construir_registro(p, "multiproceso", 3, snap("error", 4))
        self.assertEqual((r["trabajadores"], r["repeticion"], r["estado"]), (2, 3, "error"))
        self.assertIsNone(r["costo_promedio_usd"])

    def test_indicadores_sin_datos_y_meta(self):
        filas = dict(ui.textos_indicadores({}, "listo"))
        self.assertEqual(filas["Costo promedio diario"], "sin datos")
        self.assertIn("no evaluada", filas["Meta de jornadas puntuales"])
        filas = dict(ui.textos_indicadores(dict(IND, cumple_meta=False), "completa"))
        self.assertEqual(filas["Meta de jornadas puntuales"], "NO alcanza la meta")
        filas = dict(ui.textos_indicadores(dict(IND, cumple_meta=True), "cancelada"))
        self.assertIn("no evaluada", filas["Meta de jornadas puntuales"])


class TestVentana(unittest.TestCase):
    def setUp(self):
        try:
            self.raiz = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f"Sin pantalla disponible para Tk: {e}")
        self.raiz.withdraw()
        self.addCleanup(self._destruir)

    def _destruir(self):
        v = getattr(self, "v", None)
        if v is not None and v._despues is not None:
            self.raiz.after_cancel(v._despues)
        try:
            self.raiz.destroy()
        except tk.TclError:
            pass

    def crear(self, guion=()):
        self.motor = MotorFalso(guion)
        self.v = ui.Interfaz(self.raiz, CASO, self.motor, intervalos={"secuencial": 1, "multiproceso": 1})
        return self.v

    def bombear(self, condicion, limite=5):
        fin = time.monotonic() + limite
        while not condicion():
            self.raiz.update()
            self.assertLess(time.monotonic(), fin, "tiempo agotado esperando a la interfaz")
            time.sleep(0.002)

    def poner(self, clave, texto):
        self.v.vars[clave].set(texto)

    def test_valores_iniciales_vienen_del_json(self):
        v = self.crear()
        for k in ui.PARAMETROS_EDITABLES:
            self.assertEqual(v.vars[k].get(), str(CASO[k]))

    def test_entradas_invalidas_no_inician(self):
        v = self.crear()
        for clave, malo in (("dias", "0"), ("dias", "abc"), ("semilla_base", "-1"), ("trabajadores", "0"),
                            ("tamano_lote", ""), ("probabilidad_incidente", "1,5"),
                            ("demora_incidente_minutos", "-3")):
            with self.subTest(clave=clave, malo=malo):
                valor = v.vars[clave].get()
                self.poner(clave, malo)
                v.ejecutar("multiproceso")
                self.assertIn("Datos no válidos", v.var_mensaje.get())
                self.assertIn(clave, v.var_mensaje.get())
                self.assertEqual(self.motor.llamadas, [])
                self.poner(clave, valor)

    def test_ejecucion_completa_bloquea_progresa_y_desbloquea(self):
        v = self.crear([snap("ejecutando", 4000, pids=[11, 12]), snap("ejecutando", 8000, pids=[11, 12]),
                        snap("completa", 10000, 2.5, pids=[11, 12], ind=dict(IND, cumple_meta=False))])
        self.poner("trabajadores", "2")
        original = copy.deepcopy(CASO)
        v.ejecutar("multiproceso")
        self.assertEqual(self.motor.llamadas, [("iniciar", "multiproceso")])
        self.assertEqual(str(v.btn_mp["state"]), "disabled")
        self.assertEqual(str(v.entradas["dias"]["state"]), "disabled")
        v.ejecutar("secuencial")                           # superpuesta: se ignora
        v.ejecutar("multiproceso")
        self.assertEqual(len(self.motor.llamadas), 1)
        self.bombear(lambda: not v._activa)
        self.assertEqual(self.motor.casos[0]["trabajadores"], 2)
        self.assertEqual(CASO, original, "el caso original no se modifica")
        self.assertIn("completa", v.var_estado.get())
        self.assertIn("10000 de 10000", v.var_progreso.get())
        self.assertEqual(v.barra["value"], 100)
        self.assertIn("11, 12", v.var_pids.get())
        self.assertEqual(v.var_res["Meta de jornadas puntuales"].get(), "NO alcanza la meta")
        self.assertEqual(str(v.btn_mp["state"]), "normal")
        self.assertEqual(str(v.entradas["dias"]["state"]), "normal")
        self.assertEqual(str(v.btn_cancel["state"]), "disabled")
        self.assertEqual([r["estado"] for r in v.registros], ["completa"])
        self.assertEqual(len(v.tabla.get_children()), 1)

    def test_cancelacion_muestra_avance_y_no_compara(self):
        v = self.crear([snap("ejecutando", 300)])
        v.ejecutar("secuencial")
        self.bombear(lambda: v.var_progreso.get().startswith("300"))
        self.assertEqual(str(v.btn_cancel["state"]), "normal")
        v.cancelar()
        self.motor.guion = [snap("cancelando", 350), snap("cancelada", 400, ind=IND)]
        self.assertIn(("cancelar",), self.motor.llamadas)
        self.assertEqual(str(v.btn_cancel["state"]), "disabled")
        self.bombear(lambda: not v._activa)
        self.assertIn("se completaron 400 días", v.var_estado.get())
        self.assertIn("no evaluada", v.var_res["Meta de jornadas puntuales"].get())
        self.assertEqual(v.registros[0]["estado"], "cancelada")
        self.assertEqual(v.registros[0]["dias_completados"], 400)
        self.assertEqual(v.registros[0]["trabajadores"], "")
        self.assertEqual(len(v.tabla.get_children()), 0)

    def test_error_de_trabajador_no_se_muestra_como_completa(self):
        v = self.crear([snap("ejecutando", 100), snap("error", 120, error="RuntimeError: fallo en lote 3")])
        v.ejecutar("multiproceso")
        self.bombear(lambda: not v._activa)
        self.assertIn("RuntimeError: fallo en lote 3", v.var_mensaje.get())
        self.assertIn("error", v.var_estado.get())
        self.assertEqual(v.registros[0]["estado"], "error")
        self.assertEqual(len(v.tabla.get_children()), 0)

    def test_fallo_al_iniciar_se_informa(self):
        v = self.crear()
        self.motor.falla_inicio = OSError("sin recursos")
        v.ejecutar("multiproceso")
        self.assertIn("sin recursos", v.var_mensaje.get())
        self.assertFalse(v._activa)
        self.assertEqual(str(v.btn_mp["state"]), "normal")

    def test_comparacion_secuencial_y_paralelo(self):
        v = self.crear([snap("completa", 10000, 4.0, ind=IND)])
        v.ejecutar("secuencial")
        self.bombear(lambda: not v._activa)
        self.motor.guion = [snap("completa", 10000, 2.0, pids=[1, 2], ind=IND)]
        v.ejecutar("multiproceso")
        self.bombear(lambda: not v._activa)
        filas = [v.tabla.item(i, "values") for i in v.tabla.get_children()]
        self.assertEqual(filas[0][0], "secuencial")
        self.assertEqual(filas[1][:5], ("multiproceso", "2", "2,000", "2,000", "1,000"))

    def test_repeticiones_se_numeran(self):
        v = self.crear([snap("completa", 10000, 1.0)])
        for _ in range(3):
            v.ejecutar("secuencial")
            self.bombear(lambda: not v._activa)
        self.assertEqual([r["repeticion"] for r in v.registros], [1, 2, 3])

    def test_cierre_con_ejecucion_activa_espera_a_cerrado(self):
        v = self.crear([snap("ejecutando", 100)])
        v.ejecutar("multiproceso")
        self.raiz.update()
        v.cerrar_ventana()
        self.assertIn(("cerrar",), self.motor.llamadas)
        self.assertFalse(v.destruida)
        fin = time.monotonic() + 0.2                       # sigue consultando, no destruye aún
        while time.monotonic() < fin:
            self.raiz.update()
        self.assertFalse(v.destruida)
        self.motor.guion = [snap("cerrando"), snap("cerrado")]
        self.bombear(lambda: v.destruida)
        self.assertEqual(self.motor.llamadas.count(("cerrar",)), 1)

    def test_cierre_en_reposo(self):
        v = self.crear([snap("cerrado")])
        v.cerrar_ventana()
        v.cerrar_ventana()                                  # doble clic: una sola solicitud
        self.bombear(lambda: v.destruida)
        self.assertEqual(self.motor.llamadas.count(("cerrar",)), 1)

    def test_exportar_escribe_csv_con_las_ejecuciones(self):
        import csv, tempfile
        v = self.crear([snap("completa", 10000, 4.0, ind=IND)])
        v.ejecutar("secuencial")
        self.bombear(lambda: not v._activa)
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "r.csv"
            v.exportar(ruta)
            with ruta.open(encoding="utf-8", newline="") as archivo:
                filas = list(csv.DictReader(archivo))
        self.assertEqual(len(filas), 1)
        self.assertEqual((filas[0]["modo"], filas[0]["trabajadores"], filas[0]["estado"]),
                         ("secuencial", "", "completa"))

    def test_exportar_sin_registros_avisa(self):
        v = self.crear()
        v.exportar_dialogo()
        self.assertIn("No hay ejecuciones", v.var_mensaje.get())


if __name__ == "__main__":
    unittest.main()
