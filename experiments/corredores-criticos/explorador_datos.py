"""Exporta los datos del explorador web del Hito 2 (``entrega/hito2/explorador/datos/``).

El explorador es una página estática: no recalcula nada, solo dibuja lo que dejan
``vulnerabilidad.py``, ``demanda.py`` y ``borde.py``. Este script escribe:

- ``tramos.geojson``: los tramos del grafo con anillo (sin busway) a menos de
  ``MARGEN_M`` del área A, en WGS84, con la geometría simplificada y coordenadas a 5
  decimales (~1 m). Los del área A llevan betweenness uniforme y con demanda por tiempo y
  por longitud (percentil 0–100 dentro del área A), el paso en que cada estrategia los
  cierra, nombre y tipo; los del anillo, solo ``interior: false``.
- ``curvas.json``: eficiencia relativa por número de tramos cerrados, para cada peso y
  estrategia (con percentiles 5 y 95 para las aleatorias) y la del grafo recortado.
- ``limite.geojson``: el límite del área A.
- ``resumen.json``: las cifras del registro canónico que la página muestra.

    uv run python experiments/corredores-criticos/explorador_datos.py
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

SLUG = "corredores-criticos"
RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "data" / "silver" / SLUG
SALIDA = Path(__file__).resolve().parent / "entrega" / "hito2" / "explorador" / "datos"
MARGEN_M = 600.0
TOLERANCIA_M = 5.0
PESOS = ("travel_time", "length")


def _modulo(nombre: str):
    ruta = Path(__file__).with_name(f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _redondear(geojson: dict, decimales: int = 5) -> dict:
    def r(c):
        if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
            return [round(float(x), decimales) for x in c]
        return [r(x) for x in c]

    for f in geojson["features"]:
        f["geometry"]["coordinates"] = r(f["geometry"]["coordinates"])
    return geojson


def main() -> None:
    from inwatch import fuentes
    from inwatch.unidades import red_vial

    borde = _modulo("borde")
    loader = _modulo("loader")
    sensibilidad = _modulo("sensibilidad")

    distritos = fuentes.resolver(loader.FUENTE_POLIGONO)
    limite = borde.a_metrico(red_vial.poligono_distritos(distritos.ruta, loader.UBIGEOS))
    G, _ = borde.obtener_anillo()
    tramos = red_vial.tramos(G)
    tramos = tramos.loc[~tramos["highway"].map(sensibilidad.es_busway)].reset_index(drop=True)
    centro = np.column_stack([tramos.geometry.centroid.x, tramos.geometry.centroid.y])
    dist = borde.distancia_al_limite(centro, limite)
    t = tramos.loc[dist >= -MARGEN_M, ["tramo_id", "name", "highway", "geometry"]].copy()
    t["interior"] = dist[dist >= -MARGEN_M] >= 0

    uni = pd.read_parquet(DATOS / "vulnerabilidad_bc_anillo.parquet").set_index("tramo_id")
    dem = pd.read_parquet(DATOS / "demanda_tramos.parquet").set_index("tramo_id")
    orden = pd.read_parquet(DATOS / "vulnerabilidad_orden.parquet")
    for peso in PESOS:
        for nombre, tabla in (("uni", uni), ("dem", dem)):
            v = t["tramo_id"].map(tabla[f"bc_{peso}"]).astype(float).to_numpy()
            ref = np.sort(v[t["interior"].to_numpy()])
            # Percentil dentro del área A: el color de la página no depende del anillo.
            t[f"{nombre}_{peso}"] = np.round(
                100 * np.searchsorted(ref, v, side="right") / len(ref), 1)
        for est in ("dirigido", "adaptativo"):
            o = orden[(orden["estrategia"] == est) & (orden["peso"] == peso)]
            t[f"{est}_{peso}"] = t["tramo_id"].map(o.set_index("tramo_id")["paso"])
    t["name"] = t["name"].fillna("")
    t["highway"] = t["highway"].fillna("")
    t = t.to_crs("EPSG:4326")
    t["geometry"] = t.geometry.simplify(TOLERANCIA_M / 111_000)

    SALIDA.mkdir(parents=True, exist_ok=True)
    gj = _redondear(json.loads(t.drop(columns=["tramo_id"]).to_json(drop_id=True)))
    for f in gj["features"]:
        props = {k: (None if isinstance(v, float) and np.isnan(v) else v)
                 for k, v in f["properties"].items()}
        # Los tramos del anillo son contexto gris: solo geometría y la marca de que son de
        # afuera. Así el archivo pesa la mitad.
        f["properties"] = props if props["interior"] else {"interior": False}
    (SALIDA / "tramos.geojson").write_text(json.dumps(gj, ensure_ascii=False,
                                                      separators=(",", ":")), encoding="utf-8")

    import geopandas as gpd

    lim = gpd.GeoDataFrame(geometry=[borde.a_grados(limite)], crs="EPSG:4326")
    (SALIDA / "limite.geojson").write_text(
        json.dumps(_redondear(json.loads(lim.to_json(drop_id=True)))), encoding="utf-8")

    curvas = pd.read_parquet(DATOS / "vulnerabilidad_curvas.parquet")
    rec = pd.read_parquet(DATOS / "vulnerabilidad_recorte_curvas.parquet")
    salida: dict = {}
    for peso in PESOS:
        c = curvas[curvas["peso"] == peso]
        d: dict = {}
        for est in ("dirigido", "adaptativo"):
            s = c[c["estrategia"] == est].sort_values("k")
            d[est] = [round(x, 2) for x in s["eficiencia_rel"]]
        for est in ("azar", "arterias"):
            g = c[c["estrategia"] == est].groupby("k")["eficiencia_rel"]
            q = g.quantile([0.05, 0.5, 0.95]).unstack()
            d[est] = {"p05": [round(x, 2) for x in q[0.05]],
                      "p50": [round(x, 2) for x in q[0.5]],
                      "p95": [round(x, 2) for x in q[0.95]]}
        r = rec[(rec["peso"] == peso) & (rec["estrategia"] == "dirigido")].sort_values("k")
        d["recorte_dirigido"] = [round(x, 2) for x in r["eficiencia_rel"]]
        salida[peso] = d
    (SALIDA / "curvas.json").write_text(json.dumps(salida), encoding="utf-8")

    reg = json.loads((RAIZ / "registry" / "canonical_numbers.json").read_text("utf-8"))
    resumen = {k.removeprefix("corredores.").removesuffix(".area_a_drive"): e["display"]
               for k, e in reg["entries"].items()
               if k.startswith("corredores.") and k.endswith(".area_a_drive")}
    (SALIDA / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    tam = sum(f.stat().st_size for f in SALIDA.iterdir()) / 1e6
    print(f"  → {SALIDA.relative_to(RAIZ)}  ({len(t):,} tramos, {tam:.1f} MB)")


if __name__ == "__main__":
    main()
