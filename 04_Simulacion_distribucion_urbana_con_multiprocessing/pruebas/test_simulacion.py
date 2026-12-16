import unittest
from pathlib import Path
from random import Random
from unittest.mock import Mock, call, patch

from src.configuracion import cargar_caso
from src.resultados import Acumulador
from src.secuencial import EjecutorSecuencial
from src.simulador import simular_dia


class SimulacionTest(unittest.TestCase):
    def setUp(self):
        self.caso = cargar_caso(Path(__file__).resolve().parents[1] / "caso_distribucion.json")

    def ejecutar(self, dias, lote):
        motor = EjecutorSecuencial(dict(self.caso, dias=dias, tamano_lote=lote))
        while motor.estado == "ejecutando":
            motor.avanzar()
        return motor

    def test_dia_cero(self):
        self.assertEqual(simular_dia(self.caso, 0), {
            "puntuales_v1": 6, "puntuales_v2": 5, "jornadas_puntuales": 0,
            "retraso_min": 19, "costo_usd": 135,
        })

    def test_limite_inclusivo_y_reinicio_del_reloj(self):
        # Salida 08:00, descarga de 1 min. V1 termina a las 12:00,
        # 12:01 y 12:02. V2 sale también a las 08:00 y termina a las 12:00.
        def parada(minutos):
            return {"viaje_min_minutos": minutos, "viaje_max_minutos": minutos}

        self.caso.update(probabilidad_incidente=0, descarga_min_minutos=1,
                         descarga_max_minutos=1, rutas=[
                             {"paradas": [parada(239), parada(0), parada(0)]},
                             {"paradas": [parada(239)]},
                         ])
        motor = self.ejecutar(1, 1)
        datos = motor.resumen()["indicadores"]
        self.assertEqual(datos["v1_tardias"], 2)
        self.assertEqual(datos["v2_tardias"], 0)
        self.assertEqual(datos["retraso_promedio_min"], 3 / 4)
        self.assertEqual(datos["costo_promedio_usd"], 150)
        self.assertFalse(datos["cumple_meta"])

    def test_incidentes_extremos(self):
        for probabilidad in (0, 1):
            with self.subTest(probabilidad=probabilidad), patch("src.simulador.Random") as rng:
                azar = rng.return_value
                azar.randint.side_effect = lambda minimo, maximo: minimo
                azar.random.return_value = 0.5
                dia = simular_dia(dict(self.caso, probabilidad_incidente=probabilidad), 7)
                rng.assert_called_once_with(2033)
                self.assertEqual(azar.random.call_count, 12)
                self.assertEqual(azar.randint.call_count, 24)
                self.assertEqual(dia["jornadas_puntuales"], 1 - probabilidad)
                self.assertEqual(dia["costo_usd"], 120 + 30 * probabilidad)

    def test_orden_de_sorteos_y_relojes_extremos(self):
        # Oráculo calculado a mano para el día 0 en pruebas_manual/matriz.md.
        llamadas = []
        for ruta in self.caso["rutas"]:
            for parada in ruta["paradas"]:
                llamadas.extend([
                    call.randint(parada["viaje_min_minutos"], parada["viaje_max_minutos"]),
                    call.random(),
                    call.randint(10, 20),
                ])
        for probabilidad, puntuales, retraso, costo in [(0, 6, 0, 120), (1, 4, 265, 180)]:
            with self.subTest(probabilidad=probabilidad):
                azar = Mock(wraps=Random(2026))
                with patch("src.simulador.Random", return_value=azar) as crear:
                    dia = simular_dia(dict(self.caso, probabilidad_incidente=probabilidad), 0)
                crear.assert_called_once_with(2026)
                self.assertEqual(azar.mock_calls, llamadas)
                self.assertEqual(dia, {
                    "puntuales_v1": puntuales, "puntuales_v2": puntuales,
                    "jornadas_puntuales": int(probabilidad == 0),
                    "retraso_min": retraso, "costo_usd": costo,
                })

    def test_meta_inclusiva_y_solo_para_jornadas_completas(self):
        # Cada día incumplido tiene exactamente una entrega tardía en V2.
        for puntuales, cumple in [(94, False), (95, True), (96, True)]:
            with self.subTest(puntuales=puntuales):
                acumulador = Acumulador(self.caso)
                tardias = 100 - puntuales
                acumulador.agregar({
                    "puntuales_v1": 600, "puntuales_v2": 600 - tardias,
                    "jornadas_puntuales": puntuales, "retraso_min": tardias,
                    "costo_usd": 12000 + 15 * tardias,
                }, 100)
                datos = acumulador.indicadores(completa=True)
                self.assertGreater(datos["entregas_puntuales_pct"], 99)
                self.assertEqual(datos["jornadas_puntuales_pct"], puntuales)
                self.assertIs(datos["cumple_meta"], cumple)
                self.assertIsNone(acumulador.indicadores(completa=False)["cumple_meta"])

    def test_ultimo_bloque_y_orden(self):
        with patch("src.secuencial.simular_dia", wraps=simular_dia) as simular:
            motor = self.ejecutar(23, 10)
            self.assertEqual([c.args[1] for c in simular.call_args_list], list(range(23)))
        datos = motor.resumen()["indicadores"]
        t = motor.resultados.totales
        self.assertEqual(t["puntuales_v1"] + t["puntuales_v2"]
                         + datos["v1_tardias"] + datos["v2_tardias"], 276)
        self.assertEqual(t, self.ejecutar(23, 1).resultados.totales)

    def test_cancelacion(self):
        motor = EjecutorSecuencial(self.caso)
        self.assertEqual(motor.resumen()["indicadores"], {})
        motor.avanzar()
        motor.cancelar()
        antes = motor.resumen()
        motor.avanzar()
        self.assertEqual(motor.resumen(), antes)
        self.assertEqual(antes["estado"], "cancelada")
        self.assertTrue(0 < antes["dias_completados"] <= 100)
        self.assertIsNone(antes["indicadores"]["cumple_meta"])

    def test_referencia_original(self):
        motor = self.ejecutar(10000, 100)
        self.assertEqual(motor.resultados.totales, {
            "puntuales_v1": 59522, "puntuales_v2": 58894, "jornadas_puntuales": 8500,
            "retraso_min": 17842, "costo_usd": 1223760,
        })
        datos = motor.resumen()["indicadores"]
        self.assertAlmostEqual(datos["entregas_puntuales_pct"], 98.68, delta=1e-9)
        self.assertAlmostEqual(datos["retraso_promedio_min"], 17842 / 120000, delta=1e-9)
        self.assertEqual(datos["jornadas_puntuales_pct"], 85)
        self.assertEqual(datos["v1_tardias"], 478)
        self.assertEqual(datos["v2_tardias"], 1106)
        self.assertAlmostEqual(datos["costo_promedio_usd"], 122.376, delta=1e-9)
