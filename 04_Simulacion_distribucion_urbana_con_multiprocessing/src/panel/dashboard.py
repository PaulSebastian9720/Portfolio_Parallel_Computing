"""Resumen de la simulación y reproducción de una jornada a la vez."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QFrame, QLabel, QSlider, QSpinBox, QWidget

from .componentes import (
    Barras,
    Medidor,
    Mosaico,
    Puntualidad,
    Recorrido,
    Segmentos,
    VERDE,
    GRIS,
    TINTA,
    boton,
    camion,
    fila,
    icono,
    tarjeta,
    texto,
    titulo,
)
from .jornada import hora, numero, resumen_ruta


class Vehiculo(QFrame):
    pulsado = Signal(str)

    def __init__(self, v):
        super().__init__()
        self.v = v
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Filtrar por {v} · Pulsa otra vez para ver toda la flota")
        linea = fila(self, 8, 8)
        foto = QLabel()
        foto.setPixmap(camion(int(v[1]) - 1, 102))
        linea.addWidget(foto)
        info = fila(vertical=True, espacio=4)
        linea.addLayout(info, 1)
        self.nombre = texto(f"Vehículo {v}", 14, TINTA, 600)
        info.addWidget(self.nombre)
        self.estado = texto("", 12)
        info.addWidget(self.estado)
        self.progreso = Recorrido()
        info.addWidget(self.progreso)
        self.setMinimumHeight(72)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pulsado.emit(self.v)

    def actualizar(self, vista, estado, n):
        activo = vista.filtro == self.v
        color, borde = ("#ecf9f0", "#42a773") if activo else ("#f6f8f7", "#edf1ef")
        self.setStyleSheet(
            f"Vehiculo {{background:{color};border:1px solid {borde};border-radius:11px;}}"
        )
        ruta = vista.rutas[self.v]
        detalle = ruta[n].cliente if n < len(ruta) else "Fin"
        self.estado.setText(f"{estado}  ·  {detalle}  ·  {n}/{len(ruta)}")
        self.progreso.situar(ruta, vista.minuto, n)


class Dashboard(QWidget):
    filtro_cambiado = Signal()

    def __init__(self, vista):
        super().__init__()
        self.reloj = QTimer(self)
        self.reloj.setInterval(65)
        self.reloj.timeout.connect(self.avanzar)
        base = fila(self, 12, 0, True)

        fila1 = fila(espacio=12)
        base.addLayout(fila1)
        self.puntualidad = Puntualidad()
        self.puntualidad.setFixedHeight(165)
        fila1.addWidget(self.puntualidad, 33)
        numeros = fila(espacio=9, vertical=True)
        fila1.addLayout(numeros, 26)
        for atributo, nombre, ico, color in [
            ("total", "Total de entregas", "caja", "#29a37a"),
            ("costo", "Costo diario medio", "dinero", "#f49528"),
        ]:
            tarjeta_num, interior = tarjeta(0, 1)
            tarjeta_num.setFixedHeight(78)
            interior.setContentsMargins(14, 7, 14, 7)
            linea = fila(espacio=6)
            interior.addLayout(linea)
            simbolo = QLabel()
            simbolo.setPixmap(icono(ico, TINTA).pixmap(15, 15))
            linea.addWidget(simbolo)
            linea.addWidget(texto(nombre, 13, TINTA, 500))
            linea.addStretch()
            cuerpo = fila(espacio=4)
            interior.addLayout(cuerpo)
            detalle = fila(espacio=0, vertical=True)
            cuerpo.addLayout(detalle, 1)
            valor = texto("", 21, TINTA, 600)
            leyenda = texto("", 12, VERDE if ico == "caja" else "#a55a0b", 500)
            detalle.addWidget(valor)
            detalle.addWidget(leyenda)
            grafico = Mosaico(color)
            cuerpo.addWidget(grafico)
            setattr(self, atributo, valor)
            setattr(self, atributo + "_detalle", leyenda)
            setattr(self, atributo + "_grafico", grafico)
            numeros.addWidget(tarjeta_num)
        card, l = tarjeta(16, 7)
        fila1.addWidget(card, 41)
        card.setFixedHeight(165)
        self.dia_estado = texto("", 12, GRIS)
        titulo(l, "Estado de entregas", "caja").addWidget(self.dia_estado)
        self.segmentos = Segmentos()
        self.segmentos.setFixedHeight(17)
        l.addWidget(self.segmentos)
        leyenda = fila()
        l.addLayout(leyenda)
        self.conteos = []
        for nombre, color in zip(
            ("Puntuales", "Tardías", "En curso", "Pendientes"), self.segmentos.colores
        ):
            item = fila(espacio=2, vertical=True)
            leyenda.addLayout(item, 1)
            item.addWidget(texto(f'<span style="color:{color}">●</span> {nombre}', 12, GRIS))
            num = texto("", 18, TINTA, 600)
            item.addWidget(num)
            self.conteos.append(num)

        fila2 = fila(espacio=12)
        base.addLayout(fila2)
        card, l = tarjeta(15, 5)
        fila2.addWidget(card, 26)
        self.medidor = Medidor()
        titulo(l, "Cumplimiento", "meta")
        self.medidor.setMinimumHeight(116)
        l.addWidget(self.medidor, 1)
        self.meta = texto("", 12, VERDE, 600)
        self.meta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self.meta)
        self.retraso = texto("", 12, GRIS)
        self.retraso.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self.retraso)

        card, l = tarjeta(15, 6)
        fila2.addWidget(card, 43)
        cab = titulo(l, "Entregas por día", "grafico")
        self.prev = boton("‹", lambda: self.pagina(-1), "mini")
        self.sig = boton("›", lambda: self.pagina(1), "mini")
        self.rango = texto("", 12, GRIS)
        for b in (self.prev, self.rango, self.sig):
            cab.addWidget(b)
        l.addWidget(
            texto(
                '<span style="color:#36a776">●</span> Puntuales &nbsp; '
                '<span style="color:#ec9149">●</span> Tardías',
                12,
                GRIS,
            )
        )
        self.barras = Barras()
        self.barras.elegido.connect(self.cambiar_dia)
        l.addWidget(self.barras, 1)
        card, l = tarjeta(15, 8)
        fila2.addWidget(card, 31)
        self.todos = boton("Toda la flota", lambda: self.filtrar(None), "filtro")
        self.todos.setCheckable(True)
        titulo(l, "Nuestra flota", "camion").addWidget(self.todos)
        self.camiones = {}
        for v in ("V1", "V2"):
            veh = Vehiculo(v)
            self.camiones[v] = veh
            veh.pulsado.connect(self.filtrar)
            l.addWidget(veh, 1)

        card, l = tarjeta(15, 7)
        base.addWidget(card)
        cab = titulo(l, "Detalle de rutas", "ruta")
        self.etiqueta = texto("", 12, GRIS)
        cab.addWidget(self.etiqueta)
        linea = fila(espacio=12)
        l.addLayout(linea)
        self.dia = QSpinBox()
        self.dia.setPrefix("Día  ")
        self.dia.setKeyboardTracking(False)
        self.dia.setMinimumWidth(121)
        self.dia.valueChanged.connect(self.cambiar_dia)
        self.play = boton("Reproducir", self.reproducir, "primario", "play")
        self.play.setFixedWidth(126)
        self.hora = texto("", 16, TINTA, 600)
        self.hora.setFixedWidth(52)
        self.deslizador = QSlider(Qt.Orientation.Horizontal)
        self.deslizador.valueChanged.connect(self.mover)
        self.deslizador.sliderPressed.connect(self.pausar)
        self.final = texto("", 12, GRIS)
        for w in (self.dia, self.play, self.hora, self.deslizador, self.final):
            linea.addWidget(w)
        self.tabla = []
        for i, v in enumerate((None, "V1", "V2")):
            cont = QWidget()
            campos = fila(cont, 6, 0)
            l.addWidget(cont)
            valores = []
            for nombre, ancho in zip(
                ("Vehículo", "Ruta", "Entregas", "Salida", "Última entrega", "Retraso", "Estado"),
                (11, 16, 10, 9, 15, 10, 15),
            ):
                celda = texto(
                    nombre if not i else "", 12 if not i else 13, GRIS if not i else TINTA, 500
                )
                campos.addWidget(celda, ancho)
                valores.append(celda)
            if i:
                campos.addWidget(boton("Ver paradas", lambda v=v: self.paradas(v)))
                self.tabla.append((cont, valores))
            else:
                campos.addSpacing(112)
        self.cargar(vista)

    def cargar(self, vista):
        self.vista = vista
        self.dia.blockSignals(True)
        self.dia.setRange(1, vista.dias)
        self.dia.blockSignals(False)
        self.cambiar_dia(vista.dia)

    def cambiar_dia(self, d):
        self.pausar()
        v = self.vista
        v.seleccionar(d)
        self.dia.blockSignals(True)
        self.dia.setValue(d)
        self.dia.blockSignals(False)
        self.deslizador.blockSignals(True)
        self.deslizador.setRange(v.salida, v.fin)
        self.deslizador.setValue(v.fin)
        self.deslizador.blockSignals(False)
        self.final.setText(hora(v.fin))
        self.actualizar()

    def pagina(self, delta):
        self.cambiar_dia(self.barras.datos[0][0] + delta * 10)

    def filtrar(self, veh):
        self.vista.filtro = None if self.vista.filtro == veh else veh
        self.actualizar()
        self.filtro_cambiado.emit()

    def actualizar(self):
        v = self.vista
        total, tarde, costo = v.indicadores()
        self.puntualidad.tarde = tarde
        self.puntualidad.porcentaje = 100 * (total - tarde) / total
        self.puntualidad.update()
        self.total.setText(numero(total))
        self.costo.setText("$ " + numero(costo, 2))
        self.total_detalle.setText(numero(total - tarde) + " a tiempo")
        recargo = tarde * v.caso["penalizacion_entrega_tardia_usd"] / v.dias
        self.costo_detalle.setText("$ " + numero(recargo, 2) + " por tardanzas")
        self.total_grafico.mostrar(
            v.distribucion_entregas(),
            f"Día {v.dia} · Entregas en 10 intervalos de {hora(v.salida)} a {hora(v.fin)}",
        )
        inicio, ultimo, serie = v.penalizaciones()
        self.costo_grafico.mostrar(
            serie, f"Días {inicio}–{ultimo} · Penalizaciones en USD por bloques de hasta 10 días"
        )
        self.todos.setChecked(not v.filtro)
        if v.filtro:
            self.medidor.meta = None
            self.meta.setText(f"Vehículo {v.filtro}   ·   Día {v.dia}")
        else:
            self.medidor.valor = float(v.ind["jornadas_puntuales_pct"])
            self.medidor.meta = v.caso["meta_jornadas_puntuales"]
            meta = numero(self.medidor.meta * 100)
            cumple = v.ind["cumple_meta"]
            self.meta.setText(
                f'Meta {meta} %  ·  <span style="color:{VERDE if cumple else "#b65a22"}">{"Alcanzada" if cumple else "No alcanzada"}</span>'
            )
            self.retraso.setText(
                "Retraso medio  ·  " + numero(v.ind["retraso_promedio_min"], 2) + " min"
            )
        self.medidor.update()
        self.barras.datos = v.barras()
        self.barras.dia = v.dia
        self.barras.update()
        a, b = self.barras.datos[0][0], self.barras.datos[-1][0]
        self.rango.setText(f"{a}–{b}")
        self.prev.setEnabled(a > 1)
        self.sig.setEnabled(b < v.dias)
        self.mover(v.minuto)

    def mover(self, minuto):
        v = self.vista
        v.minuto = minuto
        self.hora.setText(hora(minuto))
        self.dia_estado.setText(f"{v.filtro or 'Flota'}  ·  Día {v.dia}  ·  {hora(minuto)}")
        self.etiqueta.setText(f"Reloj simulado   /   Límite {hora(v.limite)}")
        cuentas = [0] * 4
        for i, (veh, ruta) in enumerate(v.rutas.items()):
            n, tarde, estado = resumen_ruta(ruta, minuto, v.limite)
            self.camiones[veh].actualizar(v, estado, n)
            fila_widget, campos = self.tabla[i]
            fila_widget.setVisible(veh in v.visibles)
            if veh not in v.visibles:
                continue
            curso = int(n < len(ruta))
            for j, k in enumerate((n - tarde, tarde, curso, len(ruta) - n - curso)):
                cuentas[j] += k
            retraso = sum(max(0, p.fin - v.limite) for p in ruta[:n])
            if v.filtro:
                self.medidor.valor = 100 * n / len(ruta)
                self.medidor.update()
                self.retraso.setText(f"{n} de {len(ruta)} entregas   ·   {retraso} min de retraso")
            vals = [
                f"Vehículo {veh}",
                f"{ruta[0].cliente}  →  {ruta[-1].cliente}",
                f"{n} de {len(ruta)}",
                hora(v.salida),
                hora(ruta[n - 1].fin) if n else "—",
                f"{retraso} min",
                estado,
            ]
            for campo, valor in zip(campos, vals):
                campo.setText(valor)
            color, fondo = (
                ("#a45118", "#fff0df")
                if tarde
                else (VERDE, "#e6f7ed")
                if not curso
                else ("#306b9c", "#e6f0fc")
            )
            campos[-1].setStyleSheet(
                f"color:{color};background:{fondo};border-radius:8px;padding:4px 8px;font-size:12px;"
            )
        for label, k in zip(self.conteos, cuentas):
            label.setText(str(k))
        self.segmentos.valores = cuentas
        self.segmentos.update()

    def reproducir(self):
        if self.reloj.isActive():
            self.pausar()
            return
        if self.vista.minuto >= self.vista.fin:
            self.deslizador.setValue(self.vista.salida)
        self.play.setText("Pausar")
        self.play.setIcon(icono("pausa", "white"))
        self.reloj.start()

    def avanzar(self):
        self.deslizador.setValue(self.vista.minuto + 1)
        if self.vista.minuto >= self.vista.fin:
            self.pausar()

    def pausar(self):
        self.reloj.stop()
        self.play.setText("Reproducir")
        self.play.setIcon(icono("play", "white"))

    def paradas(self, veh):
        self.pausar()
        v = self.vista
        panel = QDialog(self)
        panel.setWindowTitle(f"Día {v.dia} · Vehículo {veh}")
        panel.setMinimumWidth(665)
        l = fila(panel, 12, 22, True)
        l.addWidget(
            texto(f"Vehículo {veh}   /   Día {v.dia}   /   {hora(v.minuto)}", 19, TINTA, 600)
        )
        l.addWidget(
            texto(
                "Horarios simulados de la jornada completa. El estado sigue el reloj seleccionado.",
                13,
                GRIS,
            )
        )
        for p in [None] + v.rutas[veh]:
            linea = fila()
            l.addLayout(linea)
            valores = (
                ["Parada", "Salida", "Llegada", "Descarga", "Incidente", "Fin", "Estado"]
                if not p
                else [
                    p.cliente,
                    hora(p.inicio),
                    hora(p.llegada),
                    f"{p.fin - p.llegada} min",
                    f"+{v.caso['demora_incidente_minutos']} min" if p.incidente else "—",
                    hora(p.fin),
                    p.estado(v.minuto, v.limite),
                ]
            )
            for j, s in enumerate(valores):
                linea.addWidget(texto(s, 13, TINTA if p else GRIS, 500), 3 if j == 6 else 2)
        l.addWidget(boton("Volver al panel", panel.accept, "primario"))
        panel.exec()
