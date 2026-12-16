"""Pruebas de C1 (src/configuracion.py). Ejecutar: python -m unittest pruebas.test_configuracion -v"""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from src import configuracion as cfg

RAIZ = Path(__file__).resolve().parent.parent
JSON_ORIGINAL = RAIZ / "caso_distribucion.json"

VALIDOS = {
    "dias": 10000, "semilla_base": 2026, "trabajadores": 2,
    "tamano_lote": 100, "probabilidad_incidente": 0.1, "demora_incidente_minutos": 20,
}


class CasoTemporal(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        with JSON_ORIGINAL.open(encoding="utf-8") as f:
            self.base = json.load(f)

    def escribir(self, datos, nombre="caso.json"):
        ruta = Path(self._dir.name) / nombre
        ruta.write_text(datos if isinstance(datos, str) else json.dumps(datos), encoding="utf-8")
        return ruta

    def assertInvalido(self, datos, fragmento=None):
        with self.assertRaises(ValueError) as cm:
            cfg.cargar_caso(self.escribir(datos))
        if fragmento:
            self.assertIn(fragmento, str(cm.exception))


class TestCargarCaso(CasoTemporal):
    def test_json_original_valido_y_sin_alterar(self):
        antes = hashlib.sha256(JSON_ORIGINAL.read_bytes()).hexdigest()
        caso = cfg.cargar_caso(JSON_ORIGINAL)
        self.assertEqual(hashlib.sha256(JSON_ORIGINAL.read_bytes()).hexdigest(), antes)
        self.assertEqual(caso, self.base)
        self.assertEqual([r["vehiculo_id"] for r in caso["rutas"]], ["V1", "V2"])
        self.assertEqual([p["cliente_id"] for p in caso["rutas"][0]["paradas"]],
                         [f"R0{i}" for i in range(1, 7)])
        self.assertEqual(cfg.hora_a_minutos(caso["hora_limite"]), 720)

    def test_archivo_ausente(self):
        with self.assertRaises(FileNotFoundError) as cm:
            cfg.cargar_caso(Path(self._dir.name) / "no_existe.json")
        self.assertIn("no_existe.json", str(cm.exception))

    def test_json_mal_formado(self):
        self.assertInvalido("{ esto no es json", "JSON válido")

    def test_raiz_no_es_objeto(self):
        self.assertInvalido("[1, 2]", "objeto")

    def test_campo_faltante(self):
        for campo in ("hora_limite", "rutas", "dias", "costo_vehiculo_usd"):
            d = copy.deepcopy(self.base)
            del d[campo]
            self.assertInvalido(d, campo)

    def test_horas(self):
        for salida, limite in (("8:00", "12:00"), ("08:00", "25:00"), ("12:00", "12:00"),
                               ("13:00", "12:00"), (800, "12:00")):
            d = copy.deepcopy(self.base)
            d["hora_salida"], d["hora_limite"] = salida, limite
            with self.subTest(salida=salida, limite=limite):
                self.assertInvalido(d)

    def test_descarga_invalida(self):
        d = copy.deepcopy(self.base)
        d["descarga_min_minutos"], d["descarga_max_minutos"] = 21, 20
        self.assertInvalido(d, "descarga")
        d = copy.deepcopy(self.base)
        d["descarga_min_minutos"] = -1
        self.assertInvalido(d, "descarga_min_minutos")

    def test_costos_y_meta(self):
        for campo, valor in (("costo_vehiculo_usd", -1), ("penalizacion_entrega_tardia_usd", "x"),
                             ("meta_jornadas_puntuales", 1.5), ("meta_jornadas_puntuales", -0.1)):
            d = copy.deepcopy(self.base)
            d[campo] = valor
            with self.subTest(campo=campo, valor=valor):
                self.assertInvalido(d, campo)

    def test_limites_validos_de_meta(self):
        for meta in (0, 1):
            d = copy.deepcopy(self.base)
            d["meta_jornadas_puntuales"] = meta
            cfg.cargar_caso(self.escribir(d))

    def test_defaults_editables_invalidos(self):
        d = copy.deepcopy(self.base)
        d["trabajadores"] = 0
        self.assertInvalido(d, "trabajadores")

    def test_rutas_invalidas(self):
        casos = {}
        d = copy.deepcopy(self.base); d["rutas"] = []; casos["vacia"] = (d, "rutas")
        d = copy.deepcopy(self.base); d["rutas"][0]["paradas"] = []; casos["sin_paradas"] = (d, "parada")
        d = copy.deepcopy(self.base); d["rutas"][1]["vehiculo_id"] = "V1"; casos["veh_repetido"] = (d, "exactamente")
        d = copy.deepcopy(self.base); d["rutas"][1]["paradas"][0]["cliente_id"] = "R01"; casos["cli_repetido"] = (d, "repetido")
        d = copy.deepcopy(self.base); d["rutas"][0]["paradas"][1]["origen_id"] = "R05"; casos["cadena_rota"] = (d, "origen")
        d = copy.deepcopy(self.base); d["rutas"][1]["paradas"][0]["origen_id"] = "OTRO"; casos["otro_deposito"] = (d, "depósito")
        d = copy.deepcopy(self.base); d["rutas"][0]["paradas"][0]["viaje_min_minutos"] = 30; casos["rango_invertido"] = (d, "viaje_min")
        d = copy.deepcopy(self.base); del d["rutas"][0]["paradas"][0]["viaje_max_minutos"]; casos["sin_max"] = (d, "viaje_max")
        d = copy.deepcopy(self.base); d["rutas"][0]["paradas"][0]["viaje_min_minutos"] = 1.5; casos["no_entero"] = (d, "viaje_min")
        d = copy.deepcopy(self.base); d["rutas"] = {"V1": 1}; casos["no_lista"] = (d, "rutas")
        d = copy.deepcopy(self.base); del d["rutas"][1]; casos["falta_V2"] = (d, "exactamente")
        d = copy.deepcopy(self.base); d["rutas"].append(copy.deepcopy(d["rutas"][0])); d["rutas"][2]["vehiculo_id"] = "V3"; casos["sobra_V3"] = (d, "exactamente")
        d = copy.deepcopy(self.base); d["rutas"].reverse(); casos["orden_V2_V1"] = (d, "exactamente")
        d = copy.deepcopy(self.base); del d["rutas"][0]["paradas"][5]; casos["cinco_paradas"] = (d, "6 paradas")
        d = copy.deepcopy(self.base); d["rutas"][1]["paradas"].append(copy.deepcopy(d["rutas"][1]["paradas"][0])); casos["siete_paradas"] = (d, "6 paradas")
        for nombre, (datos, frag) in casos.items():
            with self.subTest(nombre):
                self.assertInvalido(datos, frag)


class TestTiposDelArchivo(CasoTemporal):
    """R2: el JSON no debe aceptar textos ni decimales donde se esperan enteros."""

    def test_textos_y_decimales_en_el_archivo(self):
        def viaje(d, v): d["rutas"][0]["paradas"][0]["viaje_min_minutos"] = v
        def viaje_max(d, v): d["rutas"][1]["paradas"][5]["viaje_max_minutos"] = v
        cambios = [
            (viaje, "15"), (viaje, 15.0), (viaje_max, "25"),
            (lambda d, v: d.update(descarga_min_minutos=v), "10"),
            (lambda d, v: d.update(descarga_max_minutos=v), 20.0),
            (lambda d, v: d.update(dias=v), "10000"),
            (lambda d, v: d.update(trabajadores=v), 2.0),
            (lambda d, v: d.update(demora_incidente_minutos=v), "20"),
            (lambda d, v: d.update(probabilidad_incidente=v), "0.1"),
            (lambda d, v: d.update(costo_vehiculo_usd=v), "60"),
            (lambda d, v: d.update(meta_jornadas_puntuales=v), "0.95"),
        ]
        for i, (aplicar, valor) in enumerate(cambios):
            d = copy.deepcopy(self.base)
            aplicar(d, valor)
            with self.subTest(i=i, valor=valor):
                self.assertInvalido(d)

    def test_cargar_devuelve_solo_enteros_reales(self):
        caso = cfg.cargar_caso(JSON_ORIGINAL)
        for ruta in caso["rutas"]:
            for p in ruta["paradas"]:
                self.assertIs(type(p["viaje_min_minutos"]), int)
                self.assertIs(type(p["viaje_max_minutos"]), int)
        self.assertIs(type(caso["descarga_min_minutos"]), int)

    def test_la_gui_sigue_aceptando_texto(self):
        self.assertEqual(cfg.validar_parametros(dict(VALIDOS, dias="25"))["dias"], 25)


class TestValidarParametros(unittest.TestCase):
    def test_validos_enteros_y_tipos(self):
        r = cfg.validar_parametros(VALIDOS)
        self.assertEqual(r, VALIDOS)
        self.assertEqual(list(r), list(cfg.PARAMETROS_EDITABLES))
        self.assertIs(type(r["dias"]), int)
        self.assertIs(type(r["probabilidad_incidente"]), float)

    def test_textos_de_la_gui(self):
        r = cfg.validar_parametros({
            "dias": " 23 ", "semilla_base": "0", "trabajadores": "1", "tamano_lote": "10",
            "probabilidad_incidente": "0,25", "demora_incidente_minutos": "0"})
        self.assertEqual(r["dias"], 23)
        self.assertEqual(r["probabilidad_incidente"], 0.25)

    def test_limites_validos(self):
        v = dict(VALIDOS, dias=1, semilla_base=0, trabajadores=1, tamano_lote=1,
                 probabilidad_incidente=0, demora_incidente_minutos=0)
        self.assertEqual(cfg.validar_parametros(v)["probabilidad_incidente"], 0.0)
        v["probabilidad_incidente"] = 1
        self.assertEqual(cfg.validar_parametros(v)["probabilidad_incidente"], 1.0)
        v["probabilidad_incidente"] = "1.0"
        self.assertEqual(cfg.validar_parametros(v)["probabilidad_incidente"], 1.0)

    def test_fuera_de_limites(self):
        malos = [("dias", 0), ("dias", -5), ("semilla_base", -1), ("trabajadores", 0),
                 ("tamano_lote", 0), ("probabilidad_incidente", -0.01),
                 ("probabilidad_incidente", 1.01), ("demora_incidente_minutos", -1)]
        for clave, valor in malos:
            with self.subTest(clave=clave, valor=valor):
                with self.assertRaises(ValueError) as cm:
                    cfg.validar_parametros(dict(VALIDOS, **{clave: valor}))
                self.assertIn(clave, str(cm.exception))

    def test_tipos_invalidos(self):
        malos = [("dias", "abc"), ("dias", ""), ("dias", "1.5"), ("dias", 2.5), ("dias", True),
                 ("dias", None), ("dias", [1]), ("trabajadores", "dos"),
                 ("probabilidad_incidente", "alta"), ("probabilidad_incidente", float("nan")),
                 ("probabilidad_incidente", float("inf")), ("probabilidad_incidente", None),
                 ("demora_incidente_minutos", "2,5"), ("tamano_lote", "1e3")]
        for clave, valor in malos:
            with self.subTest(clave=clave, valor=valor):
                with self.assertRaises(ValueError):
                    cfg.validar_parametros(dict(VALIDOS, **{clave: valor}))

    def test_faltantes_y_tipo_incorrecto(self):
        v = dict(VALIDOS)
        del v["tamano_lote"]
        with self.assertRaises(ValueError) as cm:
            cfg.validar_parametros(v)
        self.assertIn("tamano_lote", str(cm.exception))
        with self.assertRaises(ValueError):
            cfg.validar_parametros([1, 2])

    def test_claves_extra_se_ignoran_y_no_se_muta(self):
        v = dict(VALIDOS, rutas=[1], otra="x")
        copia = copy.deepcopy(v)
        r = cfg.validar_parametros(v)
        self.assertEqual(v, copia)
        self.assertEqual(set(r), set(cfg.PARAMETROS_EDITABLES))


class TestCombinarCaso(unittest.TestCase):
    def test_combina_sin_modificar_original(self):
        caso = cfg.cargar_caso(JSON_ORIGINAL)
        copia = copy.deepcopy(caso)
        nuevo = cfg.combinar_caso(caso, dict(VALIDOS, dias="23", tamano_lote="10"))
        self.assertEqual(caso, copia)
        self.assertEqual(nuevo["dias"], 23)
        self.assertEqual(nuevo["tamano_lote"], 10)
        self.assertEqual(nuevo["rutas"], caso["rutas"])
        self.assertIsNot(nuevo["rutas"], caso["rutas"])

    def test_combinar_rechaza_invalidos(self):
        caso = cfg.cargar_caso(JSON_ORIGINAL)
        with self.assertRaises(ValueError):
            cfg.combinar_caso(caso, dict(VALIDOS, dias=0))


if __name__ == "__main__":
    unittest.main()
