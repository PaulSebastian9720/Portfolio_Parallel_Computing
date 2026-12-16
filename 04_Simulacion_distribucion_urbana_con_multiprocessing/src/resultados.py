"""Consolidación de días individuales o de resúmenes de lotes."""


class Acumulador:
    def __init__(self, caso):
        self.paradas = [len(ruta["paradas"]) for ruta in caso["rutas"]]
        if len(self.paradas) != 2:
            raise ValueError("El modelo requiere dos rutas, V1 y V2.")
        self.meta = caso["meta_jornadas_puntuales"]
        self.dias = 0
        self.totales = dict.fromkeys(
            ("puntuales_v1", "puntuales_v2", "jornadas_puntuales", "retraso_min", "costo_usd"), 0
        )

    def agregar(self, totales, dias=1):
        # Publicar el resumen solo cuando se hayan sumado todos los campos.
        self.totales = {k: valor + totales[k] for k, valor in self.totales.items()}
        self.dias += dias

    def indicadores(self, completa):
        if not self.dias:
            return {}
        t = self.totales
        entregas = self.dias * sum(self.paradas)
        fraccion = t["jornadas_puntuales"] / self.dias
        datos = {
            "entregas_puntuales_pct": 100 * (t["puntuales_v1"] + t["puntuales_v2"]) / entregas,
            "jornadas_puntuales_pct": 100 * fraccion,
            "retraso_promedio_min": t["retraso_min"] / entregas,
            "costo_promedio_usd": t["costo_usd"] / self.dias,
            "cumple_meta": fraccion >= self.meta if completa else None,
        }
        for i, cantidad in enumerate(self.paradas, 1):
            puntuales = t[f"puntuales_v{i}"]
            total = cantidad * self.dias
            datos[f"v{i}_puntuales_pct"] = 100 * puntuales / total
            datos[f"v{i}_tardias"] = total - puntuales
        return datos
