"""Corredores con demanda en lugar de pares uniformes (Hito 2, análisis D).

La betweenness del Hito 1 supone que todos los pares de intersecciones intercambian un
viaje: un cruce en un parque pesa lo mismo que uno en una manzana densa. El Hito 1 lo
declaró como limitación y dejó como siguiente paso cruzarla "con una matriz de viajes o
un proxy de población por manzana". Lima no tiene una matriz origen-destino abierta por
intersección. El proxy disponible es la **población residente** de WorldPop 2020 (pixeles
de ~90 m, ajustada a la ONU y restringida a zonas construidas).

1. Cada píxel con población se asigna a la intersección más cercana de la componente
   fuerte gigante del grafo con anillo, si está a menos de ``RADIO_M``. Si no, se descarta
   y se reporta cuánto quedó fuera.
2. Se calcula la betweenness **ponderada por demanda**: el par (s, t) pesa
   población(s) · población(t). Es exacta sobre todos los orígenes poblados
   (``brandes.betweenness_demanda``).
3. Se compara, en los tramos del área A, contra la betweenness uniforme del mismo grafo con
   anillo (``vulnerabilidad_bc_anillo.parquet``): Spearman, solape del top-100 y
   precisión@100 contra las arterias declaradas.
4. Variante de control, **solo pares interiores**: peso 1 a las intersecciones de la
   componente gigante dentro del área A y 0 a las del anillo. La betweenness uniforme del
   grafo ampliado mezcla dos cosas: los desvíos que el anillo abre a los viajes interiores y
   el tránsito de paso entre intersecciones del anillo. Esta variante deja solo lo primero.
5. Control del ancho del anillo: la misma variante de pares interiores sobre el grafo
   recortado a 500 y 1000 m del límite. Si el resultado ya no cambia entre 1000 y 1500 m,
   es poco probable que un anillo más ancho lo mueva.
6. La misma betweenness de pares interiores se correlaciona con el impacto de cerrar un
   tramo (``vulnerabilidad_individual.parquet``), que también solo mide pares interiores.
7. El sesgo de borde de C (cambio de percentil cerca y lejos del límite), con solo pares
   interiores: separa los desvíos de los viajes interiores de los pares con al menos un
   extremo afuera (incluido el tránsito de paso entre intersecciones del anillo).
8. Lectura territorial: cambio medio de percentil por distrito al ponderar por población, y la
   densidad residente de cada distrito.

Población residente no es demanda de viajes: deja fuera el empleo, que concentra los
destinos (San Isidro, el Cercado), y supone que cada residente viaja a cada otro. Es un
paso hacia la demanda, no la demanda.

    uv run python experiments/corredores-criticos/demanda.py
"""

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree
from scipy.stats import spearmanr

SLUG = "corredores-criticos"
VARIANTE = "area_a_drive"
OUT = Path(__file__).resolve().parents[2] / "data" / "silver" / SLUG
FUENTE_POBLACION = "worldpop_peru_2020"
NODATA = -99999.0
RADIO_M = 300.0
PESOS = ("length", "travel_time")
TOP = 100
# Anillos más angostos para el control de ancho: subgrafos del de 1500 m, sin otra descarga.
ANCHOS_CONTROL = (500, 1000)
# Remuestreos del intervalo de confianza de la ρ betweenness–impacto.
N_BOOTSTRAP = 2000
SEED = 42


def _modulo(nombre: str):
    ruta = Path(__file__).with_name(f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def recorte_raster(ruta: Path, lon_min: float, lat_min: float, lon_max: float,
                   lat_max: float) -> tuple[np.ndarray, float, float, float, float]:
    """Ventana del GeoTIFF de WorldPop: (valores, lon0, lat0, dx, dy) de la esquina NO.

    Pillow lee el raster entero (es un solo bloque LZW), así que la memoria pico es la del
    raster completo (~1,3 GB para Perú); el recorte que se devuelve es chico.
    """
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    with Image.open(ruta) as im:
        dx, dy, _ = im.tag_v2[33550]
        _, _, _, lon0, lat0, _ = im.tag_v2[33922]
        c0 = max(0, int(np.floor((lon_min - lon0) / dx)))
        c1 = min(im.size[0], int(np.ceil((lon_max - lon0) / dx)))
        r0 = max(0, int(np.floor((lat0 - lat_max) / dy)))
        r1 = min(im.size[1], int(np.ceil((lat0 - lat_min) / dy)))
        valores = np.asarray(im.crop((c0, r0, c1, r1)), dtype=np.float64)
    valores = np.where(valores <= NODATA / 2, 0.0, valores)
    return valores, lon0 + c0 * dx, lat0 - r0 * dy, dx, dy


def asignar_poblacion(valores: np.ndarray, lon0: float, lat0: float, dx: float, dy: float,
                      nodos_xy: np.ndarray, nodos_id: list, *, radio_m: float = RADIO_M
                      ) -> tuple[dict, float, float]:
    """Suma la población de cada píxel en la intersección más cercana (EPSG:32718).

    Devuelve ``(demanda por nodo, población asignada, población descartada)``. Un píxel
    descartado está a más de ``radio_m`` de toda intersección (cerros, mar, parques
    grandes) y no se le inventa una calle.
    """
    filas, cols = np.nonzero(valores > 0)
    pob = valores[filas, cols]
    lon = lon0 + (cols + 0.5) * dx
    lat = lat0 - (filas + 0.5) * dy
    a_m = Transformer.from_crs("EPSG:4326", "EPSG:32718", always_xy=True)
    x, y = a_m.transform(lon, lat)
    dist, idx = cKDTree(nodos_xy).query(np.column_stack([x, y]))
    dentro = dist <= radio_m
    demanda: dict = {}
    for i, p in zip(idx[dentro], pob[dentro], strict=True):
        n = nodos_id[i]
        demanda[n] = demanda.get(n, 0.0) + float(p)
    return demanda, float(pob[dentro].sum()), float(pob[~dentro].sum())


def rho_impacto_interior(individual: pd.DataFrame, bc_interior: pd.Series,
                         n_top: int) -> dict[str, float]:
    """ρ entre la betweenness de pares interiores y la pérdida de eficiencia, por grupo.

    La pérdida de eficiencia de B solo mide orígenes y destinos del área A, así que la
    betweenness comparable es la de esos mismos pares. Los grupos son los de la muestra de B:
    el top-``n_top`` por betweenness de todos los pares y los tramos al azar fuera de él.
    """
    t = individual.sort_values("bc", ascending=False).reset_index(drop=True)
    t["bc_interior"] = t["tramo_id"].map(bc_interior)
    if t["bc_interior"].isna().any():
        raise ValueError("hay tramos de la muestra de impacto sin betweenness interior")
    top, azar = t.iloc[:n_top], t.iloc[n_top:]

    def rho(d: pd.DataFrame) -> float:
        return float(spearmanr(d["bc_interior"], d["perdida_eficiencia_pp"]).statistic)

    return {"top": rho(top), "azar": rho(azar),
            "top_ic95": ic_bootstrap(top), "azar_ic95": ic_bootstrap(azar)}


def ic_bootstrap(d: pd.DataFrame, *, n: int = N_BOOTSTRAP, seed: int = SEED
                 ) -> tuple[float, float]:
    """Intervalo de 95 % de la ρ de Spearman por bootstrap de percentiles (tramos remuestreados)."""
    rng = np.random.default_rng(seed)
    x = d["bc_interior"].to_numpy()
    y = d["perdida_eficiencia_pp"].to_numpy()
    valores = []
    for _ in range(n):
        i = rng.integers(0, len(x), len(x))
        valores.append(spearmanr(x[i], y[i]).statistic)
    inf, sup = np.nanpercentile(valores, [2.5, 97.5])
    return float(inf), float(sup)


def comparar(uniforme: pd.Series, demanda: pd.Series, *, top: int = TOP) -> dict[str, float]:
    comunes = uniforme.index.intersection(demanda.index)
    u, d = uniforme.loc[comunes], demanda.loc[comunes]
    return {
        "spearman": float(spearmanr(u.to_numpy(), d.to_numpy()).statistic),
        "solape_top": len(set(u.nlargest(top).index) & set(d.nlargest(top).index)) / top,
        "n": int(len(comunes)),
    }


# ─── ejecución ────────────────────────────────────────────────────────────────
def main() -> None:
    from inwatch import canon, fuentes
    from inwatch.unidades import red_vial

    borde = _modulo("borde")
    loader = _modulo("loader")
    sensibilidad = _modulo("sensibilidad")
    centralidad = _modulo("centralidad")
    brandes = _modulo("brandes")
    arterias = _modulo("arterias")

    ruta_bc_u = OUT / "vulnerabilidad_bc_anillo.parquet"
    if not ruta_bc_u.exists():
        raise FileNotFoundError(f"falta {ruta_bc_u}: corre antes vulnerabilidad.py (anillo)")
    pob = fuentes.resolver(FUENTE_POBLACION)
    distritos = fuentes.resolver(loader.FUENTE_POLIGONO)
    poligono = borde.a_metrico(red_vial.poligono_distritos(distritos.ruta, loader.UBIGEOS))

    G, _ = borde.obtener_anillo()
    H, _ = sensibilidad.sin_busway(G)
    D = centralidad.a_digrafo(H)
    tramos = red_vial.tramos(G)
    tramos = tramos.loc[~tramos["highway"].map(sensibilidad.es_busway)].reset_index(drop=True)

    # Solo los nodos de la componente fuerte gigante reciben población: un nodo aislado al
    # quitar el busway, o sin ida y vuelta con el resto, no podría generar viajes y su
    # población inflaría la normalización sin aportar pares.
    gigante = max(nx.strongly_connected_components(D), key=len)
    nodos = [n for n in D.nodes if n in gigante]
    xy = np.array([[H.nodes[n]["x"], H.nodes[n]["y"]] for n in nodos])
    # El GraphML proyectado solo guarda x, y en EPSG:32718: los grados se recalculan.
    a_grados = Transformer.from_crs("EPSG:32718", "EPSG:4326", always_xy=True)
    lonlat = np.column_stack(a_grados.transform(xy[:, 0], xy[:, 1]))
    margen = 0.01
    valores, lon0, lat0, dx, dy = recorte_raster(
        pob.ruta, lonlat[:, 0].min() - margen, lonlat[:, 1].min() - margen,
        lonlat[:, 0].max() + margen, lonlat[:, 1].max() + margen)
    # Solo la población dentro del polígono ampliado: lo de afuera del anillo no tiene
    # calles en este grafo y se cargaría entero sobre los nodos del borde.
    ampliado = poligono.buffer(borde.ANILLO_M)
    filas, cols = np.nonzero(valores > 0)
    a_m = Transformer.from_crs("EPSG:4326", "EPSG:32718", always_xy=True)
    px, py = a_m.transform(lon0 + (cols + 0.5) * dx, lat0 - (filas + 0.5) * dy)
    fuera = borde.distancia_al_limite(np.column_stack([px, py]), ampliado) < 0
    valores[filas[fuera], cols[fuera]] = 0.0
    demanda, asignada, descartada = asignar_poblacion(valores, lon0, lat0, dx, dy, xy, nodos)
    adentro = borde.distancia_al_limite(xy, poligono) >= 0
    solo_interior = {n: 1.0 for n, a in zip(nodos, adentro, strict=True) if a}

    centro = np.column_stack([tramos.geometry.centroid.x, tramos.geometry.centroid.y])
    interior = set(tramos.loc[borde.distancia_al_limite(centro, poligono) >= 0, "tramo_id"])
    bc_u = pd.read_parquet(ruta_bc_u).set_index("tramo_id")

    def emitir(clave: str, valor: float, unidad: str, estimador: str) -> None:
        canon.emit(clave, float(valor), variant=VARIANTE, unit=unidad, estimator=estimador,
                   inputs=[OUT / borde.GRAPHML_ANILLO, pob.ruta, ruta_bc_u, distritos.ruta],
                   script=__file__)

    meta: dict = {"radio_m": RADIO_M, "poblacion_asignada": asignada,
                  "poblacion_descartada": descartada, "nodos_con_poblacion": len(demanda),
                  "nodos": len(nodos), "nodos_interiores": len(solo_interior), "segundos": {},
                  "comparacion": {}, "precision": {}, "solo_interior": {}}
    tabla = tramos[["tramo_id"]].copy()
    for peso in PESOS:
        t0 = time.perf_counter()
        _, arcos = brandes.betweenness_demanda(D, peso=peso, demanda=demanda)
        _, arcos_i = brandes.betweenness_demanda(D, peso=peso, demanda=solo_interior)
        meta["segundos"][peso] = round(time.perf_counter() - t0, 1)
        por_tramo = brandes.a_tramos(arcos, tramos, D, peso=peso).set_index("tramo_id")
        tabla[f"bc_{peso}"] = tabla["tramo_id"].map(por_tramo["betweenness"])
        por_tramo_i = brandes.a_tramos(arcos_i, tramos, D, peso=peso).set_index("tramo_id")
        tabla[f"bc_interior_{peso}"] = tabla["tramo_id"].map(por_tramo_i["betweenness"])

    t_int = tabla[tabla["tramo_id"].isin(interior)].set_index("tramo_id")
    u_int = bc_u.loc[bc_u.index.isin(interior)]
    atributos = tramos[tramos["tramo_id"].isin(interior)]
    unida_d = arterias.unir(atributos, t_int.reset_index())
    unida_u = arterias.unir(atributos, u_int.reset_index())
    i_int = t_int[[f"bc_interior_{p}" for p in PESOS]].rename(
        columns={f"bc_interior_{p}": f"bc_{p}" for p in PESOS})
    unida_i = arterias.unir(atributos, i_int.reset_index())
    est_i = ("betweenness exacta solo entre pares de intersecciones del área A (peso 0 al "
             "anillo), grafo con anillo sin busway, tramos del área A")
    est = (f"betweenness exacta ponderada por población WorldPop 2020 (radio {RADIO_M:g} m), "
           "grafo con anillo sin busway, tramos del área A")
    for peso in PESOS:
        cmp = comparar(u_int[f"bc_{peso}"], t_int[f"bc_{peso}"])
        meta["comparacion"][peso] = cmp
        p_d = arterias.precision_en_k(unida_d, peso=peso, k=TOP)
        p_u = arterias.precision_en_k(unida_u, peso=peso, k=TOP)
        meta["precision"][peso] = {"demanda": p_d, "uniforme_anillo": p_u}
        emitir(f"corredores.corr.demanda_spearman_tramos_{peso}", cmp["spearman"],
               "rho de Spearman", est + " vs uniforme del mismo grafo")
        emitir(f"corredores.corr.demanda_solape_top_tramos_{peso}", cmp["solape_top"],
               f"fracción del top-{TOP} compartida", est + " vs uniforme del mismo grafo")
        emitir(f"corredores.pct.demanda_precision_top_{peso}", p_d["precision"],
               f"% del top-{TOP} que es arterial declarada", est)
        emitir(f"corredores.pct.anillo_precision_top_{peso}", p_u["precision"],
               f"% del top-{TOP} que es arterial declarada",
               "betweenness uniforme exacta, grafo con anillo sin busway, tramos del área A")
        cmp_i = comparar(u_int[f"bc_{peso}"], i_int[f"bc_{peso}"])
        p_i = arterias.precision_en_k(unida_i, peso=peso, k=TOP)
        meta["solo_interior"][peso] = {"comparacion": cmp_i, "precision": p_i}
        emitir(f"corredores.pct.anillo_interior_precision_top_{peso}", p_i["precision"],
               f"% del top-{TOP} que es arterial declarada", est_i)
        emitir(f"corredores.corr.anillo_interior_spearman_tramos_{peso}", cmp_i["spearman"],
               "rho de Spearman", est_i + " vs uniforme del mismo grafo")
        emitir(f"corredores.corr.anillo_interior_solape_top_tramos_{peso}", cmp_i["solape_top"],
               f"fracción del top-{TOP} compartida", est_i + " vs uniforme del mismo grafo")
    # 5. ancho del anillo: subgrafos a menos de 500 y 1000 m del límite del área A
    xy_todos = np.array([[H.nodes[n]["x"], H.nodes[n]["y"]] for n in H.nodes])
    dist_nodo = dict(zip(H.nodes, borde.distancia_al_limite(xy_todos, poligono), strict=True))
    meta["ancho_anillo"] = {}
    for ancho in ANCHOS_CONTROL:
        dentro = {n for n, d in dist_nodo.items() if d >= -ancho}
        D_a = centralidad.a_digrafo(H.subgraph(dentro).copy())
        gigante_a = max(nx.strongly_connected_components(D_a), key=len)
        w_a = {n: 1.0 for n in gigante_a if dist_nodo[n] >= 0}
        tramos_a = tramos[tramos["u"].isin(dentro) & tramos["v"].isin(dentro)]
        a_int = pd.DataFrame(index=i_int.index)
        for peso in PESOS:
            _, arcos_a = brandes.betweenness_demanda(D_a, peso=peso, demanda=w_a)
            pt = brandes.a_tramos(arcos_a, tramos_a, D_a, peso=peso).set_index("tramo_id")
            a_int[f"bc_{peso}"] = pt["betweenness"].reindex(a_int.index).fillna(0.0)
        unida_a = arterias.unir(atributos, a_int.reset_index())
        meta["ancho_anillo"][ancho] = {"nodos": len(dentro), "nodos_interiores": len(w_a)}
        est_a = (f"betweenness exacta solo entre pares del área A, grafo con anillo de {ancho} m "
                 f"(subgrafo del de {borde.ANILLO_M} m) sin busway, tramos del área A")
        for peso in PESOS:
            p_a = arterias.precision_en_k(unida_a, peso=peso, k=TOP)
            cmp_a = comparar(i_int[f"bc_{peso}"], a_int[f"bc_{peso}"])
            meta["ancho_anillo"][ancho][peso] = {"precision": p_a, "vs_1500": cmp_a}
            emitir(f"corredores.pct.anillo{ancho}_interior_precision_top_{peso}",
                   p_a["precision"], f"% del top-{TOP} que es arterial declarada", est_a)
            emitir(f"corredores.corr.anillo{ancho}_interior_solape_top_tramos_{peso}",
                   cmp_a["solape_top"], f"fracción del top-{TOP} compartida con el anillo de "
                   f"{borde.ANILLO_M} m", est_a)
    # 6. La betweenness de pares interiores frente al impacto de un cierre (análisis B)
    vuln = _modulo("vulnerabilidad")
    ruta_ind = OUT / "vulnerabilidad_individual.parquet"
    individual = pd.read_parquet(ruta_ind)
    meta["impacto_interior"] = {}
    for peso in PESOS:
        r = rho_impacto_interior(individual[individual["peso"] == peso],
                                 tabla.set_index("tramo_id")[f"bc_interior_{peso}"],
                                 vuln.N_INDIVIDUAL)
        meta["impacto_interior"][peso] = r
        for grupo, texto in (("top", f"el top-{vuln.N_INDIVIDUAL} por betweenness de todos "
                                     "los pares"),
                             ("azar", f"los {vuln.N_INDIVIDUAL} tramos al azar")):
            insumos_rho = [OUT / borde.GRAPHML_ANILLO, distritos.ruta, ruta_ind]
            canon.emit(f"corredores.corr.bc_interior_vs_impacto_{grupo}_{peso}", r[grupo],
                       variant=VARIANTE, unit="rho de Spearman",
                       estimator=f"betweenness de solo pares interiores vs pérdida de eficiencia "
                                 f"al cerrar un tramo, en {texto}, red con anillo",
                       inputs=insumos_rho, script=__file__)
            for extremo, valor in zip(("inf", "sup"), r[f"{grupo}_ic95"], strict=True):
                canon.emit(f"corredores.corr.bc_interior_vs_impacto_{grupo}_ic95_{extremo}_{peso}",
                           valor, variant=VARIANTE, unit="rho de Spearman",
                           estimator=f"extremo {extremo} del intervalo de 95 % por bootstrap "
                                     f"({N_BOOTSTRAP} remuestreos de tramos, semilla {SEED}), "
                                     f"en {texto}",
                           inputs=insumos_rho, script=__file__)
    # 7. El sesgo de borde de C con solo pares interiores: cambio de percentil de cada tramo
    # contra el recorte del Hito 1 sin busway, donde todos los pares ya son interiores.
    ruta_h1 = OUT / sensibilidad.GRAPHML
    ruta_base = OUT / "sensibilidad_busway_tramos.parquet"
    G_h1, _ = red_vial.cargar(ruta_h1)
    t_h1 = red_vial.tramos(G_h1)
    t_h1 = t_h1.loc[~t_h1["highway"].map(sensibilidad.es_busway)].reset_index(drop=True)
    base = pd.read_parquet(ruta_base).set_index("tramo_id")
    pares = borde.emparejar_tramos(t_h1, tramos)
    dist_h1 = pd.Series(
        borde.distancia_al_limite(np.column_stack([t_h1.geometry.centroid.x,
                                                   t_h1.geometry.centroid.y]), poligono),
        index=t_h1["tramo_id"].to_numpy())
    meta["borde_interior"] = {"tramos_emparejados": len(pares)}
    for peso in PESOS:
        amp = pd.Series(tabla.set_index("tramo_id")[f"bc_interior_{peso}"]
                        .reindex(pares["tramo_id_amp"]).to_numpy(),
                        index=pares["tramo_id"].to_numpy())
        comunes = base.index.intersection(amp.index)
        cambio = (borde.percentil(amp.loc[comunes])
                  - borde.percentil(base.loc[comunes, f"bc_{peso}"]))
        d = dist_h1.loc[comunes]
        cerca = float(cambio[(d >= 0) & (d < borde.CERCA_M)].mean())
        lejos = float(cambio[d >= borde.LEJOS_M].mean())
        meta["borde_interior"][peso] = {"cerca": cerca, "lejos": lejos}
        for banda, valor, texto in (("cerca", cerca, f"a menos de {borde.CERCA_M} m"),
                                    ("lejos", lejos, f"a {borde.LEJOS_M} m o más")):
            canon.emit(f"corredores.red.borde_interior_cambio_percentil_{banda}_{peso}", valor,
                       variant=VARIANTE, unit="puntos de percentil",
                       estimator=f"tramos {texto} del límite: betweenness de solo pares "
                                 "interiores con anillo vs recorte del Hito 1, ambos sin busway",
                       inputs=[OUT / borde.GRAPHML_ANILLO, distritos.ruta, ruta_h1, ruta_base],
                       script=__file__)
    # 8. Lectura territorial de la Figura 11: cambio medio de percentil (por tiempo) de los
    # tramos de cada distrito al ponderar por población, y su densidad residente.
    import unicodedata

    import geopandas as gpd

    def _slug(nombre: str) -> str:
        sin_tildes = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
        return sin_tildes.strip().lower().replace(" ", "_")

    distr = gpd.read_file(distritos.ruta)
    distr = distr[distr["UBIGEO"].astype(str).isin(loader.UBIGEOS)].to_crs(tramos.crs)
    comunes = t_int.index.intersection(u_int.index)
    cambio_t = (borde.percentil(t_int.loc[comunes, "bc_travel_time"])
                - borde.percentil(u_int.loc[comunes, "bc_travel_time"]))
    centros = gpd.GeoDataFrame(
        {"tramo_id": list(comunes)},
        geometry=tramos.set_index("tramo_id").loc[list(comunes)].geometry.centroid.values,
        crs=tramos.crs)
    en_distrito = gpd.sjoin(centros, distr[["DISTRITO", "geometry"]], predicate="within")
    nodos_pob = gpd.GeoDataFrame(
        {"poblacion": list(demanda.values())},
        geometry=gpd.points_from_xy([H.nodes[n]["x"] for n in demanda],
                                    [H.nodes[n]["y"] for n in demanda]), crs=tramos.crs)
    pob_distrito = gpd.sjoin(nodos_pob, distr[["DISTRITO", "geometry"]],
                             predicate="within").groupby("DISTRITO")["poblacion"].sum()
    area_km2 = distr.set_index("DISTRITO").geometry.area / 1e6
    meta["por_distrito"] = {}
    for nombre, grupo in en_distrito.groupby("DISTRITO"):
        slug = _slug(nombre)
        cambio_medio = float(cambio_t.loc[grupo["tramo_id"]].mean())
        densidad = float(pob_distrito.get(nombre, 0.0) / area_km2[nombre])
        meta["por_distrito"][slug] = {"cambio_percentil_tiempo": cambio_medio,
                                      "hab_km2": densidad, "tramos": len(grupo)}
        insumos = [OUT / borde.GRAPHML_ANILLO, pob.ruta, ruta_bc_u, distritos.ruta]
        canon.emit(f"corredores.red.demanda_cambio_percentil_{slug}_travel_time",
                   cambio_medio, variant=VARIANTE, unit="puntos de percentil",
                   estimator=f"cambio medio de percentil de los tramos de {nombre} al ponderar "
                             "por población (por tiempo), grafo con anillo sin busway",
                   inputs=insumos, script=__file__)
        canon.emit(f"corredores.conteo.densidad_{slug}", densidad, variant=VARIANTE,
                   unit="habitantes por km²",
                   estimator=f"población WorldPop 2020 asignada a intersecciones de {nombre}, "
                             "sobre la superficie del distrito",
                   inputs=insumos, script=__file__)
    emitir("corredores.conteo.poblacion_anillo", asignada, "personas",
           f"WorldPop 2020 asignada a una intersección a ≤ {RADIO_M:g} m, área A + anillo")
    emitir("corredores.pct.poblacion_descartada", 100 * descartada / (asignada + descartada),
           "% de la población del área ampliada", f"píxeles a más de {RADIO_M:g} m de toda "
           "intersección")

    tabla.to_parquet(OUT / "demanda_tramos.parquet", index=False)
    pd.DataFrame({"node_id": [str(n) for n in demanda], "poblacion": list(demanda.values())}
                 ).to_parquet(OUT / "demanda_nodos.parquet", index=False)
    (OUT / "demanda.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    for peso in PESOS:
        c = meta["comparacion"][peso]
        p = meta["precision"][peso]
        print(f"  {peso}: ρ uniforme–demanda={c['spearman']:.3f} · solape top-{TOP}="
              f"{c['solape_top']:.2f} · precisión@{TOP} demanda {p['demanda']['precision']:.1f}"
              f" % vs uniforme {p['uniforme_anillo']['precision']:.1f} %")
        i = meta["solo_interior"][peso]
        print(f"    solo pares interiores: ρ con uniforme={i['comparacion']['spearman']:.3f} · "
              f"precisión@{TOP} {i['precision']['precision']:.1f} %")
        for ancho in ANCHOS_CONTROL:
            a = meta["ancho_anillo"][ancho][peso]
            print(f"    anillo de {ancho} m: precisión@{TOP} {a['precision']['precision']:.1f} % · "
                  f"solape con {borde.ANILLO_M} m {a['vs_1500']['solape_top']:.2f}")
    print(f"  → {OUT}/demanda_*  ({asignada:,.0f} personas asignadas, "
          f"{descartada:,.0f} descartadas)")


if __name__ == "__main__":
    main()
