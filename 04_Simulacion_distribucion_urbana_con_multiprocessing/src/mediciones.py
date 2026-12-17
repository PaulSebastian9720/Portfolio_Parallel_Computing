"""Mediciones de la sección 8 mediante los controles reales del panel."""

import hashlib
from pathlib import Path
import traceback

from src.configuracion import cargar_caso
from src.exportacion import exportar_csv

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "resultados" / "mediciones.csv"
CASO_SHA256 = "1a6c3ddaac08762f3dce6af965af742d8ef75c66bc790cb77cf02638d30a821f"
PLAN = [(n, rep, p) for n in (10000, 100000) for rep in (1, 2, 3) for p in (0, 1, 2)]


def main():
    # Mantener Qt fuera de los procesos iniciados mediante spawn.
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from src.interfaz import CLAVES_INDICADORES
    from src.panel.ventana import Ventana

    if DESTINO.exists():
        raise SystemExit(f"Conserva el CSV existente antes de repetir las mediciones: {DESTINO}")
    archivo = RAIZ / "caso_distribucion.json"
    if hashlib.sha256(archivo.read_bytes()).hexdigest() != CASO_SHA256:
        raise SystemExit("El JSON no coincide con el caso original de la guía.")
    capturas = DESTINO.parent / "capturas"
    capturas.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setStyle("Fusion")
    ventana = Ventana(cargar_caso(archivo))
    referencias = {}
    terminado = False

    def capturar(nombre):
        app.processEvents()
        if not ventana.grab().save(str(capturas / f"{nombre}.png")):
            raise OSError(f"No se guardó la captura {nombre}")

    def paso(indice=0, comprobar=False):
        nonlocal terminado
        try:
            if ventana.cerrando or not ventana.isVisible():
                return
            if indice == len(PLAN):
                if len(ventana.registros) != len(PLAN):
                    raise RuntimeError("Cantidad de registros inesperada")
                exportar_csv(DESTINO, ventana.registros)
                terminado = True
                for i, nombre in enumerate(("rendimiento", "historial", "configuracion"), 1):
                    ventana.ir(i)
                    capturar(nombre)
                ventana.close()
                return
            n, rep, p = PLAN[indice]
            if not comprobar:
                ventana.ir(3)
                ventana.entradas["dias"].setText(str(n))
                ventana.entradas["trabajadores"].setText(str(p or 2))
                ventana.guardar.click()
                ventana.ir(0)
                app.processEvents()
                (ventana.mp if p else ventana.sec).click()
                if not ventana.activo:
                    raise RuntimeError(ventana.aviso.text() or "No se inició el cálculo")
            if ventana.activo:
                QTimer.singleShot(25, lambda: paso(indice, True))
                return

            fila = ventana.registros[indice]
            esperado = dict(dias=n, dias_completados=n, estado="completa", repeticion=rep,
                            trabajadores=p or "", modo="multiproceso" if p else "secuencial",
                            semilla_base=2026, tamano_lote=100, probabilidad_incidente=0.1,
                            demora_incidente_minutos=20)
            if any(fila[k] != v for k, v in esperado.items()) or fila["segundos"] <= 0:
                raise RuntimeError(f"Ejecución inesperada: {fila}")
            datos = tuple(fila[k] for k in CLAVES_INDICADORES)
            totales = ventana.motor.ejecucion.resultados.totales.copy()
            if referencias.setdefault(n, (datos, totales)) != (datos, totales):
                raise RuntimeError("Resultados distintos para un mismo tamaño")
            print(indice + 1, n, rep, p, fila["segundos"], flush=True)
            if rep == 3 and p == 2:
                print(totales, flush=True)
                capturar(f"dashboard_{n}")
            QTimer.singleShot(150, lambda: paso(indice + 1))
        except Exception:
            traceback.print_exc()
            ventana.close()
            app.exit(1)

    ventana.show()
    QTimer.singleShot(350, paso)
    codigo = app.exec()
    if not terminado:
        raise SystemExit("Sesión interrumpida. No se exportaron datos parciales.")
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
