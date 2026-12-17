"""Verifica el cálculo de los agregados y los controles del protocolo de medición."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.analisis import resumir
from src.exportacion import COLUMNAS


class PruebaAnalisis(unittest.TestCase):
    def setUp(self):
        self.filas = []
        for n in (10000, 100000):
            for p in (0, 1, 2):
                for rep in (1, 2, 3):
                    self.filas.append([
                        n, "multiproceso" if p else "secuencial", p or "", 100, 2026,
                        0.1, 20, rep, n, rep * (1 if p == 2 else 2), "completa",
                        100, 100, 0, 120, 100, 0, 100, 0, "true"
                    ])

    def leer(self):
        with TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "ejemplo.csv"
            with ruta.open("w", newline="") as archivo:
                csv.writer(archivo).writerows([COLUMNAS, *self.filas])
            return resumir(ruta)

    def test_metricas_y_orden(self):
        self.filas.reverse()
        filas = self.leer()
        self.assertEqual(len(filas), 6)
        self.assertEqual(filas[0]["promedio_s"], 4)
        self.assertEqual(filas[0]["eficiencia_pct"], "")
        self.assertEqual(filas[2]["aceleramiento"], 2)
        self.assertEqual(filas[2]["eficiencia_pct"], 100)
        self.assertEqual(filas[5]["dias_por_segundo"], 50000)
        self.assertEqual(filas[5]["t3_s"], 3)

    def test_rechaza_errores_de_protocolo(self):
        for indice, valor in [(4, 77), (7, 2), (8, 1), (9, "nan"), (10, "cancelada"), (11, 98)]:
            with self.subTest(indice=indice):
                previo = self.filas[0][indice]
                self.filas[0][indice] = valor
                with self.assertRaises(ValueError):
                    self.leer()
                self.filas[0][indice] = previo
        self.filas.pop()
        with self.assertRaises(ValueError):
            self.leer()
