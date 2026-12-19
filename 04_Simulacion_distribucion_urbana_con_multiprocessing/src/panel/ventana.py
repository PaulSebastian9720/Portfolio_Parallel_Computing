"""Panel de distribución urbana. La sesión de pruebas y la exportación oficial son independientes."""

from time import monotonic
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from src.configuracion import PARAMETROS_EDITABLES, combinar_caso, validar_parametros
from src.exportacion import exportar_csv
from src.interfaz import ETIQUETAS, ESTADOS_FINALES, construir_registro, comparar
from src.motor import Motor
from .componentes import (
    camion,
    ESTILO,
    GRIS,
    TINTA,
    VERDE,
    boton,
    fila,
    icono,
    tarjeta,
    texto,
    titulo,
)
from .dashboard import Dashboard
from .jornada import Vista, numero


def tabla(nombres):
    t = QTableWidget(0, len(nombres))
    t.setHorizontalHeaderLabels(nombres)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(42)
    t.setShowGrid(False)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setMinimumHeight(170)
    return t


def agregar_fila(t, valores):
    i = t.rowCount()
    t.insertRow(i)
    for j, s in enumerate(valores):
        celda = QTableWidgetItem(str(s))
        celda.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setItem(i, j, celda)


def modo_nombre(modo, p):
    return "Secuencial" if modo == "secuencial" else f"Paralelo · {p} proc."


class Ventana(QMainWindow):
    def __init__(self, caso):
        super().__init__()
        self.caso = caso
        self.original = caso
        self.motor = Motor()
        self.activo = self.cerrando = False
        self.registros = []
        self.setWindowTitle("Vía · Distribución urbana en Cuenca")
        self.setStyleSheet(ESTILO)
        self.resize(1250, 805)
        self.setMinimumSize(960, 620)
        central = QWidget()
        central.setObjectName("fondo")
        self.setCentralWidget(central)
        base = fila(central, 0, 0, True)
        nav = QFrame()
        nav.setObjectName("nav")
        barra = fila(nav, 5)
        barra.setContentsMargins(28, 12, 28, 12)
        marca = QLabel()
        marca.setPixmap(icono("logo").pixmap(30, 30))
        barra.addWidget(marca)
        barra.addWidget(texto("Vía", 24, TINTA, 700))
        barra.addStretch()
        self.tabs = []
        for i, (nombre, ico) in enumerate(
            [
                ("Dashboard", "panel"),
                ("Rendimiento", "grafico"),
                ("Historial", "tiempo"),
                ("Configuración", "config"),
            ]
        ):
            b = boton(nombre, lambda i=i: self.ir(i), "tab", ico)
            b.setCheckable(True)
            self.tabs.append((b, ico))
            barra.addWidget(b)
        barra.addStretch()
        barra.addSpacing(65)
        base.addWidget(nav)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        cuerpo = QWidget()
        cuerpo.setObjectName("fondo")
        cuerpo.setMinimumWidth(1100)
        scroll.setWidget(cuerpo)
        base.addWidget(scroll, 1)
        contenido = fila(cuerpo, 12, 0, True)
        contenido.setContentsMargins(26, 15, 26, 18)
        cab = fila(espacio=9)
        tit = fila(espacio=1, vertical=True)
        self.nombre = texto("", 25, TINTA, 600)
        self.subtitulo = texto("", 13, GRIS)
        tit.addWidget(self.nombre)
        tit.addWidget(self.subtitulo)
        cab.addLayout(tit, 1)
        self.sec = boton("Secuencial", lambda: self.iniciar("secuencial"), icon="play")
        self.mp = boton("Multiproceso", lambda: self.iniciar("multiproceso"), "primario", "play")
        self.cancelar = boton("Cancelar", self.detener, "cancelar")
        self.cancelar.hide()
        for w in (self.sec, self.mp, self.cancelar):
            cab.addWidget(w)
        contenido.addLayout(cab)
        self.aviso = texto("", 13, "#994512", 500)
        self.aviso.setWordWrap(True)
        self.aviso.hide()
        contenido.addWidget(self.aviso)
        self.progreso = QProgressBar()
        self.progreso.setTextVisible(False)
        self.progreso.setFixedHeight(6)
        self.progreso.hide()
        contenido.addWidget(self.progreso)
        self.paginas = QStackedWidget()
        self.panel = Dashboard(Vista.muestra(caso))
        self.panel.filtro_cambiado.connect(self.actualizar_titulo)
        self.paginas.addWidget(self.panel)
        self.paginas.addWidget(self.rendimiento())
        self.paginas.addWidget(self.historial())
        self.paginas.addWidget(self.configuracion())
        contenido.addWidget(self.paginas, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sondear)
        self.ir(0)
        self.comparacion()

    def ir(self, i):
        self.panel.pausar()
        self.aviso.hide()
        self.paginas.setCurrentIndex(i)
        for j, (b, ico) in enumerate(self.tabs):
            b.setChecked(i == j)
            b.setIcon(icono(ico, "white" if i == j else GRIS))
        self.nombre.setText(
            ["Distribución urbana", "Rendimiento", "Historial de ejecuciones", "Configuración"][i]
        )
        self.actualizar_titulo()

    def actualizar_titulo(self):
        v = self.panel.vista
        if self.paginas.currentIndex() == 0:
            self.nombre.setText(
                "Distribución urbana" + (f"   /   Vehículo {v.filtro}" if v.filtro else "")
            )
        self.subtitulo.setVisible(self.paginas.currentIndex() == 0)
        origen = "Ejemplo" if v.ejemplo else "Último resultado"
        c = self.caso
        resumen = f"{origen} · {numero(v.dias)} días"
        cambia = any(v.caso[k] != c[k] for k in PARAMETROS_EDITABLES if k != "trabajadores")
        if cambia or v.dias != c["dias"]:
            etiqueta = "En ejecución" if self.activo else "Próxima ejecución"
            resumen += f"   /   {etiqueta} · {numero(c['dias'])} días"
        self.subtitulo.setText(
            f"{resumen}   /   Semilla {c['semilla_base']}   /   Lote {numero(c['tamano_lote'])}"
            f"   /   Incidentes {numero(c['probabilidad_incidente'] * 100, 2)} % · {c['demora_incidente_minutos']} min"
        )
        self.mp.setText(f"Multiproceso  ·  {self.caso['trabajadores']}")
        for b in (self.mp, self.sec):
            b.setToolTip(
                "Iniciar con "
                + numero(self.caso["dias"])
                + " días y lote "
                + numero(self.caso["tamano_lote"])
            )

    def rendimiento(self):
        pagina = QWidget()
        l = fila(pagina, 12, 0, True)
        card, interior = tarjeta(20, 13)
        cab = titulo(interior, "Tiempo de ejecución", "tiempo")
        self.grupos = QComboBox()
        self.grupos.setMinimumWidth(350)
        self.grupos.currentIndexChanged.connect(self.comparacion)
        cab.addWidget(self.grupos)
        self.barras = fila(espacio=8, vertical=True)
        interior.addLayout(self.barras)
        l.addWidget(card)
        card, interior = tarjeta(20, 13)
        titulo(interior, "Comparación por modo", "grafico")
        interior.addWidget(
            texto(
                "Último resultado completo por modo. Una barra más corta significa menos tiempo.",
                13,
                GRIS,
            )
        )
        self.comparativa = tabla(["Modo", "Segundos", "Días / s", "Aceleramiento", "Eficiencia"])
        interior.addWidget(self.comparativa)
        interior.addWidget(
            texto(
                "Aceleramiento = tiempo secuencial / tiempo paralelo     ·     Eficiencia = aceleramiento / trabajadores",
                13,
                GRIS,
            )
        )
        l.addWidget(card, 1)
        return pagina

    def comparacion(self):
        while self.barras.count():
            self.barras.takeAt(0).widget().deleteLater()
        self.comparativa.setRowCount(0)
        grupo = self.grupos.currentData()
        datos = [f for f in comparar(self.registros) if f["config"] == grupo]
        if not datos:
            self.barras.addWidget(
                texto(
                    "Ejecuta ambos modos con los mismos parámetros para comparar sus tiempos.",
                    14,
                    GRIS,
                )
            )
            return
        mayor = max(f["segundos"] for f in datos)
        for f in datos:
            nombre = modo_nombre(f["modo"], f["procesos"])
            seg, s, e = (f[k] for k in ("segundos", "aceleramiento", "eficiencia"))
            linea = QWidget()
            caja = fila(linea, 18)
            label = texto(nombre, 14, TINTA, 500)
            label.setFixedWidth(145)
            caja.addWidget(label)
            barra = QProgressBar()
            barra.setFixedHeight(18)
            barra.setRange(0, 1000)
            barra.setValue(round(1000 * seg / mayor) if mayor else 0)
            barra.setTextVisible(False)
            if f["modo"] == "secuencial":
                barra.setStyleSheet("QProgressBar::chunk {background:#223a31;}")
            caja.addWidget(barra, 1)
            caja.addWidget(texto(numero(seg, 5) + " s", 14, TINTA, 600))
            self.barras.addWidget(linea)
            agregar_fila(
                self.comparativa,
                [
                    nombre,
                    numero(seg, 5),
                    numero(grupo[0] / seg) if seg else "—",
                    numero(s, 2) + "×" if s else ("Referencia" if not f["procesos"] else "—"),
                    numero(100 * e, 1) + " %" if e else "—",
                ],
            )

    def historial(self):
        card, l = tarjeta(20, 16)
        self.exportar_btn = boton("Exportar CSV", self.exportar, "primario", "descargar")
        self.exportar_btn.setEnabled(False)
        titulo(l, "Registro de simulaciones", "tiempo").addWidget(self.exportar_btn)
        self.tabla = tabla(
            [
                "N.º",
                "Modo",
                "Días hechos",
                "Semilla",
                "Tiempo (s)",
                "Puntuales",
                "Jornadas",
                "USD / día",
                "Estado",
            ]
        )
        self.tabla.itemSelectionChanged.connect(self.ver_registro)
        l.addWidget(self.tabla, 1)
        self.detalle = texto("Aún no hay ejecuciones. Elige un modo para comenzar.", 13, GRIS)
        self.detalle.setWordWrap(True)
        l.addWidget(self.detalle)
        return card

    def ver_registro(self):
        i = self.tabla.currentRow()
        if i < 0:
            return
        r = self.registros[i]
        t = (
            f"Días solicitados: {r['dias']}    ·    Lote: {r['tamano_lote']}    ·    "
            f"Incidentes: {numero(r['probabilidad_incidente'] * 100, 2)} %    ·    "
            f"Demora: {r['demora_incidente_minutos']} min    ·    Repetición: {r['repeticion']}"
        )
        if r["v1_tardias"] is not None:
            t += (
                f"\nV1: {numero(r['v1_puntuales_pct'], 2)} % puntuales, {r['v1_tardias']} tardías"
                f"    ·    V2: {numero(r['v2_puntuales_pct'], 2)} % puntuales, {r['v2_tardias']} tardías"
                f"    ·    Retraso medio: {numero(r['retraso_promedio_min'], 2)} min"
            )
        self.detalle.setText(t)

    def exportar(self):
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar historial", "historial.csv", "CSV (*.csv)"
        )
        if ruta:
            try:
                exportar_csv(ruta, self.registros)
                self.informar("Historial exportado a " + ruta, True)
            except (OSError, ValueError) as error:
                self.informar(str(error))

    def configuracion(self):
        pagina = QWidget()
        l = fila(pagina, 14)
        card, interior = tarjeta(22, 14)
        titulo(interior, "Parámetros de ejecución", "config")
        self.entradas = {}
        for clave in PARAMETROS_EDITABLES:
            linea = fila()
            linea.addWidget(texto(ETIQUETAS[clave], 14, TINTA, 500), 1)
            campo = QLineEdit(str(self.caso[clave]))
            campo.setMinimumWidth(185)
            campo.setAccessibleName(ETIQUETAS[clave])
            self.entradas[clave] = campo
            linea.addWidget(campo)
            interior.addLayout(linea)
        interior.addStretch()
        acciones = fila()
        self.restaurar = boton("Restablecer", self.reiniciar)
        self.guardar = boton("Aplicar cambios", self.aplicar, "primario", "check")
        acciones.addWidget(self.restaurar)
        acciones.addStretch()
        acciones.addWidget(self.guardar)
        interior.addLayout(acciones)
        l.addWidget(card, 6)
        card, interior = tarjeta(22, 18)
        titulo(interior, "Plan de distribución", "camion")
        c = self.caso
        for v, ruta in enumerate(c["rutas"]):
            foto = QLabel()
            foto.setPixmap(camion(v, 160))
            interior.addWidget(foto)
            interior.addWidget(
                texto(
                    ruta["vehiculo_id"]
                    + "     "
                    + "  →  ".join(p["cliente_id"] for p in ruta["paradas"]),
                    14,
                    TINTA,
                    500,
                )
            )
        interior.addStretch()
        for s in [
            f"Salida {c['hora_salida']}   ·   Límite {c['hora_limite']}",
            f"Descarga de {c['descarga_min_minutos']} a {c['descarga_max_minutos']} minutos",
            f"USD {c['costo_vehiculo_usd']} por vehículo   ·   USD {c['penalizacion_entrega_tardia_usd']} por tardanza",
            "Meta de jornadas puntuales   ·   " + numero(c["meta_jornadas_puntuales"] * 100) + " %",
        ]:
            interior.addWidget(texto(s, 14, GRIS))
        l.addWidget(card, 5)
        return pagina

    def reiniciar(self):
        for k, campo in self.entradas.items():
            campo.setText(str(self.original[k]))
        self.aplicar()

    def aplicar(self, modo=None):
        valores = {k: c.text() for k, c in self.entradas.items()}
        if modo == "secuencial":
            # El secuencial admite el campo vacío sin perder una selección válida.
            try:
                validar_parametros(dict(self.caso, trabajadores=valores["trabajadores"]))
            except ValueError:
                valores["trabajadores"] = self.caso["trabajadores"]
        try:
            self.caso = combinar_caso(self.caso, valores)
        except ValueError as e:
            self.ir(3)
            self.informar(f"Revisa los parámetros. {e}")
            return False
        self.actualizar_titulo()
        if not modo:
            self.informar(
                "Configuración aplicada para " + numero(self.caso["dias"]) + " días.", True
            )
        return True

    def informar(self, mensaje, ok=False):
        color = VERDE if ok else "#994512"
        self.aviso.setStyleSheet(f"color:{color};font-size:13px;font-weight:500;")
        self.aviso.setText(mensaje)
        self.aviso.show()

    def bloquear(self, activo):
        self.activo = activo
        for b in [self.guardar, self.restaurar, self.sec, self.mp, *self.entradas.values()]:
            b.setDisabled(activo)
        for b, _ in self.tabs:
            b.setDisabled(activo)
        self.panel.setDisabled(activo)
        self.exportar_btn.setEnabled(bool(self.registros) and not activo)
        self.cancelar.setVisible(activo)
        self.cancelar.setEnabled(activo)
        self.progreso.setVisible(activo)

    def iniciar(self, modo):
        if self.activo:
            return
        # Solo en Configuración se ejecuta directamente el formulario en edición.
        if self.paginas.currentIndex() == 3 and not self.aplicar(modo):
            return
        self.ir(0)
        self.modo = modo
        try:
            self.motor.iniciar(modo, self.caso)
        except Exception as exc:
            self.informar(f"No se pudo iniciar la ejecución. {exc}")
            return
        self.bloquear(True)
        self.actualizar_titulo()
        self.progreso.setValue(0)
        self.ultimo = 0
        self.timer.start(0)

    def detener(self):
        self.cancelar.setEnabled(False)
        self.motor.cancelar()

    def sondear(self):
        r = self.motor.consultar()
        if self.cerrando:
            if r["estado"] == "cerrado":
                self.timer.stop()
                self.close()
            return
        final = r["estado"] in ESTADOS_FINALES
        if not final and monotonic() - self.ultimo < 0.1:
            return
        self.ultimo = monotonic()
        n = r["dias_completados"]
        self.progreso.setValue(int(n * 100 / self.caso["dias"]))
        pid = ", ".join(map(str, r["pids"])) or "—"
        mensaje = (
            f"{self.modo.capitalize()} · {r['estado']}   /   {numero(n)} de {numero(self.caso['dias'])} días"
            f"   /   {numero(r['segundos'], 4)} s   /   Lote {self.caso['tamano_lote']}   /   PID {pid}"
        )
        self.informar(r["error"] or mensaje, not r["error"])
        if not final:
            return
        self.timer.stop()
        self.registrar(r)
        if r["estado"] == "completa":
            self.panel.cargar(Vista(self.caso, self.motor.ejecucion.resultados))
        else:
            self.informar(
                (r["error"] or mensaje)
                + " · Se mantiene la vista anterior. Consulta el historial para ver el avance."
            )
        self.bloquear(False)
        self.actualizar_titulo()

    def registrar(self, r):
        parametros = validar_parametros(self.caso)
        grupo = tuple(parametros[k] for k in PARAMETROS_EDITABLES if k != "trabajadores")
        rep = 1 + sum(
            all(
                anterior[k] == val
                for k, val in parametros.items()
                if k != "trabajadores" or self.modo == "multiproceso"
            )
            and anterior["modo"] == self.modo
            for anterior in self.registros
        )
        reg = construir_registro(parametros, self.modo, rep, r)
        self.registros.append(reg)

        def valor(k, unidad=""):
            return "—" if reg[k] is None else numero(reg[k], 2) + unidad

        agregar_fila(
            self.tabla,
            [
                len(self.registros),
                modo_nombre(self.modo, reg["trabajadores"]),
                numero(reg["dias_completados"]),
                reg["semilla_base"],
                numero(reg["segundos"], 5),
                valor("entregas_puntuales_pct", " %"),
                valor("jornadas_puntuales_pct", " %"),
                valor("costo_promedio_usd"),
                reg["estado"].capitalize(),
            ],
        )
        self.tabla.selectRow(len(self.registros) - 1)
        if reg["estado"] == "completa":
            if not any(self.grupos.itemData(i) == grupo for i in range(self.grupos.count())):
                n, semilla, lote, prob, demora = grupo
                self.grupos.addItem(
                    f"{numero(n)} días · Semilla {semilla} · Lote {lote} · {numero(100 * prob, 2)} % · {demora} min",
                    grupo,
                )
            self.grupos.setCurrentIndex(
                next(i for i in range(self.grupos.count()) if self.grupos.itemData(i) == grupo)
            )
            self.comparacion()

    def closeEvent(self, event):
        if self.activo and not self.cerrando:
            self.cerrando = True
            self.motor.cerrar()
        if self.cerrando and self.timer.isActive():
            event.ignore()
        else:
            event.accept()
