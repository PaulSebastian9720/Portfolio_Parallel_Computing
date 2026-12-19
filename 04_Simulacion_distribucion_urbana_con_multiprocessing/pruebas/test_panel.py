"""El panel se puede probar sin pantalla ni archivos de rendimiento oficiales."""

from pathlib import Path
import os
import unittest
from time import monotonic
from tempfile import TemporaryDirectory
from unittest.mock import patch
from importlib.util import find_spec

from src.configuracion import cargar_caso
from src.panel.jornada import Vista, resumen_ruta
from src.simulador import simular_dia

CASO = cargar_caso(Path(__file__).resolve().parents[1] / "caso_distribucion.json")


class TestJornada(unittest.TestCase):
    def test_reproduccion_no_altera_resultados(self):
        for dia in (0, 6, 22):
            pasos = []
            self.assertEqual(simular_dia(CASO, dia), simular_dia(CASO, dia, detalle=pasos))
            self.assertEqual(len(pasos), 12)

    def test_filtros_y_ultima_pagina(self):
        v = Vista.muestra(dict(CASO, dias=23))
        self.assertEqual(v.indicadores()[:2], (276, 5))
        self.assertAlmostEqual(v.indicadores()[2], 2835 / 23)
        self.assertEqual(v.barras()[0], (1, 11, 1))
        v.filtro = "V2"
        self.assertEqual(v.indicadores()[:2], (138, 5))
        self.assertEqual(v.barras()[0], (1, 5, 1))
        self.assertEqual(resumen_ruta(v.rutas["V2"], 652, v.limite), (4, 0, "En tránsito"))
        self.assertEqual(resumen_ruta(v.rutas["V2"], 739, v.limite), (6, 1, "Con retraso"))
        v.seleccionar(23)
        self.assertEqual([d for d, _, _ in v.barras()], [21, 22, 23])


@unittest.skipUnless(find_spec("PySide6"), "Instalar el extra panel para probar PySide6")
class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def esperar(self, condicion):
        limite = monotonic() + 10
        while not condicion():
            self.app.processEvents()
            self.assertLess(monotonic(), limite)

    def test_sesion(self):
        from PySide6.QtWidgets import QFileDialog
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        from src.panel.ventana import Ventana

        w = Ventana(dict(CASO, dias=23, tamano_lote=10))
        self.addCleanup(w.close)
        w.show()
        self.app.processEvents()
        d = w.panel
        self.assertEqual(w.registros, [])
        QTest.mouseClick(d.camiones["V2"], Qt.MouseButton.LeftButton)
        self.assertEqual(d.vista.visibles, ["V2"])
        self.assertTrue(d.tabla[0][0].isHidden())
        d.todos.click()
        self.assertEqual(len(d.vista.visibles), 2)
        d.play.click()
        self.esperar(lambda: d.vista.minuto > d.vista.salida)
        d.play.click()
        self.assertFalse(d.reloj.isActive())
        d.sig.click()
        self.assertEqual(d.vista.dia, 11)
        w.ir(3)
        w.entradas["trabajadores"].clear()
        w.mp.click()
        self.assertFalse(w.activo)
        w.sec.click()
        self.assertTrue(w.activo)
        self.esperar(lambda: not w.activo)
        w.entradas["trabajadores"].setText("2")
        w.mp.click()
        self.esperar(lambda: not w.activo)
        self.assertEqual(w.comparativa.rowCount(), 2)
        self.assertEqual(w.registros[0]["v2_tardias"], 5)
        self.assertEqual(w.registros[1]["v2_tardias"], 5)
        w.ir(3)
        w.entradas["dias"].setText("1000000")
        w.guardar.click()
        w.ir(0)
        w.mp.click()
        self.esperar(lambda: w.motor.ejecucion.resultados.dias > 0)
        w.cancelar.click()
        self.esperar(lambda: not w.activo)
        self.assertEqual(w.registros[-1]["estado"], "cancelada")
        self.assertIsNone(w.registros[-1]["cumple_meta"])
        self.assertEqual(w.comparativa.rowCount(), 2)
        w.ir(2)
        with TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "historial.csv"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(ruta), "")):
                w.exportar_btn.click()
            self.assertEqual(len(ruta.read_text().splitlines()), 4)
        w.mp.click()
        self.esperar(lambda: w.motor.ejecucion.resultados.dias > 0)
        w.close()
        self.esperar(lambda: not w.isVisible())
        self.assertEqual(w.motor.consultar()["estado"], "cerrado")

    def test_dashboard_usa_ultima_configuracion_aplicada(self):
        from src.panel.ventana import Ventana

        w = Ventana(CASO)
        self.addCleanup(w.close)
        w.show()
        for i in (1, 2, 3):
            w.ir(i)
            self.assertTrue(w.subtitulo.isHidden())
        parametros = dict(dias=23, trabajadores=1, semilla_base=77, tamano_lote=10,
                          probabilidad_incidente=0.35, demora_incidente_minutos=15)
        for clave, valor in parametros.items():
            w.entradas[clave].setText(str(valor).replace(".", ","))
        w.guardar.click()
        w.entradas["dias"].setText("0")  # Edición sin aplicar.
        w.ir(0)
        self.assertIn("23 días", w.subtitulo.text())
        for boton in (w.sec, w.mp):
            boton.click()
            self.assertTrue(w.activo)
            self.esperar(lambda: not w.activo)
            fila = w.registros[-1]
            self.assertEqual(fila["estado"], "completa")
            self.assertEqual(w.panel.vista.dias, 23)
            for k, valor in parametros.items():
                esperado = "" if k == "trabajadores" and boton is w.sec else valor
                self.assertEqual(fila[k], esperado)
            self.assertEqual(sum(w.panel.total_grafico.valores), 12)
            self.assertEqual(sum(w.panel.costo_grafico.valores),
                             (fila["v1_tardias"] + fila["v2_tardias"]) * 15)
        self.assertEqual(w.comparativa.rowCount(), 2)
        w.panel.filtrar("V1")
        self.assertEqual(sum(w.panel.total_grafico.valores), 6)
        self.assertEqual(sum(w.panel.costo_grafico.valores), fila["v1_tardias"] * 15)

    def test_ventana_activa_en_ambos_modos(self):
        from multiprocessing import active_children
        from src.panel.ventana import Ventana

        w = Ventana(dict(CASO, dias=1000000))
        self.addCleanup(w.close)
        w.show()
        self.app.processEvents()
        capturas = os.getenv("VIA_CAPTURAS")
        for boton in (w.sec, w.mp):
            boton.click()
            self.esperar(lambda: w.progreso.value() >= 1)
            previo = w.progreso.value()
            w.resize(w.width() - 24, w.height() + 10)
            w.move(w.x() + 10, w.y() + 5)
            self.esperar(lambda: w.progreso.value() > previo)
            self.assertTrue(w.activo and w.cancelar.isEnabled())
            self.assertTrue(w.progreso.isVisible())
            if capturas:
                self.assertTrue(w.grab().save(str(Path(capturas) / f"avance_{w.modo}.png")))
            w.cancelar.click()
            self.esperar(lambda: not w.activo)
            r = w.registros[-1]
            self.assertEqual(r["estado"], "cancelada")
            self.assertTrue(0 < r["dias_completados"] < 1000000)
            self.assertIsNone(r["cumple_meta"])
            self.assertEqual(w.comparativa.rowCount(), 0)
            self.assertFalse(active_children())
            if capturas:
                print(w.modo, r["dias_completados"], "días consolidados. Hijos activos: 0")
                self.assertTrue(w.grab().save(str(Path(capturas) / f"cancelada_{w.modo}.png")))

    def test_validacion_de_entradas(self):
        from src.panel.ventana import Ventana

        w = Ventana(dict(CASO, dias=23))
        self.addCleanup(w.close)
        w.ir(3)
        for clave, valor in [
            ("dias", "0"), ("dias", "abc"), ("semilla_base", "-1"),
            ("tamano_lote", ""), ("trabajadores", "0"),
            ("probabilidad_incidente", "1,5"), ("demora_incidente_minutos", "-3")
        ]:
            with self.subTest(clave=clave, valor=valor):
                campo = w.entradas[clave]
                previo = campo.text()
                campo.setText(valor)
                w.mp.click()
                self.assertFalse(w.activo)
                self.assertIsNone(w.motor.ejecucion)
                self.assertIn("Revisa los parámetros", w.aviso.text())
                campo.setText(previo)

    def test_inicio_con_archivo_erroneo(self):
        from src.panel import __main__ as panel

        for motivo in ("No se encontró el archivo", "JSON inválido", "Faltan campos"):
            with (
                self.subTest(motivo=motivo),
                patch("PySide6.QtWidgets.QApplication", return_value=self.app),
                patch("PySide6.QtWidgets.QMessageBox.critical") as aviso,
                patch("src.configuracion.cargar_caso", side_effect=ValueError(motivo)),
            ):
                self.assertEqual(panel.main(), 1)
                self.assertEqual(aviso.call_args.args[-1], motivo)
