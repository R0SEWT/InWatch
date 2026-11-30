"""Efecto de borde: el área A dentro de un anillo de amortiguamiento (Hito 2, análisis C).

El grafo del Hito 1 termina en el límite de los cinco distritos. Faltan entonces dos
cosas: los pares con un extremo afuera, y los caminos entre pares de adentro que en la
calle saldrían del área para volver a entrar. El Hito 1 lo declaró como limitación, pero
en dos sentidos opuestos: el README dice que el borde **infla** la betweenness
perimetral y la nota de la diapositiva 11 dice que la **subestima**. Este script lo mide.

1. Descarga la red ``drive`` de un polígono ampliado ``ANILLO_M`` metros alrededor del
   área A, con la misma preparación que ``loader.py``. Es una descarga nueva de OSM, así
   que lleva su propia fecha y su hash.
2. Calcula la betweenness **exacta** sobre el grafo ampliado. Con el Brandes de una
   pasada son minutos.
3. Reporta solo el interior: los nodos y tramos del área A que también están en el grafo
   del Hito 1 (mismo id de OSM). Contra ellos compara rankings y mide cómo cambia el
   percentil según la distancia al límite.
4. Guarda el ranking de intersecciones corregido: betweenness exacta de nodos sobre el grafo
   con anillo **sin** busway (``borde_bc_anillo_sin_busway_nodos.parquet``), el mismo grafo
   que usan B y D. La comparación con el Hito 1 (pasos 2 y 3) conserva el busway en los dos.

El grafo del Hito 1 conserva el busway y este también. Pero los dos grafos son descargas de
fechas distintas (septiembre y noviembre), y OSMnx reimputa las velocidades con medias del
grafo más grande. Para separar ese efecto del borde, se recorta la descarga de noviembre al
área A y se compara con el Hito 1: lo que cambie ahí es fecha e imputación, no borde.

    uv run python experiments/corredores-criticos/borde.py
"""

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.stats import spearmanr
from shapely import points
from shapely.ops import transform

SLUG = "corredores-criticos"
VARIANTE = "area_a_drive"
OUT = Path(__file__).resolve().parents[2] / "data" / "silver" / SLUG
GRAPHML = "area_a_drive.graphml"
ANILLO_M = 1500
GRAPHML_ANILLO = f"area_a_anillo{ANILLO_M}_drive.graphml"
PESOS = ("length", "travel_time")
TOP = 100
# Bandas de distancia al límite del área A, en metros.
BANDAS = (0, 250, 500, 1000, np.inf)
CERCA_M = 250
# El área es angosta: casi ningún tramo queda a 2 km del límite (2 de 11 951), así que
# "lejos" es a 1 km o más, donde sí hay una muestra (unos 2 200 tramos).
LEJOS_M = 1000


def _modulo(nombre: str):
    ruta = Path(__file__).with_name(f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def a_metrico(geom_4326):
    t = Transformer.from_crs("EPSG:4326", "EPSG:32718", always_xy=True).transform
    return transform(t, geom_4326)


def a_grados(geom_32718):
    t = Transformer.from_crs("EPSG:32718", "EPSG:4326", always_xy=True).transform
    return transform(t, geom_32718)


def ampliar(poligono_4326, metros: float):
    """El polígono crecido ``metros`` en EPSG:32718, devuelto en grados para Overpass."""
    return a_grados(a_metrico(poligono_4326).buffer(metros))


def distancia_al_limite(xy: np.ndarray, poligono_32718) -> np.ndarray:
    """Distancia (m) de cada punto al límite del polígono; los de afuera salen negativos."""
    pts = points(xy[:, 0], xy[:, 1])
    d = np.asarray([poligono_32718.boundary.distance(p) for p in pts])
    adentro = np.asarray([poligono_32718.covers(p) for p in pts])
    return np.where(adentro, d, -d)


def percentil(s: pd.Series) -> pd.Series:
    """Percentil ascendente (100 = la más alta), con empates promediados."""
    return 100 * s.rank(pct=True, method="average")


def comparar(original: pd.Series, ampliado: pd.Series, *, top: int = TOP) -> dict[str, float]:
    comunes = original.index.intersection(ampliado.index)
    if len(comunes) < top:
        raise ValueError(f"solo {len(comunes)} unidades en común; top={top} no cabe")
    o, a = original.loc[comunes], ampliado.loc[comunes]
    return {
        "spearman": float(spearmanr(o.to_numpy(), a.to_numpy()).statistic),
        "solape_top": len(set(o.nlargest(top).index) & set(a.nlargest(top).index)) / top,
        "n_comunes": int(len(comunes)),
    }


def sesgo_por_banda(original: pd.Series, ampliado: pd.Series, distancia: pd.Series,
                    bandas: tuple = BANDAS) -> pd.DataFrame:
    """Cambio medio de percentil (ampliado − original) por banda de distancia al límite.

    Positivo: con el anillo la unidad sube, o sea que el Hito 1 la **subestimaba**.
    Los percentiles se calculan sobre las mismas unidades (las comunes del interior), así
    que el cambio no mezcla poblaciones distintas.
    """
    comunes = original.index.intersection(ampliado.index).intersection(distancia.index)
    po = percentil(original.loc[comunes])
    pa = percentil(ampliado.loc[comunes])
    banda = pd.cut(distancia.loc[comunes], bins=list(bandas), right=False)
    t = pd.DataFrame({"cambio": pa - po, "banda": banda, "abs": (pa - po).abs()})
    salida = t.groupby("banda", observed=True).agg(
        n=("cambio", "size"), cambio_medio=("cambio", "mean"),
        cambio_abs_medio=("abs", "mean")).reset_index()
    salida["banda"] = salida["banda"].astype(str)
    return salida


def emparejar_tramos(t_orig: pd.DataFrame, t_amp: pd.DataFrame) -> pd.DataFrame:
    """Tramos del Hito 1 con su par en el grafo ampliado, por extremos y largo (±1 m).

    Solo entran los pares de extremos sin paralelas en ninguno de los dos grafos: ahí el
    emparejamiento no es ambiguo.
    """
    def unicos(t: pd.DataFrame) -> pd.DataFrame:
        t = t.assign(par=[f"{u}|{v}" for u, v in zip(t["u"], t["v"], strict=True)])
        return t[~t["par"].duplicated(keep=False)]

    o = unicos(t_orig)[["tramo_id", "par", "largo_m"]]
    a = unicos(t_amp)[["tramo_id", "par", "largo_m"]]
    m = o.merge(a, on="par", suffixes=("", "_amp"))
    return m[(m["largo_m"] - m["largo_m_amp"]).abs() <= 1.0][["tramo_id", "tramo_id_amp"]]


# ─── ejecución ────────────────────────────────────────────────────────────────
def obtener_anillo():
    """El grafo ampliado: lo lee de disco si ya se descargó; si no, lo descarga y guarda.

    Una vez en disco no se vuelve a pedir a Overpass. OSM cambia, y la cifra tiene que
    salir siempre del mismo grafo, el de la fecha registrada en su ``.meta.json``.
    """
    from inwatch import fuentes
    from inwatch.unidades import red_vial

    loader = _modulo("loader")
    ruta_amp = OUT / GRAPHML_ANILLO
    if not ruta_amp.exists():
        cfg = fuentes.load_config()
        distritos = fuentes.resolver(loader.FUENTE_POLIGONO)
        poligono = red_vial.poligono_distritos(distritos.ruta, loader.UBIGEOS)
        consulta = (f"ox.graph_from_polygon(unión de UBIGEO {', '.join(loader.UBIGEOS)} de "
                    f"{loader.FUENTE_POLIGONO} con buffer de {ANILLO_M} m en EPSG:32718, "
                    f"network_type='{loader.MODO}', simplify=True, retain_all=False)")
        G_amp, meta_amp = red_vial.descargar(ampliar(poligono, ANILLO_M), modo=loader.MODO,
                                             consulta=consulta,
                                             cache=cfg.datos / ".cache" / "osmnx")
        loader.preparar(G_amp)
        meta_amp = {**meta_amp, "anillo_m": ANILLO_M,
                    "fuente_poligono": {loader.FUENTE_POLIGONO: distritos.sha256}}
        red_vial.guardar(G_amp, ruta_amp, meta_amp)
    return red_vial.cargar(ruta_amp)


def betweenness_anillo(D_amp, t_amp, sha_grafo: str | None) -> dict[str, pd.DataFrame]:
    """Betweenness exacta del grafo ampliado, por nodo y por tramo, con caché en disco.

    Cuesta varios minutos por peso. Se guarda junto al hash del GraphML del que salió y al
    criterio de adjudicación a tramos, y se reutiliza solo si los dos coinciden.
    """
    brandes = _modulo("brandes")
    ruta_n = OUT / "borde_bc_anillo_nodos.parquet"
    ruta_t = OUT / "borde_bc_anillo_tramos.parquet"
    ruta_meta = OUT / "borde_bc_anillo.meta.json"
    if ruta_meta.exists() and ruta_n.exists() and ruta_t.exists():
        guardado = json.loads(ruta_meta.read_text(encoding="utf-8"))
        if (sha_grafo and guardado.get("sha256_grafo") == sha_grafo
                and guardado.get("adjudicacion") == brandes.ADJUDICACION):
            return {"nodos": pd.read_parquet(ruta_n).set_index("node_id"),
                    "tramos": pd.read_parquet(ruta_t).set_index("tramo_id")}
    nodos_t = pd.DataFrame({"node_id": [str(n) for n in D_amp.nodes]}).set_index("node_id")
    tramos_t = t_amp[["tramo_id"]].set_index("tramo_id")
    segundos = {}
    for peso in PESOS:
        t0 = time.perf_counter()
        nodos, arcos = brandes.betweenness(D_amp, peso=peso)
        segundos[peso] = round(time.perf_counter() - t0, 1)
        nodos.index = nodos.index.astype(str)
        nodos_t[f"bc_{peso}"] = nodos.reindex(nodos_t.index).to_numpy()
        por_tramo = brandes.a_tramos(arcos, t_amp, D_amp, peso=peso).set_index("tramo_id")
        tramos_t[f"bc_{peso}"] = por_tramo["betweenness"].reindex(tramos_t.index).to_numpy()
    nodos_t.reset_index().to_parquet(ruta_n, index=False)
    tramos_t.reset_index().to_parquet(ruta_t, index=False)
    ruta_meta.write_text(json.dumps({"sha256_grafo": sha_grafo, "segundos": segundos,
                                     "adjudicacion": brandes.ADJUDICACION},
                                    indent=2) + "\n", encoding="utf-8")
    return {"nodos": nodos_t, "tramos": tramos_t}


def main() -> None:
    from inwatch import canon, fuentes
    from inwatch.unidades import red_vial

    loader = _modulo("loader")
    centralidad = _modulo("centralidad")
    brandes = _modulo("brandes")

    distritos = fuentes.resolver(loader.FUENTE_POLIGONO)
    poligono = red_vial.poligono_distritos(distritos.ruta, loader.UBIGEOS)
    poligono_m = a_metrico(poligono)
    ruta_orig = OUT / GRAPHML
    ruta_bc_n = OUT / "betweenness_intersecciones.parquet"
    # Línea base del Hito 1 con la betweenness adjudicada por sentido (la deja
    # sensibilidad.py), para usar el mismo criterio que el grafo con anillo.
    ruta_bc_t = OUT / "hito1_por_sentido_tramos.parquet"
    if not ruta_bc_t.exists():
        raise FileNotFoundError(f"falta {ruta_bc_t}: corre antes sensibilidad.py")

    ruta_amp = OUT / GRAPHML_ANILLO
    G_amp, meta_amp = obtener_anillo()

    G, _ = red_vial.cargar(ruta_orig)
    D_amp = centralidad.a_digrafo(G_amp)
    nodos_amp = red_vial.intersecciones(G_amp).set_index("node_id")
    dist = pd.Series(distancia_al_limite(nodos_amp[["x", "y"]].to_numpy(), poligono_m),
                     index=nodos_amp.index)
    interior = dist[dist >= 0]
    ids_orig = {str(n) for n in G.nodes}
    emparejados = interior.index.intersection(pd.Index(sorted(ids_orig)))

    t_orig = red_vial.tramos(G)
    t_amp = red_vial.tramos(G_amp)
    pares = emparejar_tramos(t_orig, t_amp)

    bc_n = pd.read_parquet(ruta_bc_n).set_index("node_id")
    bc_t = pd.read_parquet(ruta_bc_t).set_index("tramo_id")
    dist_tramo = pd.Series(
        distancia_al_limite(np.column_stack([t_orig.geometry.centroid.x,
                                             t_orig.geometry.centroid.y]), poligono_m),
        index=t_orig["tramo_id"].to_numpy())

    def emitir(clave: str, valor: float, unidad: str, estimador: str) -> None:
        canon.emit(clave, float(valor), variant=VARIANTE, unit=unidad, estimator=estimador,
                   inputs=[ruta_orig, ruta_amp, ruta_bc_n, ruta_bc_t, distritos.ruta],
                   script=__file__)

    meta: dict = {"anillo_m": ANILLO_M, "descargado_en": meta_amp.get("descargado_en"),
                  "sha256_anillo": meta_amp.get("sha256"), "nodos_ampliado": len(D_amp),
                  "nodos_interior": len(interior), "nodos_emparejados": len(emparejados),
                  "nodos_hito1": len(ids_orig), "tramos_emparejados": len(pares),
                  "comparacion": {}, "bandas": {}}
    tabla_n = pd.DataFrame({"node_id": emparejados, "dist_limite_m": interior.loc[emparejados]})
    tabla_t = pares.copy()
    tabla_t["dist_limite_m"] = tabla_t["tramo_id"].map(dist_tramo)

    bc_amp = betweenness_anillo(D_amp, t_amp, meta_amp.get("sha256"))

    # Control de la descarga: la de noviembre recortada al área A, contra el Hito 1.
    adentro = {n for n in G_amp.nodes if dist.get(str(n), -1.0) >= 0}
    G_nov = G_amp.subgraph(adentro).copy()
    D_nov = centralidad.a_digrafo(G_nov)
    t_nov = red_vial.tramos(G_nov)
    pares_nov = emparejar_tramos(t_orig, t_nov)
    control: dict = {"tramos_emparejados": len(pares_nov)}
    for peso in PESOS:
        nodos = bc_amp["nodos"][f"bc_{peso}"]
        por_tramo = bc_amp["tramos"].rename(columns={f"bc_{peso}": "betweenness"})
        amp_n = nodos.loc[emparejados]
        amp_t = pd.Series(por_tramo["betweenness"].reindex(pares["tramo_id_amp"]).to_numpy(),
                          index=pares["tramo_id"].to_numpy())
        tabla_n[f"bc_{peso}"] = amp_n.to_numpy()
        tabla_t[f"bc_{peso}"] = amp_t.to_numpy()

        cmp_n = comparar(bc_n[f"bc_{peso}"], amp_n)
        cmp_t = comparar(bc_t[f"bc_{peso}"], amp_t)
        b_n = sesgo_por_banda(bc_n[f"bc_{peso}"], amp_n, interior)
        b_t = sesgo_por_banda(bc_t[f"bc_{peso}"], amp_t, dist_tramo)
        meta["comparacion"][peso] = {"nodos": cmp_n, "tramos": cmp_t}
        meta["bandas"][peso] = {"nodos": b_n.to_dict(orient="records"),
                                "tramos": b_t.to_dict(orient="records")}
        est = (f"betweenness exacta con anillo de {ANILLO_M} m vs Hito 1, solo el interior "
               "emparejado por id de OSM")
        for unidad, cmp in (("nodos", cmp_n), ("tramos", cmp_t)):
            emitir(f"corredores.corr.borde_spearman_{unidad}_{peso}", cmp["spearman"],
                   "rho de Spearman", est)
            emitir(f"corredores.corr.borde_solape_top_{unidad}_{peso}", cmp["solape_top"],
                   f"fracción del top-{TOP} compartida", est)

        # Sesgo cerca del límite vs lejos, en puntos de percentil (tramos: lo que se dibuja).
        comunes = bc_t.index.intersection(amp_t.index)
        cambio = (percentil(amp_t.loc[comunes]) - percentil(bc_t.loc[comunes, f"bc_{peso}"]))
        d = dist_tramo.loc[comunes]
        # Los mismos tramos que las bandas: los de centroide fuera del polígono (d < 0) no
        # entran en ninguna banda, así que tampoco en "cerca".
        cerca = float(cambio[(d >= 0) & (d < CERCA_M)].mean())
        lejos = float(cambio[d >= LEJOS_M].mean())
        meta["comparacion"][peso]["sesgo_cerca"] = cerca
        meta["comparacion"][peso]["sesgo_lejos"] = lejos
        emitir(f"corredores.red.borde_cambio_percentil_cerca_{peso}", cerca,
               "puntos de percentil", f"tramos a menos de {CERCA_M} m del límite; "
               "positivo = el Hito 1 los subestimaba")
        emitir(f"corredores.red.borde_cambio_percentil_lejos_{peso}", lejos,
               "puntos de percentil", f"tramos a {LEJOS_M} m o más del límite")

        _, arcos_nov = brandes.betweenness(D_nov, peso=peso)
        nov_t = brandes.a_tramos(arcos_nov, t_nov, D_nov, peso=peso).set_index("tramo_id")
        nov = pd.Series(nov_t["betweenness"].reindex(pares_nov["tramo_id_amp"]).to_numpy(),
                        index=pares_nov["tramo_id"].to_numpy())
        cmp_nov = comparar(bc_t[f"bc_{peso}"], nov)
        control[peso] = cmp_nov
        est_nov = ("betweenness exacta de la descarga de noviembre recortada al área A vs "
                   "Hito 1 (septiembre): efecto de fecha e imputación, sin anillo")
        emitir(f"corredores.corr.borde_control_descarga_spearman_tramos_{peso}",
               cmp_nov["spearman"], "rho de Spearman", est_nov)
        emitir(f"corredores.corr.borde_control_descarga_solape_top_tramos_{peso}",
               cmp_nov["solape_top"], f"fracción del top-{TOP} compartida", est_nov)

        # El primero del Hito 1 que no es busway: ¿dónde queda con el anillo?
        sensibilidad = _modulo("sensibilidad")
        es_bus = t_orig.set_index("tramo_id")["highway"].map(sensibilidad.es_busway)
        sin_bus = comunes[~es_bus.loc[comunes].to_numpy()]
        r_h1 = bc_t.loc[sin_bus, f"bc_{peso}"].rank(ascending=False, method="min")
        r_amp = amp_t.loc[sin_bus].rank(ascending=False, method="min")
        primero = r_h1.sort_index().idxmin()
        meta["comparacion"][peso]["primero_hito1"] = {
            "tramo_id": primero, "nombre": str(t_orig.set_index("tramo_id").loc[primero, "name"]),
            "puesto_anillo": int(r_amp[primero])}
        emitir(f"corredores.conteo.borde_puesto_del_primero_{peso}", int(r_amp[primero]),
               "puesto con anillo", "el tramo n.º 1 del Hito 1 (sin busway), rankeado entre "
               "los tramos emparejados sin busway con la betweenness del grafo con anillo")

    emitir("corredores.conteo.aristas_anillo", G_amp.number_of_edges(), "aristas dirigidas",
           f"grafo drive del área A con anillo de {ANILLO_M} m, con busway")
    emitir("corredores.conteo.nodos_anillo", len(D_amp), "intersecciones",
           f"grafo drive con buffer de {ANILLO_M} m")
    emitir("corredores.pct.nodos_interior_emparejados", 100 * len(emparejados) / len(ids_orig),
           "% de intersecciones del Hito 1", "mismo id de OSM dentro del área A, en la "
           "descarga del anillo")
    emitir("corredores.conteo.anillo_m", ANILLO_M, "metros",
           "ancho del anillo de amortiguamiento, buffer en EPSG:32718")

    meta["control_descarga"] = control

    # 4. Ranking de intersecciones corregido: con anillo y sin busway, como B y D.
    sensibilidad = _modulo("sensibilidad")
    H_amp, _ = sensibilidad.sin_busway(G_amp)
    D_sin = centralidad.a_digrafo(H_amp)
    nodos_sin = nodos_amp[["x", "y"]].reindex([str(n) for n in D_sin.nodes]).copy()
    nodos_sin["dist_limite_m"] = dist.reindex(nodos_sin.index).to_numpy()
    for peso in PESOS:
        n_sin, _ = brandes.betweenness(D_sin, peso=peso)
        n_sin.index = n_sin.index.astype(str)
        nodos_sin[f"bc_{peso}"] = n_sin.reindex(nodos_sin.index).to_numpy()
    nodos_sin.rename_axis("node_id").reset_index().to_parquet(
        OUT / "borde_bc_anillo_sin_busway_nodos.parquet", index=False)

    tabla_n.to_parquet(OUT / "borde_intersecciones.parquet", index=False)
    tabla_t.to_parquet(OUT / "borde_tramos.parquet", index=False)
    (OUT / "borde.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    for peso in PESOS:
        c = meta["comparacion"][peso]
        print(f"  {peso}: ρ tramos={c['tramos']['spearman']:.3f} · solape top-{TOP}="
              f"{c['tramos']['solape_top']:.2f} · cambio de percentil cerca del límite "
              f"{c['sesgo_cerca']:+.1f} pp, lejos {c['sesgo_lejos']:+.1f} pp")
    print(f"  → {OUT}/borde_*  ({len(D_amp):,} nodos en el grafo ampliado)")


if __name__ == "__main__":
    main()
