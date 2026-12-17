"""V11. Probar el inicio con archivos temporales, sin abrir una ventana."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import main
from src.configuracion import cargar_caso


class PruebaArranque(unittest.TestCase):
    def test_archivo_ausente_o_danado(self):
        original = main.ARCHIVO_CASO.read_bytes()
        with TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "caso_distribucion.json"
            for contenido, aviso in [(None, "No se encontró"), ("{", "JSON válido"),
                                     ("{}", "faltan campos")]:
                with self.subTest(contenido=contenido):
                    if contenido is not None:
                        ruta.write_text(contenido, encoding="utf-8")
                    with (
                        patch.object(main.tk, "Tk") as ventana,
                        patch.object(main.messagebox, "showerror") as dialogo,
                        patch.object(main, "cargar_caso", side_effect=lambda _: cargar_caso(ruta)),
                    ):
                        self.assertEqual(main.main(), 1)
                        dialogo.assert_called_once()
                        self.assertIn(aviso, dialogo.call_args.args[1])
                        ventana.return_value.mainloop.assert_not_called()
                        ventana.return_value.destroy.assert_called_once()
        self.assertEqual(main.ARCHIVO_CASO.read_bytes(), original)
