"""Prueba de los controles Tk con el simulador y los procesos reales."""

import csv
import multiprocessing as mp
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from time import monotonic

from src.main import crear_aplicacion


class IntegracionGUI(unittest.TestCase):
    def esperar(self, condicion):
        limite = monotonic() + 15

        # update() intenta vaciar la cola, que se realimenta con after(0).
        # Observar el avance desde el bucle normal de Tk, como un evento de usuario.
        def comprobar():
            if self.errores or condicion() or monotonic() >= limite:
                self.raiz.quit()
            else:
                self.raiz.after(10, comprobar)

        self.raiz.after(0, comprobar)
        self.raiz.mainloop()
        if self.errores:
            raise self.errores[0]
        self.assertTrue(condicion(), "La ventana dejó de avanzar")

    def test_sesion_completa(self):
        self.raiz = tk.Tk()
        self.errores = []
        self.raiz.report_callback_exception = lambda tipo, error, traza: self.errores.append(error)
        app = crear_aplicacion(self.raiz)
        print("Tcl/Tk", self.raiz.tk.call("info", "patchlevel"),
              self.raiz.tk.call("package", "provide", "Tk"))
        try:
            app.vars["dias"].set("0")
            app.btn_sec.invoke()
            self.assertTrue(app.var_mensaje.get())
            self.assertFalse(app._activa)
            app.vars["dias"].set("10000")
            for boton in (app.btn_sec, app.btn_mp):
                boton.invoke()
                self.assertTrue(app._activa, app.var_mensaje.get())
                self.esperar(lambda: not app._activa)
                registro = app.registros[-1]
                self.assertEqual(registro["estado"], "completa")
                self.assertEqual(registro["dias_completados"], 10000)
                self.assertEqual(registro["jornadas_puntuales_pct"], 85)
                self.assertEqual(registro["v2_tardias"], 1106)
                print(registro["modo"], registro["dias_completados"], app.motor.consultar()["pids"])
            self.assertEqual(len(app.registros), 2)
            app.vars["dias"].set("1000000")
            app.btn_mp.invoke()
            repintados = []
            self.raiz.after(25, lambda: self.raiz.after_idle(lambda: repintados.append(app._activa)))
            self.esperar(lambda: app.barra["value"] > 0 and app.motor.ejecucion.resultados.dias > 0)
            self.assertEqual(repintados, [True])
            self.assertTrue(app._activa)
            self.assertTrue(app.btn_cancel.instate(["!disabled"]))
            app.btn_cancel.invoke()
            self.esperar(lambda: not app._activa)
            parcial = app.registros[-1]
            self.assertEqual(parcial["estado"], "cancelada")
            self.assertTrue(0 < parcial["dias_completados"] < 1000000)
            self.assertIsNone(parcial["cumple_meta"])
            print("Cancelada con", parcial["dias_completados"], "días")
            with TemporaryDirectory() as carpeta:
                ruta = Path(carpeta) / "prueba.csv"
                app.exportar(ruta)
                with ruta.open(encoding="utf-8", newline="") as archivo:
                    filas = list(csv.DictReader(archivo))
                self.assertEqual([f["estado"] for f in filas], ["completa", "completa", "cancelada"])
                self.assertEqual([f["trabajadores"] for f in filas], ["", "2", "2"])
                self.assertEqual(filas[0]["costo_promedio_usd"], filas[1]["costo_promedio_usd"])
                self.assertEqual(filas[2]["cumple_meta"], "")
            app.btn_mp.invoke()
            self.esperar(lambda: app.motor.ejecucion.resultados.dias > 0)
            self.assertTrue(mp.active_children())
        finally:
            app.cerrar_ventana()
            self.raiz.after(10000, self.raiz.quit)
            self.raiz.mainloop()
        self.assertFalse(self.errores)
        self.assertEqual(app.motor.consultar()["estado"], "cerrado")
        self.assertFalse(mp.active_children())
        print("Cierre con procesos activos, códigos finales", app.motor.ejecucion.codigos)
