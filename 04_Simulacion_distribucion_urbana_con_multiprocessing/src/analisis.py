"""Validar las 18 filas, agrupar por modo y preparar figuras para el informe."""

import csv
import math
from pathlib import Path
from statistics import mean

from src.exportacion import COLUMNAS
from src.mediciones import DESTINO, PLAN
from src.panel.jornada import numero


def resumir(ruta):
    tiempos = {}
    indicadores = {}
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if lector.fieldnames != list(COLUMNAS):
            raise ValueError("Columnas incorrectas")
        for fila in lector:
            n, rep = int(fila["dias"]), int(fila["repeticion"])
            p = int(fila["trabajadores"] or 0)
            clave = n, rep, p
            t = float(fila["segundos"])
            if (clave not in PLAN or clave in tiempos or None in fila
                    or fila["modo"] != ("multiproceso" if p else "secuencial")
                    or fila["trabajadores"] != str(p or "")
                    or int(fila["dias_completados"]) != n or fila["estado"] != "completa"
                    or fila["semilla_base"] != "2026" or fila["tamano_lote"] != "100"
                    or float(fila["probabilidad_incidente"]) != 0.1
                    or fila["demora_incidente_minutos"] != "20"
                    or not math.isfinite(t) or t <= 0):
                raise ValueError(f"Registro incorrecto o duplicado en la línea {lector.line_num}")
            tiempos[clave] = t
            datos = tuple(fila[k] for k in COLUMNAS[11:])
            if (indicadores.setdefault(n, datos) != datos
                    or not all(math.isfinite(float(x)) for x in datos[:-1])
                    or datos[-1] not in ("true", "false")):
                raise ValueError(f"Indicadores inconsistentes para {n} días")
    if len(tiempos) != len(PLAN):
        raise ValueError("Se necesitan las 18 ejecuciones completas")
    resumen = []
    for n in (10000, 100000):
        for p in (0, 1, 2):
            t = [tiempos[n, rep, p] for rep in (1, 2, 3)]
            promedio = mean(t)
            if not p:
                referencia = promedio
            s = referencia / promedio
            resumen.append(dict(
                dias=n, modo="multiproceso" if p else "secuencial", trabajadores=p or "",
                t1_s=t[0], t2_s=t[1], t3_s=t[2], promedio_s=promedio, minimo_s=min(t),
                maximo_s=max(t), dias_por_segundo=n / promedio,
                aceleramiento=s if p else "", eficiencia_pct=100 * s / p if p else "",
            ))
    return resumen


def graficar(filas, carpeta):
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    tinta, gris, verde = "#14372d", "#516963", "#098261"
    colores = (tinta, "#d9822d", verde)
    etiquetas = ("Secuencial", "1 trabajador", "2 trabajadores")

    def texto(x, y, valor, tam=17, color=tinta, peso=400, ancla="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{tam}" font-weight="{peso}" '
                   f'text-anchor="{ancla}" fill="{color}">{valor}</text>')

    def barra(x, y, ancho, color, alto=22):
        svg.append(f'<rect x="{x}" y="{y}" width="{ancho}" height="{alto}" rx="4" fill="{color}"/>')

    for nombre, titulo, nota in (
        ("tiempos", "Tiempo medio de ejecución", "Segundos · Tres repeticiones por modo · Escala propia para cada tamaño"),
        ("aceleramiento", "Aceleramiento y eficiencia", "Referencia secuencial = 1× · Eficiencia = aceleramiento / trabajadores"),
    ):
        svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="416" font-family="Arial">',
               '<rect width="1120" height="416" fill="white"/>']
        texto(32, 46, titulo, 30, peso=700)
        texto(32, 78, nota, 18, gris)
        es_tiempo = nombre == "tiempos"
        clave = "promedio_s" if es_tiempo else "aceleramiento"
        for i in (0, 1):
            x = 32 + i * 546
            grupo = filas[i * 3:i * 3 + 3]
            texto(x, 137, numero(grupo[0]["dias"]) + " días", 23, peso=700)
            barra(x, 152, 505, "#d5e3de", 2)
            escala = (max(r[clave] for r in grupo) if es_tiempo else
                      max(2, max(r[clave] or 1 for r in filas)))
            for j, r in enumerate(grupo):
                y = 181 + j * 55
                texto(x, y + 17, etiquetas[j])
                valor = r[clave] or 1
                ancho = 247 if es_tiempo else 190
                barra(x + 140, y, ancho, "#ecf2ef")
                barra(x + 140, y, ancho * valor / escala, colores[j])
                if es_tiempo:
                    texto(x + 504, y + 18, numero(valor, 5) + " s", 18, tinta, 700, "end")
                else:
                    texto(x + 409, y + 18, numero(valor, 2) + "×", 18, tinta, 700, "end")
                    e = numero(r["eficiencia_pct"], 1) + " %" if j else "—"
                    texto(x + 504, y + 18, e, 17, gris, 400, "end")
        texto(32, 384, "Semilla 2026   /   Lote 100   /   Incidentes 10 %   /   Demora 20 min", 16, gris)
        texto(1080, 384, "18 ejecuciones", 16, gris, 400, "end")
        svg.append("</svg>")
        imagen = QImage(2240, 832, QImage.Format.Format_RGB32)
        render = QSvgRenderer("".join(svg).encode())
        if not render.isValid():
            raise ValueError("Gráfica no válida")
        with QPainter(imagen) as pintor:
            render.render(pintor)
        if not imagen.save(str(carpeta / f"{nombre}.png")):
            raise OSError("No se pudo guardar la gráfica")


def main():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication([])
    filas = resumir(DESTINO)
    with (DESTINO.parent / "resumen.csv").open("w", encoding="utf-8", newline="") as archivo:
        salida = csv.DictWriter(archivo, fieldnames=filas[0].keys())
        salida.writeheader()
        salida.writerows(filas)
    graficar(filas, DESTINO.parent)
    app.quit()


if __name__ == "__main__":
    main()
