"""Componentes de dibujo y controles compartidos por el borrador de escritorio."""

import math
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPainterPath,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
)

from .jornada import numero

VERDE = "#117550"
MENTA = "#60c79c"
TINTA = "#172721"
GRIS = "#61736c"
NARANJA = "#ec9149"
BORDE = "#e0e8e3"
CENTRO = Qt.AlignmentFlag.AlignCenter
SIN = Qt.PenStyle.NoPen
ESTILO = """
QWidget {color:#172721; font: 13px 'Helvetica Neue';}
QMainWindow,QScrollArea,QWidget#fondo {background:#f3f6f4; border:0;}
QFrame#panel {background:white;border:1px solid #e1e9e4;border-radius:16px;}
QFrame#nav {background:white;border-bottom:1px solid #e1e9e4;}
QLabel {background:transparent;border:none;}
QPushButton {background:white; border:1px solid #dce5df; border-radius:9px;
             font-weight:500;padding:6px 12px;min-height:20px;}
QPushButton:hover {background:#eef7f1;border-color:#93b6a4;}
QPushButton:pressed {background:#d8efe2;}
QPushButton#primario {background:#10734f;border-color:#10734f;color:white;}
QPushButton#primario:hover {background:#085c3e;}
QPushButton#cancelar {background:#fff2ec;color:#ac481c;border-color:#fad2c0;}
QPushButton#tab {background:transparent;border:none;padding:6px 14px;color:#55665e;}
QPushButton#tab:hover {background:#f0f6f3;}
QPushButton#tab:checked {background:#192c24;color:white;}
QPushButton#filtro:checked {background:#e1f5ea;border:1px solid #9ed5b9;color:#106645;}
QPushButton#mini {padding:2px 5px;font-size:15px;min-width:16px;}
QPushButton:disabled,QPushButton#primario:disabled {background:#e8eeeb;color:#8b9992;border-color:#e5ebe8;}
QLineEdit,QSpinBox,QComboBox {background:#fbfcfb;border:1px solid #dce5df;
                 border-radius:8px;padding:7px 10px;selection-background-color:#178663;}
QLineEdit:focus,QSpinBox:focus {border-color:#189963;}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:#dfeae4;}
QSlider::sub-page:horizontal {background:#259364;border-radius:2px;}
QSlider::handle:horizontal {background:white;border:3px solid #16754f;width:10px;
                          height:10px;margin:-6px 0;border-radius:8px;}
QProgressBar {background:#e2eee7;border:0;border-radius:3px;}
QProgressBar::chunk {background:#24a575;border-radius:3px;}
QTableWidget {border:none;background:white;gridline-color:#ebefec;selection-background-color:#eaf7f0;
              selection-color:#142d20;outline:none;}
QHeaderView::section {background:#f4f7f5;color:#596a62;border:none;padding:9px;font-weight:500;}
QToolTip {color:white;background:#18352b;border:none;padding:6px;}
"""

TRAZOS = {
    "logo": "M2 5L12 1L22 5L12 10Z M2 9L12 14L22 9V13L12 18L2 13Z M2 16L12 21L22 16",
    "panel": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "grafico": "M4 20v-6M10 20V4M16 20V9M22 20V2",
    "tiempo": "M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2",
    "config": "M3 6h4m5 0h9M3 17h10m5 0h3M7 6a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M13 17a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0",
    "caja": "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5",
    "dinero": "M2 5h20v14H2zM9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0M5 12h.4M19 12h-.4",
    "camion": "M2 17V5h13v12H9M15 9h4l3 5v3h-2M4 17H2M4 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0M16 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
    "play": "M6 3l14 9-14 9z",
    "pausa": "M6 4h3v16H6zM15 4h3v16h-3z",
    "descargar": "M12 2v13m-5-5 5 5 5-5M4 16v5h16v-5",
    "meta": "M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0M7 12a5 5 0 1 0 10 0a5 5 0 1 0-10 0M12 12h.1",
    "check": "M3 12l6 6L21 5",
    "ruta": "M6 19h11a4 4 0 1 0 0-8H7a3 3 0 1 1 0-6h11M15 2l3 3-3 3",
}


@lru_cache(None)
def icono(nombre, color=VERDE):
    relleno = color if nombre in ("play", "pausa", "logo") else "none"
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<path d="{TRAZOS[nombre]}" fill="{relleno}" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    imagen = QPixmap(72, 72)
    imagen.fill(Qt.GlobalColor.transparent)
    p = QPainter(imagen)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    return QIcon(imagen)


def fila(padre=None, espacio=8, margen=0, vertical=False):
    layout = (QVBoxLayout if vertical else QHBoxLayout)(padre)
    layout.setContentsMargins(margen, margen, margen, margen)
    layout.setSpacing(espacio)
    return layout


def tarjeta(margen=17, espacio=8):
    marco = QFrame()
    marco.setObjectName("panel")
    return marco, fila(marco, espacio, margen, True)


def texto(valor="", tam=13, color=TINTA, peso=400):
    label = QLabel(str(valor))
    label.setStyleSheet(f"font-size:{tam}px;color:{color};font-weight:{peso};")
    return label


def titulo(layout, nombre, icon):
    cab = fila()
    ico = QLabel()
    ico.setPixmap(icono(icon).pixmap(18, 18))
    cab.addWidget(ico)
    cab.addWidget(texto(nombre, 15, TINTA, 600))
    cab.addStretch()
    layout.addLayout(cab)
    return cab


def boton(nombre, funcion, tipo="", icon=None):
    b = QPushButton(nombre)
    b.setObjectName(tipo)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon:
        b.setIcon(icono(icon, "white" if tipo == "primario" else VERDE))
        b.setIconSize(QSize(16, 16))
    b.clicked.connect(lambda: funcion())
    return b


def fuente(px, peso=500):
    f = QFont("Helvetica Neue")
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(peso))
    return f


def rotulo(p, rect, s, tam=12, color=GRIS, peso=500, alineacion=CENTRO):
    p.setPen(QColor(color))
    p.setFont(fuente(tam, peso))
    p.drawText(QRectF(*rect), alineacion, s)


def caja(p, x, y, w, h, color, radio=5):
    p.setPen(SIN)
    p.setBrush(QColor(color) if isinstance(color, str) else color)
    p.drawRoundedRect(QRectF(x, y, w, h), radio, radio)


class Dibujo(QWidget):
    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            self.dibujar(p, self.width(), self.height())
        finally:
            p.end()


class Mosaico(Dibujo):
    """Histograma compacto con escala relativa al máximo de la serie."""

    def __init__(self, color):
        super().__init__()
        self.color = color
        self.valores = []
        self.setFixedSize(98, 42)

    def mostrar(self, valores, titulo):
        self.valores = valores
        self.setToolTip(titulo + "\n" + "  ·  ".join(map(str, valores)))
        self.update()

    def dibujar(self, p, w, h):
        pico = max(self.valores, default=0)
        for i, valor in enumerate(self.valores):
            nivel = max(1, round(4 * valor / pico)) if valor else 0
            for j in range(max(1, nivel)):
                caja(p, 10 * i, h - 8 - 10 * j, 8, 8, self.color if nivel else "#e4ebe8", 1.5)


class Puntualidad(Dibujo):
    porcentaje = 0
    tarde = 0

    def dibujar(self, p, w, h):
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0, QColor("#102820"))
        grad.setColorAt(0.58, QColor("#113c30"))
        grad.setColorAt(1, QColor("#24795a"))
        caja(p, 0, 0, w, h, grad, 16)
        p.setPen(QPen(QColor(150, 249, 194, 60), 1))
        for i in range(25):
            trazo = QPainterPath(QPointF(w * 0.4 + 5 * i, h - 1))
            trazo.cubicTo(w * 0.85, h * 0.87 - i * 3, w * 0.54 + i * 5, h * 0.23, w - 1, 12 + i * 4)
            p.drawPath(trazo)
        izq = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        rotulo(p, (20, 16, w - 40, 20), "Entregas puntuales", 15, "#f2fff8", 600, izq)
        rotulo(p, (18, 38, w - 36, 54), numero(self.porcentaje, 2) + " %", 37, "white", 600, izq)
        rotulo(
            p,
            (20, h - 40, w - 40, 22),
            f"{numero(self.tarde)} entregas tardías",
            13,
            "#bef6d6",
            500,
            izq,
        )


class Medidor(Dibujo):
    valor = 0
    meta = None

    def dibujar(self, p, w, h):
        r = min(w * 0.43, h - 27)
        x, y = w / 2, h - 10
        for i in range(51):
            a = math.pi * i / 50
            t = 8 if i % 5 == 0 else 4
            p.setPen(QPen(QColor("#95a8a0"), 1))
            p.drawLine(
                QPointF(x - (r - 12) * math.cos(a), y - (r - 12) * math.sin(a)),
                QPointF(x - (r - 12 - t) * math.cos(a), y - (r - 12 - t) * math.sin(a)),
            )
        for color, fraccion in [("#e8efeb", 1), (VERDE, self.valor / 100)]:
            p.setPen(QPen(QColor(color), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(x - r, y - r, 2 * r, 2 * r), 2880, -round(fraccion * 2880))
        if self.meta is not None:
            a = math.pi * self.meta
            p.setPen(QPen(QColor(TINTA), 2.5))
            p.drawLine(*[QPointF(x - l * math.cos(a), y - l * math.sin(a)) for l in (r - 9, r + 9)])
        rotulo(
            p,
            (0, y - 48, w, 36),
            numero(self.valor, 0 if self.valor.is_integer() else 2) + " %",
            26,
            TINTA,
            600,
        )
        rotulo(
            p, (0, y - 13, w, 18), "Jornadas" if self.meta is not None else "Ruta completada", 11
        )


class Recorrido(Dibujo):
    """Los puntos representan entregas. El vehículo espera durante la descarga."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(21)
        self.ruta = []

    def situar(self, ruta, minuto, hechas):
        self.ruta = ruta
        self.hechas = hechas
        self.posicion = hechas
        if hechas < len(ruta):
            p = ruta[hechas]
            self.posicion += min(1, (minuto - p.inicio) / max(1, p.llegada - p.inicio))
        self.update()

    def dibujar(self, p, w, h):
        if not self.ruta:
            return
        paso = (w - 22) / len(self.ruta)
        x = 11 + paso * self.posicion
        caja(p, 11, 9, w - 22, 3, "#d2ded8", 1)
        caja(p, 11, 9, x - 11, 3, VERDE, 1)
        for i in range(len(self.ruta) + 1):
            caja(p, 7 + i * paso, 6.5, 8, 8, VERDE if i <= self.hechas else "#c4d5cb", 4)
        if self.hechas < len(self.ruta):
            caja(p, x - 10, 0, 21, 21, VERDE, 7)
            p.drawPixmap(round(x - 7), 3, icono("camion", "white").pixmap(15, 15))


class Barras(Dibujo):
    elegido = Signal(int)
    datos = ()
    dia = 1
    foco = -1

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(135)

    def indice(self, evento):
        return int((evento.position().x() - 27) * len(self.datos) // (self.width() - 28))

    def mouseMoveEvent(self, evento):
        i = self.indice(evento)
        if self.foco != i:
            self.foco = i
            if 0 <= i < len(self.datos):
                d, bien, mal = self.datos[i]
                self.setToolTip(f"Día {d} · {bien} puntuales · {mal} tardías")
            self.update()

    def leaveEvent(self, evento):
        self.foco = -1
        self.update()

    def mousePressEvent(self, evento):
        i = self.indice(evento)
        if 0 <= i < len(self.datos):
            self.elegido.emit(self.datos[i][0])

    def dibujar(self, p, w, h):
        if not self.datos:
            return
        total = sum(self.datos[0][1:])
        ancho = (w - 28) / len(self.datos)
        alto = h - 36
        for i in range(4):
            y = 10 + alto * i / 3
            p.setPen(QPen(QColor(BORDE), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(27, y), QPointF(w, y))
            rotulo(p, (0, y - 9, 19, 18), str(round(total * (3 - i) / 3)), 11)
        for i, (dia, bien, mal) in enumerate(self.datos):
            centro = 27 + ancho * (i + 0.5)
            b = min(34, ancho * 0.66)
            x = centro - b / 2
            activo = dia == self.dia or i == self.foco
            grad = QLinearGradient(0, 10, 0, h - 26)
            grad.setColorAt(0, QColor("#107653" if activo else "#61bc94"))
            grad.setColorAt(1, QColor("#89d9ac" if activo else "#def4e7"))
            caja(p, x, 10, b, alto, grad)
            if mal:
                alto_mal = alto * mal / total
                p.save()
                path = QPainterPath()
                path.addRoundedRect(QRectF(x, 10, b, alto), 5, 5)
                p.setClipPath(path)
                caja(p, x, 10, b, alto_mal, "#f9be89", 0)
                p.setClipRect(QRectF(x, 10, b, alto_mal), Qt.ClipOperation.IntersectClip)
                p.setPen(QPen(QColor("#dd7e35"), 1))
                for z in range(0, int(b + alto_mal), 5):
                    p.drawLine(QPointF(x + z, 10), QPointF(x + z - alto_mal, 10 + alto_mal))
                p.restore()
            if activo:
                caja(p, centro - 17, h - 22, 34, 21, "#e1f4e9", 7)
            rotulo(
                p,
                (centro - ancho / 2, h - 22, ancho, 21),
                str(dia),
                11,
                VERDE if activo else GRIS,
                600 if activo else 400,
            )


class Segmentos(Dibujo):
    valores = ()
    colores = [VERDE, NARANJA, "#769bd1", "#dbe4e0"]

    def dibujar(self, p, w, h):
        x = 0
        for i, n in enumerate(self.valores):
            if n:
                ancho = w * n / sum(self.valores)
                caja(p, x, 0, ancho - 2, h, self.colores[i], 4)
                if i in (1, 2):
                    p.setPen(QPen(QColor(255, 255, 255, 155), 1.2))
                    for j in range(h, int(ancho) - 1, 5):
                        p.drawLine(QPointF(x + j, 0), QPointF(x + j - h, h))
                x += ancho


@lru_cache(None)
def camion(i, ancho):
    hoja = QPixmap(str(Path(__file__).resolve().parents[1] / "recursos" / "camiones.png"))
    mitad = hoja.height() // 2
    img = hoja.copy(0, i * mitad, hoja.width(), mitad)
    img = img.scaledToWidth(ancho * 2, Qt.TransformationMode.SmoothTransformation)
    img.setDevicePixelRatio(2)
    return img
