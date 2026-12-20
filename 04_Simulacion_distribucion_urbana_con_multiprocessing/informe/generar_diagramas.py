"""Genera los diagramas de clases y de procesos en SVG (y PNG si hay Google Chrome).
Uso, desde la raíz:  .venv/bin/python informe/generar_diagramas.py
Los diagramas reflejan src/ tal como está (clases y mensajes reales).
"""
import subprocess
from html import escape
from pathlib import Path

SALIDA = Path(__file__).resolve().parent / "diagramas"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FUENTE = "Helvetica, Arial, sans-serif"


class Lienzo:
    def __init__(self, ancho, alto):
        self.w, self.h, self.p = ancho, alto, []

    def texto(self, x, y, t, tam=13, peso="normal", color="#1E293B", ancla="start", cursiva=False):
        est = ' font-style="italic"' if cursiva else ""
        self.p.append(f'<text x="{x}" y="{y}" font-size="{tam}" font-weight="{peso}" fill="{color}" '
                      f'text-anchor="{ancla}"{est}>{escape(t)}</text>')

    def caja(self, x, y, w, h, fondo="#FFFFFF", borde="#334155", rx=6, trazo=1.5, guion=None):
        d = f' stroke-dasharray="{guion}"' if guion else ""
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fondo}" '
                      f'stroke="{borde}" stroke-width="{trazo}"{d}/>')

    def linea(self, x1, y1, x2, y2, color="#334155", flecha=True, guion=None, ancho=1.6, rombo=False):
        d = f' stroke-dasharray="{guion}"' if guion else ""
        fin = ' marker-end="url(#flecha)"' if flecha else ""
        ini = ' marker-start="url(#rombo)"' if rombo else ""
        self.p.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
                      f'stroke-width="{ancho}"{d}{fin}{ini}/>')

    def poli(self, puntos, color="#334155", guion=None, flecha=True):
        pts = " ".join(f"{x},{y}" for x, y in puntos)
        d = f' stroke-dasharray="{guion}"' if guion else ""
        fin = ' marker-end="url(#flecha)"' if flecha else ""
        self.p.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6"{d}{fin}/>')

    def clase(self, x, y, w, nombre, atributos, metodos, estereotipo=None, color="#DBEAFE"):
        alto_cab = 40 if estereotipo else 28
        h = alto_cab + 8 + 17 * len(atributos) + 10 + 17 * len(metodos) + 8
        self.caja(x, y, w, h)
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{alto_cab}" rx="6" fill="{color}" '
                      f'stroke="#334155" stroke-width="1.5"/>')
        yy = y + 17
        if estereotipo:
            self.texto(x + w / 2, yy, f"«{estereotipo}»", 11, color="#475569", ancla="middle")
            yy += 16
        self.texto(x + w / 2, yy, nombre, 14, "bold", ancla="middle")
        yy = y + alto_cab + 17
        for a in atributos:
            self.texto(x + 10, yy, a, 11.5, color="#334155")
            yy += 17
        self.linea(x, yy - 9, x + w, yy - 9, flecha=False, ancho=1)
        yy += 8
        for m in metodos:
            self.texto(x + 10, yy, m, 11.5, color="#0F172A")
            yy += 17
        return h

    def guardar(self, nombre):
        defs = ('<defs><marker id="flecha" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" '
                'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#334155"/></marker>'
                '<marker id="rombo" viewBox="0 0 14 10" refX="0" refY="5" markerWidth="13" markerHeight="9" '
                'orient="auto"><path d="M0,5 L7,0 L14,5 L7,10 z" fill="#334155"/></marker></defs>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}" font-family="{FUENTE}">{defs}'
               f'<rect width="100%" height="100%" fill="#FFFFFF"/>' + "".join(self.p) + "</svg>")
        ruta = SALIDA / f"{nombre}.svg"
        ruta.write_text(svg, encoding="utf-8")
        return ruta


def diagrama_clases():
    L = Lienzo(1240, 930)
    L.texto(620, 30, "Diagrama de clases y módulos (src/)", 18, "bold", ancla="middle")
    # Capa de presentación (Vía, PySide6)
    L.clase(60, 70, 330, "Ventana", [
        "- caso: dict      - motor: Motor", "- timer: QTimer   - registros: list[dict]",
        "- activo: bool    - cerrando: bool"],
        ["+ iniciar(modo)", "+ detener()", "+ sondear()   «QTimer 0 ms»", "+ registrar(r)   + exportar()",
         "+ closeEvent(event)"], "QMainWindow", "#E0F2FE")
    L.clase(60, 300, 330, "Dashboard", ["- vista: Vista", "- filtro de vehículo, día, página"],
            ["+ cargar(vista)", "+ cambiar_dia(d)  + filtrar(veh)", "+ reproducir()  + pausar()"],
            "QWidget", "#E0F2FE")
    L.linea(225, 267, 225, 300, flecha=False, rombo=True)
    L.texto(233, 290, "1", 11)
    L.clase(60, 480, 330, "Vista", ["- caso  - dias  - ind: dict", "- filtro  - ejemplo: bool"],
            ["+ seleccionar(dia)", "+ indicadores()  + barras()", "+ penalizaciones()"],
            "reconstruye jornadas visibles", "#E0F2FE")
    L.linea(225, 440, 225, 480)
    L.texto(233, 465, "usa", 11)
    L.clase(60, 690, 330, "configuracion", [], [
        "+ cargar_caso(ruta) : dict", "+ validar_parametros(valores)",
        "+ combinar_caso(caso, parametros)", "+ hora_a_minutos(texto)"], "módulo", "#F1F5F9")
    L.clase(60, 840, 330, "exportacion", [], ["+ exportar_csv(ruta, registros)"], "módulo", "#F1F5F9")
    L.poli([(60, 240), (30, 240), (30, 750), (60, 750)], guion="5,4")
    L.poli([(30, 875), (60, 875)], guion="5,4")
    L.poli([(30, 750), (30, 875)], guion="5,4", flecha=False)
    L.texto(6, 228, "«usa»", 11, color="#475569")
    # Fachada y ejecuciones
    L.clase(500, 70, 300, "Motor", ["- ejecucion", "- cerrando: bool"],
            ["+ iniciar(modo, caso)", "+ consultar() : dict", "+ cancelar()", "+ cerrar()"], "fachada", "#FEF3C7")
    L.linea(390, 130, 500, 130)
    L.texto(445, 122, "usa", 11, ancla="middle")
    L.clase(470, 340, 300, "EjecutorSecuencial", ["- caso  - resultados: Acumulador", "- estado  - inicio  - fin"],
            ["+ avanzar()   «bloque corto»", "+ cancelar()", "+ resumen() : dict"], color="#DCFCE7")
    L.clase(820, 340, 380, "CoordinadorParalelo", [
        "- caso  - resultados: Acumulador", "- contexto: spawn  - evento: Event",
        "- tareas: Queue  - mensajes: Queue", "- procesos: {pid: Process}", "- pendientes: {id_lote: días}",
        "- estado  - error  - inicio  - fin"],
        ["+ avanzar()   «sin bloquear»", "+ cancelar()   «activa el Event»", "+ resumen() : dict",
         "- _despachar()  - _recibir()  - _finalizar()"], color="#DCFCE7")
    L.linea(620, 238, 620, 340)
    L.texto(628, 300, "0..1", 11)
    L.poli([(740, 238), (740, 290), (1010, 290), (1010, 340)])
    L.texto(1018, 310, "0..1 (una ejecución a la vez)", 11)
    # Consolidación
    L.clase(470, 640, 300, "Acumulador", ["- dias: int", "- totales: dict[str, int]", "- meta: float"],
            ["+ agregar(totales, dias)", "+ indicadores(completa) : dict"], color="#FCE7F3")
    L.linea(620, 479, 620, 640)
    L.texto(628, 570, "1", 11)
    L.poli([(900, 564), (900, 600), (720, 600), (720, 640)])
    L.texto(910, 590, "1", 11)
    # Funciones importables por los procesos
    L.clase(900, 640, 300, "trabajador", [], ["+ ejecutar_trabajador(caso, tareas,", "     resultados, cancelar, simular_dia)"],
            "módulo", "#F1F5F9")
    L.clase(900, 770, 300, "simulador", [], ["+ simular_dia(caso, id_dia) : dict"], "módulo", "#F1F5F9")
    L.linea(1050, 564, 1050, 640, guion="5,4")
    L.texto(1058, 610, "Process(target=…) × p", 11, color="#475569")
    L.linea(1050, 740, 1050, 770, guion="5,4")
    L.texto(1058, 752, "recibe simular_dia", 11, color="#475569")
    # Leyenda
    L.caja(470, 800, 380, 106, "#F8FAFC", "#CBD5E1")
    for i, t in enumerate(("Flecha continua: asociación/uso · rombo: composición.",
                           "Línea discontinua: dependencia (importa o invoca).",
                           "EjecutorSecuencial y el trabajador invocan simular_dia.",
                           "Azul: presentación · ámbar: fachada · verde: ejecución",
                           "rosa: consolidación · gris: módulos de funciones.")):
        L.texto(484, 820 + i * 17, t, 11.5)
    return L.guardar("diagrama_clases")


def diagrama_procesos():
    L = Lienzo(1240, 790)
    L.texto(620, 30, "Flujo de procesos y mensajes (modo multiproceso)", 18, "bold", ancla="middle")
    L.caja(30, 55, 520, 640, "#F8FAFC", "#64748B", 10, 2)
    L.texto(290, 80, "PROCESO PRINCIPAL (ventana Vía · PySide6)", 14, "bold", ancla="middle")
    for y, t in ((110, "Ventana.sondear()  ·  QTimer(0 ms)"), (190, "Motor.consultar()"),
                 (270, "CoordinadorParalelo.avanzar()")):
        L.caja(70, y, 440, 50, "#E0F2FE")
        L.texto(290, y + 30, t, 13, "bold", ancla="middle")
    L.linea(290, 160, 290, 190)
    L.linea(290, 240, 290, 270)
    L.caja(70, 350, 440, 140, "#FEF3C7")
    L.texto(80, 372, "avanzar() en cada consulta:", 12, "bold")
    for i, t in enumerate(("1. crea procesos (spawn), máx. 2 por ciclo", "2. revisa exitcode de los hijos",
                           "3. drena mensajes con get_nowait() (≤128)",
                           "4. despacha lotes con put_nowait() (cola acotada)",
                           "5. con todos los códigos de salida: join + cierre de colas")):
        L.texto(84, 392 + i * 19, t, 12)
    L.linea(290, 320, 290, 350)
    L.caja(70, 515, 440, 70, "#FCE7F3")
    L.texto(290, 540, "Acumulador.agregar(totales, dias)", 13, "bold", ancla="middle")
    L.texto(290, 560, "consolidación global · detección de duplicados/faltantes", 11.5, ancla="middle")
    L.linea(290, 490, 290, 515)
    L.caja(70, 610, 440, 62, "#F1F5F9")
    L.texto(290, 634, "Estados: ejecutando → cancelando → cancelada", 12, ancla="middle")
    L.texto(290, 654, "ejecutando → completa | error  ·  cierre → cerrando → cerrado", 12, ancla="middle")
    # Colas y evento
    L.caja(640, 110, 220, 72, "#FFEDD5", "#C2410C")
    L.texto(750, 138, "Queue de tareas", 14, "bold", ancla="middle")
    L.texto(750, 158, "(id_lote, inicio, fin)  ·  None", 12, ancla="middle")
    L.caja(640, 330, 220, 72, "#FFEDD5", "#C2410C")
    L.texto(750, 358, "Queue de resultados", 14, "bold", ancla="middle")
    L.texto(750, 378, "«lote» · «error» · «salida»", 12, ancla="middle")
    L.caja(640, 520, 220, 72, "#FEE2E2", "#B91C1C")
    L.texto(750, 548, "Event «cancelar»", 14, "bold", ancla="middle")
    L.texto(750, 568, "set() por cancelación o fallo", 12, ancla="middle")
    # Trabajadores (p procesos idénticos)
    L.caja(940, 70, 280, 570, "#ECFDF5", "#15803D", 10, 2)
    L.texto(1080, 96, "TRABAJADORES 1 … p", 14, "bold", ancla="middle")
    L.texto(1080, 116, "Process (spawn) · cada uno con su PID", 12, ancla="middle", color="#475569")
    linea_t = ("ejecutar_trabajador(...) repite:", "1. get(timeout=0,1 s), sin empty()/qsize()",
               "2. si recibe None (centinela): terminar", "3. por cada día del lote:",
               "      · if cancelar.is_set(): salir", "      · simular_dia(caso, id_dia)",
               "      · sumar al acumulador local", "4. put({tipo:'lote', totales, …})",
               "5. si falla: put({tipo:'error', …})", "6. finally: put({tipo:'salida', pid})")
    for j, t in enumerate(linea_t):
        L.texto(954, 150 + j * 27, t, 11.5, "bold" if j == 0 else "normal")
    L.texto(1080, 450, "Cada trabajador genera sus jornadas", 11.5, ancla="middle", color="#475569")
    L.texto(1080, 468, "localmente: no se envían viajes ni descargas,", 11.5, ancla="middle", color="#475569")
    L.texto(1080, 486, "solo un resumen por lote.", 11.5, ancla="middle", color="#475569")
    # Flechas
    L.poli([(550, 295), (595, 295), (595, 146), (640, 146)])
    L.texto(572, 314, "put_nowait", 11, ancla="middle")
    L.poli([(640, 366), (550, 366)])
    L.texto(595, 358, "get_nowait", 11, ancla="middle")
    L.poli([(550, 556), (640, 556)])
    L.texto(595, 548, "set()", 11, ancla="middle")
    L.poli([(860, 146), (940, 146)])
    L.texto(900, 138, "get", 11, ancla="middle")
    L.poli([(940, 366), (860, 366)])
    L.texto(900, 358, "put", 11, ancla="middle")
    L.poli([(860, 556), (940, 556)], guion="5,4")
    L.texto(900, 548, "is_set()", 11, ancla="middle")
    L.texto(620, 725, "Cierre normal: un centinela (None) por trabajador → «salida» → join() después de drenar los mensajes.", 12.5)
    L.texto(620, 746, "La cancelación es cooperativa (Event); terminate() no se usa como procedimiento normal.", 12.5)
    return L.guardar("diagrama_procesos")


def a_png(svg, ancho, alto):
    png = svg.with_suffix(".png")
    if not Path(CHROME).exists():
        return None
    html = svg.with_suffix(".tmp.html")
    html.write_text(f'<html><body style="margin:0"><img src="{svg.name}"></body></html>', encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    f"--screenshot={png}", f"--window-size={ancho},{alto}", "--force-device-scale-factor=2",
                    html.as_uri()], capture_output=True, timeout=60)
    html.unlink(missing_ok=True)
    return png


if __name__ == "__main__":
    SALIDA.mkdir(parents=True, exist_ok=True)
    for f, (w, h) in ((diagrama_clases, (1240, 930)), (diagrama_procesos, (1240, 790))):
        svg = f()
        print(svg, a_png(svg, w, h))
