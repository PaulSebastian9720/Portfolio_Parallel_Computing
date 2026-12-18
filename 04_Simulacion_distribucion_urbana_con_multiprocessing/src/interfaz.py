"""C2 · Ventana Tkinter. Solo muestra datos y llama al motor; no calcula nada del modelo.

Contrato con el motor (DECISIONES.md):
  motor.iniciar(modo, caso)  modo = "secuencial" | "multiproceso"
  motor.consultar() -> dict(estado, dias_completados, segundos, error, pids, indicadores)
  motor.cancelar() ; motor.cerrar()   (ninguna bloquea)
Estados: listo, ejecutando, cancelando, cancelada, completa, error, cerrando, cerrado.
"""
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, ttk

from src.configuracion import PARAMETROS_EDITABLES, combinar_caso, validar_parametros

# Cada cuánto se consulta al motor (ms). consultar() también hace avanzar el trabajo
# (secuencial: un bloque corto; multiproceso: recoge mensajes y despacha lotes), así que
# se consulta sin pausa en ambos modos para no sesgar los tiempos. Se usa after(0) y NO
# after(1): en Tk 9 / macOS cada ciclo de after(1) tarda ~21 ms (medido) frente a ~0,05 ms
# de after(0), lo que multiplicaba por ~20 el tiempo de la ejecución secuencial.
INTERVALO_CONSULTA_MS = {"secuencial": 0, "multiproceso": 0}
INTERVALO_CIERRE_MS = 50
REFRESCO_WIDGETS_S = 0.10      # los widgets se repintan como máximo 10 veces por segundo
ESPERA_MAX_CIERRE_S = 30       # si el motor no confirma el cierre, se destruye la ventana

ESTADOS_FINALES = ("completa", "cancelada", "error")
PALETA = {
    "fondo": "#F1F4F9", "tarjeta": "#FFFFFF", "borde": "#E2E8F0", "texto": "#1E293B",
    "suave": "#64748B", "cabecera": "#0F172A", "primario": "#2563EB", "primario_osc": "#1D4ED8",
    "ok": "#16A34A", "aviso": "#D97706", "mal": "#DC2626", "pista": "#E2E8F0", "neutro": "#94A3B8",
}
COLOR_ESTADO = {
    "listo": "neutro", "ejecutando": "primario", "cancelando": "aviso", "cancelada": "aviso",
    "completa": "ok", "error": "mal", "cerrando": "neutro", "cerrado": "neutro",
}
ETIQUETAS = {
    "dias": "Días", "semilla_base": "Semilla", "trabajadores": "Trabajadores (multiproceso)",
    "tamano_lote": "Tamaño de lote", "probabilidad_incidente": "Probabilidad de incidente (0 a 1)",
    "demora_incidente_minutos": "Demora por incidente (min)",
}
CLAVES_INDICADORES = (
    "entregas_puntuales_pct", "jornadas_puntuales_pct", "retraso_promedio_min",
    "costo_promedio_usd", "v1_puntuales_pct", "v1_tardias",
    "v2_puntuales_pct", "v2_tardias", "cumple_meta",
)
_CLAVE_CONFIG = ("dias", "semilla_base", "tamano_lote", "probabilidad_incidente",
                 "demora_incidente_minutos")


# ------------------------------------------------- lógica pura (sin widgets)
def construir_registro(parametros, modo, repeticion, snapshot):
    """Registro plano para el CSV (sección 8 de la guía)."""
    reg = dict(parametros)
    if modo == "secuencial":
        reg["trabajadores"] = ""             # no aplica en secuencial
    reg.update(modo=modo, repeticion=repeticion,
               dias_completados=snapshot.get("dias_completados", 0),
               segundos=snapshot.get("segundos"), estado=snapshot.get("estado"))
    ind = snapshot.get("indicadores") or {}
    for clave in CLAVES_INDICADORES:
        reg[clave] = ind.get(clave)
    return reg


def comparar(registros):
    """Tabla de comparación solo con ejecuciones completas de configuración equivalente.

    Devuelve filas dict(config, modo, procesos, segundos, aceleramiento, eficiencia).
    Se usa el último resultado completo por (configuración, modo, trabajadores).
    Los resultados cancelados o con error no entran (guía, sección 5).
    """
    ultimos = {}
    for r in registros:
        if r["estado"] != "completa":
            continue
        cfg = tuple(r[k] for k in _CLAVE_CONFIG)
        p = 1 if r["modo"] == "secuencial" else r["trabajadores"]
        ultimos[(cfg, r["modo"], p)] = r
    filas = []
    for (cfg, modo, p), r in ultimos.items():
        ts = ultimos.get((cfg, "secuencial", 1), {}).get("segundos")
        acel = efic = None
        if modo == "multiproceso" and ts and r["segundos"]:
            acel = ts / r["segundos"]
            efic = acel / p
        filas.append({"config": cfg, "modo": modo, "procesos": None if modo == "secuencial" else p,
                      "segundos": r["segundos"], "aceleramiento": acel, "eficiencia": efic})
    filas.sort(key=lambda f: (f["config"], f["modo"] != "secuencial", f["procesos"] or 0))
    return filas


def _num(valor, decimales=2):
    return "—" if valor is None else f"{valor:.{decimales}f}".replace(".", ",")


def textos_indicadores(ind, estado):
    """Lista de (nombre, valor) para mostrar. Sin días completos: «sin datos»."""
    nombres = (
        ("Entregas puntuales", "entregas_puntuales_pct", " %"),
        ("Jornadas completamente puntuales", "jornadas_puntuales_pct", " %"),
        ("Retraso promedio por entrega", "retraso_promedio_min", " min"),
        ("Costo promedio diario", "costo_promedio_usd", " USD"),
        ("V1 · entregas puntuales", "v1_puntuales_pct", " %"),
        ("V1 · entregas tardías", "v1_tardias", ""),
        ("V2 · entregas puntuales", "v2_puntuales_pct", " %"),
        ("V2 · entregas tardías", "v2_tardias", ""),
    )
    filas = []
    for nombre, clave, unidad in nombres:
        if not ind:
            filas.append((nombre, "sin datos"))
        elif clave.endswith("tardias"):
            filas.append((nombre, f"{ind[clave]} tardías"))
        else:
            filas.append((nombre, _num(ind[clave]) + unidad))
    meta = (ind or {}).get("cumple_meta")
    if estado != "completa" or meta is None:
        texto = "no evaluada (solo una ejecución completa permite concluir)"
    else:
        texto = "SÍ alcanza la meta" if meta else "NO alcanza la meta"
    filas.append(("Meta de jornadas puntuales", texto))
    return filas


# ------------------------------------------------------------------ ventana
class BarraProgreso(tk.Canvas):
    """Barra dibujada a mano (los colores de ttk.Progressbar no se pueden cambiar en macOS)."""

    def __init__(self, master, color, alto=14, **kw):
        super().__init__(master, height=alto, highlightthickness=0, bd=0,
                         bg=kw.pop("bg", PALETA["tarjeta"]), **kw)
        self._valor, self._color = 0.0, color
        self.bind("<Configure>", lambda _e: self._dibujar())

    def __setitem__(self, clave, valor):
        if clave == "value":
            self._valor = max(0.0, min(100.0, float(valor)))
            self._dibujar()
        else:
            super().__setitem__(clave, valor)

    def __getitem__(self, clave):
        return self._valor if clave == "value" else super().__getitem__(clave)

    def color(self, color):
        self._color = color
        self._dibujar()

    def _dibujar(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        self.create_rectangle(0, 0, w, h, fill=PALETA["pista"], width=0)
        if self._valor > 0:
            self.create_rectangle(0, 0, max(2, w * self._valor / 100), h, fill=self._color, width=0)


class Interfaz:
    def __init__(self, raiz, caso, motor, intervalos=None):
        self.raiz, self.caso, self.motor = raiz, caso, motor
        self.intervalos = dict(INTERVALO_CONSULTA_MS, **(intervalos or {}))
        self.registros = []
        self._activa = False         # hay una ejecución en curso (evita superposición)
        self._cerrando = False
        self._modo = None
        self._parametros = None
        self._total = 0
        self._despues = None
        self._ultimo_pintado = 0.0
        self._inicio_cierre = 0.0
        self.destruida = False
        self._estilos()
        self._construir()
        raiz.protocol("WM_DELETE_WINDOW", self.cerrar_ventana)

    # ---- estilo (tema "clam": respeta colores también en macOS)
    def _estilos(self):
        base = tkfont.nametofont("TkDefaultFont")
        t = base.actual("size")
        t = abs(t) if t else 12
        fam = base.actual("family")
        self.f = {
            "normal": tkfont.Font(family=fam, size=t),
            "suave": tkfont.Font(family=fam, size=max(t - 2, 9)),
            "negrita": tkfont.Font(family=fam, size=t, weight="bold"),
            "seccion": tkfont.Font(family=fam, size=t + 1, weight="bold"),
            "titulo": tkfont.Font(family=fam, size=t + 9, weight="bold"),
            "kpi": tkfont.Font(family=fam, size=t + 8, weight="bold"),
            "pct": tkfont.Font(family=fam, size=t + 9, weight="bold"),
        }
        P = PALETA
        est = ttk.Style(self.raiz)
        est.theme_use("clam")
        est.configure(".", font=self.f["normal"], background=P["tarjeta"], foreground=P["texto"])
        est.configure("TEntry", fieldbackground="#FFFFFF", bordercolor=P["borde"], lightcolor=P["borde"],
                      darkcolor=P["borde"], padding=4, foreground=P["texto"])
        est.map("TEntry", bordercolor=[("focus", P["primario"])], lightcolor=[("focus", P["primario"])],
                darkcolor=[("focus", P["primario"])], fieldbackground=[("disabled", "#F1F5F9")],
                foreground=[("disabled", P["suave"])])
        for nombre, fondo, hover, texto in (
                ("Primario", P["primario"], P["primario_osc"], "#FFFFFF"),
                ("Secundario", "#E8EEF9", "#D5E0F5", P["primario_osc"]),
                ("Peligro", "#FDECEC", "#FAD4D4", P["mal"]),
                ("Neutro", "#F1F5F9", "#E2E8F0", P["texto"])):
            est.configure(f"{nombre}.TButton", background=fondo, foreground=texto, padding=(10, 7),
                          borderwidth=0, focusthickness=0, font=self.f["negrita"], relief="flat")
            est.map(f"{nombre}.TButton", background=[("disabled", "#EEF1F5"), ("active", hover)],
                    foreground=[("disabled", "#A0AEC0")])
        est.configure("Treeview", background="#FFFFFF", fieldbackground="#FFFFFF", rowheight=28,
                      borderwidth=0, font=self.f["normal"])
        est.configure("Treeview.Heading", background="#F1F5F9", foreground=P["suave"], relief="flat",
                      font=self.f["negrita"], padding=6)
        est.map("Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", P["texto"])])

    def _tarjeta(self, padre, titulo=None, **grid):
        marco = tk.Frame(padre, bg=PALETA["tarjeta"], highlightthickness=1,
                         highlightbackground=PALETA["borde"], bd=0)
        marco.grid(**grid)
        interior = tk.Frame(marco, bg=PALETA["tarjeta"])
        interior.pack(fill="both", expand=True, padx=16, pady=12)
        if titulo:
            tk.Label(interior, text=titulo, font=self.f["seccion"], bg=PALETA["tarjeta"],
                     fg=PALETA["texto"]).pack(anchor="w", pady=(0, 8))
        return interior

    def _etiqueta(self, padre, texto="", var=None, fuente="normal", color="texto", **kw):
        return tk.Label(padre, text=texto, textvariable=var, font=self.f[fuente],
                        bg=kw.pop("bg", PALETA["tarjeta"]), fg=PALETA[color], **kw)

    # ---- construcción
    def _construir(self):
        r, P = self.raiz, PALETA
        r.title("Simulación de distribución urbana · Práctica 04")
        r.configure(bg=P["fondo"])
        r.minsize(980, 700)
        r.geometry("1080x780")
        r.columnconfigure(0, weight=1)
        r.rowconfigure(2, weight=1)

        # Cabecera
        cab = tk.Frame(r, bg=P["cabecera"])
        cab.grid(row=0, column=0, sticky="ew")
        cab.columnconfigure(0, weight=1)
        izq = tk.Frame(cab, bg=P["cabecera"])
        izq.grid(row=0, column=0, sticky="w", padx=24, pady=10)
        tk.Label(izq, text="Simulación de distribución urbana", font=self.f["titulo"],
                 bg=P["cabecera"], fg="#FFFFFF").pack(anchor="w")
        tk.Label(izq, text=self.caso.get("descripcion", "") + " · Monte Carlo con multiprocessing",
                 font=self.f["suave"], bg=P["cabecera"], fg="#CBD5E1").pack(anchor="w")
        self.var_estado = tk.StringVar(value="listo")
        self.pastilla = tk.Label(cab, textvariable=self.var_estado, font=self.f["negrita"],
                                 bg=P["neutro"], fg="#FFFFFF", padx=14, pady=5)
        self.pastilla.grid(row=0, column=1, padx=24)

        # Barra de mensajes (errores y avisos)
        self.var_mensaje = tk.StringVar()
        self.lbl_mensaje = tk.Label(r, textvariable=self.var_mensaje, font=self.f["normal"], anchor="w",
                                    justify="left", bg="#FDECEC", fg=P["mal"], padx=24, pady=0,
                                    wraplength=1000)
        self.lbl_mensaje.grid(row=1, column=0, sticky="ew")
        self.var_mensaje.trace_add("write", self._mostrar_mensaje)
        self.lbl_mensaje.grid_remove()

        cuerpo = tk.Frame(r, bg=P["fondo"])
        cuerpo.grid(row=2, column=0, sticky="nsew", padx=20, pady=12)
        cuerpo.columnconfigure(1, weight=1)
        cuerpo.rowconfigure(0, weight=1)
        self._columna_izquierda(cuerpo)
        self._columna_derecha(cuerpo)

    def _mostrar_mensaje(self, *_):
        if self.var_mensaje.get():
            self.lbl_mensaje.config(pady=8)
            self.lbl_mensaje.grid()
        else:
            self.lbl_mensaje.grid_remove()

    def _columna_izquierda(self, cuerpo):
        izq = tk.Frame(cuerpo, bg=PALETA["fondo"])
        izq.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        par = self._tarjeta(izq, "Parámetros", row=0, column=0, sticky="ew")
        self.vars, self.entradas = {}, {}
        ayudas = {"trabajadores": "Solo aplica al modo multiproceso",
                  "probabilidad_incidente": "Entre 0 y 1; se acepta 0,10 o 0.10"}
        for clave in PARAMETROS_EDITABLES:
            self._etiqueta(par, ETIQUETAS[clave], fuente="negrita").pack(anchor="w", pady=(4, 1))
            v = tk.StringVar(value=str(self.caso[clave]))
            e = ttk.Entry(par, textvariable=v, width=22)
            e.pack(fill="x")
            if clave in ayudas:
                self._etiqueta(par, ayudas[clave], fuente="suave", color="suave").pack(anchor="w")
            self.vars[clave], self.entradas[clave] = v, e

        acc = self._tarjeta(izq, None, row=1, column=0, sticky="ew", pady=(10, 0))
        self.btn_mp = ttk.Button(acc, text="▶  Ejecutar multiproceso", style="Primario.TButton",
                                 command=lambda: self.ejecutar("multiproceso"))
        self.btn_sec = ttk.Button(acc, text="▶  Ejecutar secuencial", style="Secundario.TButton",
                                  command=lambda: self.ejecutar("secuencial"))
        self.btn_cancel = ttk.Button(acc, text="■  Cancelar", style="Peligro.TButton",
                                     command=self.cancelar, state="disabled")
        self.btn_csv = ttk.Button(acc, text="Exportar resultados (CSV)", style="Neutro.TButton",
                                  command=self.exportar_dialogo)
        for b in (self.btn_mp, self.btn_sec, self.btn_cancel, self.btn_csv):
            b.pack(fill="x", pady=2)

    def _columna_derecha(self, cuerpo):
        der = tk.Frame(cuerpo, bg=PALETA["fondo"])
        der.grid(row=0, column=1, sticky="nsew")
        der.columnconfigure(0, weight=1)
        der.rowconfigure(3, weight=1)
        self.var_res = {}

        # Progreso
        prog = self._tarjeta(der, None, row=0, column=0, sticky="ew")
        fila = tk.Frame(prog, bg=PALETA["tarjeta"])
        fila.pack(fill="x")
        self._etiqueta(fila, "Progreso", fuente="seccion").pack(side="left")
        self.var_progreso = tk.StringVar(value="0 de 0 días (0,0 %)")
        self._etiqueta(fila, var=self.var_progreso, color="suave").pack(side="right")
        self.barra = BarraProgreso(prog, PALETA["primario"], alto=16)
        self.barra.pack(fill="x", pady=(8, 10))
        chips = tk.Frame(prog, bg=PALETA["tarjeta"])
        chips.pack(fill="x")
        self.var_chips = {}
        for i, nombre in enumerate(("Modo", "Procesos", "Lote", "Semilla", "Tiempo")):
            c = tk.Frame(chips, bg=PALETA["tarjeta"])
            c.grid(row=0, column=i, sticky="w", padx=(0, 28))
            self._etiqueta(c, nombre.upper(), fuente="suave", color="suave").pack(anchor="w")
            v = tk.StringVar(value="—")
            self._etiqueta(c, var=v, fuente="negrita").pack(anchor="w")
            self.var_chips[nombre] = v
        self.var_pids = tk.StringVar(value="PID de trabajadores: —")
        self._etiqueta(prog, var=self.var_pids, fuente="suave", color="suave").pack(anchor="w", pady=(8, 0))

        # Indicadores principales
        kpis = tk.Frame(der, bg=PALETA["fondo"])
        kpis.grid(row=1, column=0, sticky="ew", pady=10)
        for i in range(4):
            kpis.columnconfigure(i, weight=1, uniform="kpi")
        for i, (nombre, titulo) in enumerate((
                ("Entregas puntuales", "Entregas puntuales"),
                ("Jornadas completamente puntuales", "Jornadas puntuales"),
                ("Retraso promedio por entrega", "Retraso promedio"),
                ("Costo promedio diario", "Costo diario"))):
            t = self._tarjeta(kpis, None, row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))
            self._etiqueta(t, titulo.upper(), fuente="suave", color="suave").pack(anchor="w")
            v = tk.StringVar(value="sin datos")
            self._etiqueta(t, var=v, fuente="kpi").pack(anchor="w", pady=(4, 0))
            self.var_res[nombre] = v

        # Rutas y meta
        rut = self._tarjeta(der, "Resultados por ruta y meta", row=2, column=0, sticky="ew")
        g = tk.Frame(rut, bg=PALETA["tarjeta"])
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        self.barras_ruta = {}
        for i, ruta in enumerate(("V1", "V2")):
            self._etiqueta(g, f"Vehículo {ruta}", fuente="negrita").grid(row=i, column=0, sticky="w", padx=(0, 14), pady=4)
            b = BarraProgreso(g, PALETA["ok"], alto=10)
            b.grid(row=i, column=1, sticky="ew", pady=4)
            vp = tk.StringVar(value="sin datos")
            vt = tk.StringVar(value="sin datos")
            self._etiqueta(g, var=vp, color="suave", width=15, anchor="e").grid(row=i, column=2, padx=(10, 0))
            self._etiqueta(g, var=vt, color="suave", width=14, anchor="e").grid(row=i, column=3)
            self.barras_ruta[ruta] = b
            self.var_res[f"{ruta} · entregas puntuales"] = vp
            self.var_res[f"{ruta} · entregas tardías"] = vt
        self.var_meta = tk.StringVar()
        self.lbl_meta = tk.Label(g, textvariable=self.var_meta, font=self.f["negrita"], anchor="w",
                                 padx=12, pady=8, bg="#F1F5F9", fg=PALETA["suave"])
        self.lbl_meta.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        self.var_res["Meta de jornadas puntuales"] = self.var_meta

        # Comparación
        cmp_ = self._tarjeta(der, "Comparación de tiempos", row=3, column=0, sticky="nsew", pady=(10, 0))
        self._etiqueta(cmp_, "Solo ejecuciones completas con la misma configuración (días · semilla · lote · "
                       "probabilidad · demora).", fuente="suave", color="suave").pack(anchor="w", pady=(0, 6))
        cols = ("modo", "procesos", "segundos", "aceleramiento", "eficiencia", "config")
        self.tabla = ttk.Treeview(cmp_, columns=cols, show="headings", height=4)
        for c, t, w, a in (("modo", "Modo", 100, "w"), ("procesos", "Procesos", 75, "center"),
                           ("segundos", "Tiempo (s)", 90, "e"), ("aceleramiento", "Aceleramiento", 110, "e"),
                           ("eficiencia", "Eficiencia", 90, "e"), ("config", "Configuración", 250, "w")):
            self.tabla.heading(c, text=t, anchor=a)
            self.tabla.column(c, width=w, anchor=a, stretch=(c == "config"))
        self.tabla.pack(fill="both", expand=True)
        self._pintar_indicadores({}, "listo")

    # ---- acciones del usuario
    def _leer_parametros(self):
        return validar_parametros({k: v.get() for k, v in self.vars.items()})

    def ejecutar(self, modo):
        if self._activa or self._cerrando:
            return                                   # nunca dos ejecuciones superpuestas
        self.var_mensaje.set("")
        try:
            parametros = self._leer_parametros()
            caso = combinar_caso(self.caso, parametros)
        except ValueError as e:
            self.var_mensaje.set(f"Datos no válidos: {e}")
            return
        try:
            self.motor.iniciar(modo, caso)
        except Exception as e:                       # p. ej. no se pudieron crear procesos
            self.var_mensaje.set(f"No se pudo iniciar la ejecución: {e}")
            return
        self._activa, self._modo, self._parametros = True, modo, parametros
        self._total = parametros["dias"]
        self._bloquear(True)
        self._ultimo_pintado = 0.0
        self._programar(0)

    def cancelar(self):
        if not self._activa:
            return
        self.btn_cancel.config(state="disabled")
        try:
            self.motor.cancelar()
        except Exception as e:
            self.var_mensaje.set(f"No se pudo cancelar: {e}")

    def cerrar_ventana(self):
        """Pide el cierre al motor sin bloquear; destruye al llegar a «cerrado»."""
        if self._cerrando:
            return
        self._cerrando = True
        self._bloquear(True)
        self.btn_cancel.config(state="disabled")
        self._poner_estado("cerrando")
        self._inicio_cierre = time.monotonic()
        try:
            self.motor.cerrar()
        except Exception:
            self._destruir()
            return
        self._programar(INTERVALO_CIERRE_MS)

    # ---- sondeo con after (nunca bloquea)
    def _programar(self, ms):
        if self._despues is not None:
            self.raiz.after_cancel(self._despues)
        if ms == 0:
            # Dejar que Tk procese redibujos pendientes entre dos sondeos.
            self._despues = self.raiz.after_idle(self._encolar_sondeo)
        else:
            self._despues = self.raiz.after(ms, self._sondear)

    def _encolar_sondeo(self):
        self._despues = self.raiz.after(0, self._sondear)

    def _sondear(self):
        self._despues = None
        try:
            snap = self.motor.consultar()
        except Exception as e:
            if self._cerrando:
                self._destruir()
                return
            self.var_mensaje.set(f"Error al consultar el motor: {e}")
            snap = {"estado": "error", "dias_completados": 0, "segundos": None,
                    "error": str(e), "pids": [], "indicadores": {}}
            self._pintar(snap)
            self._finalizar(snap)
            return
        estado = snap.get("estado")
        if self._cerrando:
            if estado == "cerrado" or time.monotonic() - self._inicio_cierre > ESPERA_MAX_CIERRE_S:
                self._destruir()
            else:
                self._programar(INTERVALO_CIERRE_MS)
            return
        ahora = time.monotonic()
        if estado in ESTADOS_FINALES or ahora - self._ultimo_pintado >= REFRESCO_WIDGETS_S:
            self._pintar(snap)
            self._ultimo_pintado = ahora
        if estado in ESTADOS_FINALES:
            self._finalizar(snap)
        else:
            self.btn_cancel.config(state="disabled" if estado == "cancelando" else "normal")
            self._programar(self.intervalos[self._modo])

    def _finalizar(self, snap):
        if snap.get("error"):
            self.var_mensaje.set(f"Fallo en la ejecución: {snap['error']}")
        self._guardar_registro(snap)
        self._activa = False
        self._bloquear(False)
        self.btn_cancel.config(state="disabled")
        self._refrescar_comparacion()

    def _guardar_registro(self, snap):
        clave = tuple(self._parametros[k] for k in _CLAVE_CONFIG)
        previas = sum(1 for r in self.registros
                      if tuple(r[k] for k in _CLAVE_CONFIG) == clave and r["modo"] == self._modo
                      and (self._modo == "secuencial"
                           or r["trabajadores"] == self._parametros["trabajadores"]))
        self.registros.append(construir_registro(self._parametros, self._modo, previas + 1, snap))

    # ---- pintado
    def _poner_estado(self, estado):
        self.var_estado.set(estado)
        self.pastilla.config(bg=PALETA[COLOR_ESTADO.get(estado, "neutro")])
        self.barra.color(PALETA["primario"] if estado not in ("cancelada", "cancelando", "error")
                         else PALETA[COLOR_ESTADO[estado]])

    def _pintar(self, snap):
        hechos = snap.get("dias_completados", 0)
        estado = snap.get("estado")
        pct = 100 * hechos / max(self._total, 1)
        self._poner_estado(estado)
        self.barra["value"] = pct
        self.var_progreso.set(f"{hechos} de {self._total} días ({_num(pct, 1)} %)")
        if estado == "cancelada":
            self.var_progreso.set(f"Cancelada: se completaron {hechos} de {self._total} días")
            self.var_estado.set(f"cancelada · se completaron {hechos} días")
        p = "—" if self._modo == "secuencial" else self._parametros["trabajadores"]
        for nombre, valor in (("Modo", self._modo), ("Procesos", p), ("Lote", self._parametros["tamano_lote"]),
                              ("Semilla", self._parametros["semilla_base"]),
                              ("Tiempo", _num(snap.get("segundos"), 2) + " s")):
            self.var_chips[nombre].set(valor)
        pids = snap.get("pids") or []
        self.var_pids.set("PID de trabajadores: " + (", ".join(map(str, pids)) if pids else "—"))
        self._pintar_indicadores(snap.get("indicadores"), estado)

    def _pintar_indicadores(self, ind, estado):
        for nombre, valor in textos_indicadores(ind, estado):
            self.var_res[nombre].set(valor)
        for ruta, clave in (("V1", "v1_puntuales_pct"), ("V2", "v2_puntuales_pct")):
            b = self.barras_ruta[ruta]
            b["value"] = ind[clave] if ind else 0
        meta = (ind or {}).get("cumple_meta")
        color, fondo = (PALETA["suave"], "#F1F5F9")
        if estado == "completa" and meta is True:
            color, fondo = PALETA["ok"], "#E8F7EE"
        elif estado == "completa" and meta is False:
            color, fondo = PALETA["mal"], "#FDECEC"
        self.lbl_meta.config(fg=color, bg=fondo)

    def _refrescar_comparacion(self):
        self.tabla.delete(*self.tabla.get_children())
        for f in comparar(self.registros):
            cfg = " · ".join(str(x) for x in f["config"])
            self.tabla.insert("", "end", values=(
                f["modo"], "—" if f["procesos"] is None else f["procesos"], _num(f["segundos"], 3),
                "referencia" if f["modo"] == "secuencial" else _num(f["aceleramiento"], 3),
                "—" if f["eficiencia"] is None else _num(f["eficiencia"], 3), cfg))

    def _bloquear(self, bloquear):
        estado = "disabled" if bloquear else "normal"
        for e in self.entradas.values():
            e.config(state=estado)
        self.btn_sec.config(state=estado)
        self.btn_mp.config(state=estado)

    # ---- exportación
    def exportar(self, ruta):
        from src.exportacion import exportar_csv          # C3
        exportar_csv(ruta, self.registros)

    def exportar_dialogo(self):
        if not self.registros:
            self.var_mensaje.set("No hay ejecuciones para exportar todavía.")
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not ruta:
            return
        try:
            self.exportar(ruta)
            self.var_mensaje.set("")
        except Exception as e:
            self.var_mensaje.set(f"No se pudo exportar el CSV: {e}")

    def _destruir(self):
        if not self.destruida:
            self.destruida = True
            self.raiz.destroy()
