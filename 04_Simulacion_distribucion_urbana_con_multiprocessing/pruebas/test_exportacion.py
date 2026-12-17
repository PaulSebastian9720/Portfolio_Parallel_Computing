"""Pruebas de C3 (src/exportacion.py). Ejecutar: python -m unittest pruebas.test_exportacion -v"""
import csv
import tempfile
import unittest
from pathlib import Path

from src.exportacion import COLUMNAS, exportar_csv
from src.interfaz import CLAVES_INDICADORES, construir_registro

IND = {"entregas_puntuales_pct": 98.67583333333333, "jornadas_puntuales_pct": 85.0,
       "retraso_promedio_min": 0.1486, "costo_promedio_usd": 122.4, "v1_puntuales_pct": 99.0,
       "v1_tardias": 10, "v2_puntuales_pct": 98.0, "v2_tardias": 20, "cumple_meta": False}
PARAMS = {"dias": 10000, "semilla_base": 2026, "trabajadores": 2, "tamano_lote": 100,
          "probabilidad_incidente": 0.1, "demora_incidente_minutos": 20}


def registro(modo="multiproceso", rep=1, estado="completa", ind=IND, seg=1.5):
    return construir_registro(PARAMS, modo, rep, {"estado": estado, "dias_completados": 10000,
                                                  "segundos": seg, "indicadores": ind})


class TestExportacion(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.addCleanup(self._d.cleanup)
        self.ruta = Path(self._d.name) / "salida.csv"

    def leer(self):
        with self.ruta.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def test_encabezado_y_columnas_de_la_guia(self):
        exportar_csv(self.ruta, [registro()])
        with self.ruta.open(encoding="utf-8") as f:
            cab = f.readline().strip().split(",")
        self.assertEqual(tuple(cab), COLUMNAS)
        for obligatoria in ("dias", "modo", "trabajadores", "tamano_lote", "semilla_base",
                            "probabilidad_incidente", "demora_incidente_minutos", "repeticion",
                            "dias_completados", "segundos", "estado"):
            self.assertIn(obligatoria, cab)
        self.assertTrue(set(CLAVES_INDICADORES) <= set(cab))

    def test_dieciocho_registros_y_valores(self):
        regs = []
        for n in (10000, 100000):
            for modo, p in (("secuencial", None), ("multiproceso", 1), ("multiproceso", 2)):
                for rep in (1, 2, 3):
                    r = construir_registro(dict(PARAMS, dias=n, trabajadores=p or 2), modo, rep,
                                           {"estado": "completa", "dias_completados": n,
                                            "segundos": 0.1 * rep, "indicadores": IND})
                    regs.append(r)
        self.assertEqual(exportar_csv(self.ruta, regs), 18)
        filas = self.leer()
        self.assertEqual(len(filas), 18)
        sec = [f for f in filas if f["modo"] == "secuencial"]
        self.assertEqual(len(sec), 6)
        self.assertTrue(all(f["trabajadores"] == "" for f in sec))
        self.assertEqual({f["trabajadores"] for f in filas if f["modo"] == "multiproceso"}, {"1", "2"})
        self.assertEqual(filas[0]["dias"], "10000")
        self.assertEqual(filas[0]["semilla_base"], "2026")

    def test_precision_decimales_y_booleanos(self):
        exportar_csv(self.ruta, [registro(seg=0.123456789012345)])
        f = self.leer()[0]
        self.assertEqual(float(f["segundos"]), 0.123456789012345)
        self.assertEqual(float(f["entregas_puntuales_pct"]), IND["entregas_puntuales_pct"])
        self.assertEqual(f["probabilidad_incidente"], "0.1")
        self.assertEqual(f["cumple_meta"], "false")
        exportar_csv(self.ruta, [registro(ind=dict(IND, cumple_meta=True))])
        self.assertEqual(self.leer()[0]["cumple_meta"], "true")

    def test_cancelada_o_con_error_sin_indicadores(self):
        r = construir_registro(PARAMS, "multiproceso", 1, {"estado": "error", "dias_completados": 0,
                                                           "segundos": 0.2, "indicadores": {}})
        exportar_csv(self.ruta, [r])
        f = self.leer()[0]
        self.assertEqual(f["estado"], "error")
        self.assertEqual(f["costo_promedio_usd"], "")
        self.assertEqual(f["cumple_meta"], "")

    def test_lista_vacia_solo_encabezado(self):
        self.assertEqual(exportar_csv(self.ruta, []), 0)
        self.assertEqual(self.leer(), [])
        self.assertTrue(self.ruta.read_text(encoding="utf-8").startswith("dias,"))

    def test_registros_invalidos(self):
        malos = [
            "texto",
            {k: v for k, v in registro().items() if k != "segundos"},
            dict(registro(), modo="paralelo"),
            dict(registro(), trabajadores=""),                # multiproceso sin trabajadores
            dict(registro(), estado=None),
        ]
        for m in malos:
            with self.subTest(m=str(m)[:40]):
                with self.assertRaises(ValueError):
                    exportar_csv(self.ruta, [registro(), m])
                self.assertFalse(self.ruta.exists(), "no debe quedar archivo a medias")

    def test_carpeta_inexistente(self):
        with self.assertRaises(FileNotFoundError):
            exportar_csv(Path(self._d.name) / "no_hay" / "x.csv", [registro()])

    def test_error_no_destruye_archivo_previo_ni_deja_temporales(self):
        exportar_csv(self.ruta, [registro(rep=7)])
        antes = self.ruta.read_bytes()
        with self.assertRaises(ValueError):
            exportar_csv(self.ruta, [registro(), {"modo": "x"}])
        self.assertEqual(self.ruta.read_bytes(), antes)
        self.assertEqual([p.name for p in Path(self._d.name).iterdir()], ["salida.csv"])

    def test_sobrescribe_y_no_deja_temporales(self):
        exportar_csv(self.ruta, [registro(rep=1), registro(rep=2)])
        exportar_csv(self.ruta, [registro(rep=3)])
        self.assertEqual([f["repeticion"] for f in self.leer()], ["3"])
        self.assertEqual([p.name for p in Path(self._d.name).iterdir()], ["salida.csv"])

    def test_acepta_utf8_y_comas_en_texto(self):
        r = dict(registro(), estado="completa")
        r["extra_ignorado"] = "á,é"
        exportar_csv(self.ruta, [r])
        self.assertNotIn("extra_ignorado", self.ruta.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
