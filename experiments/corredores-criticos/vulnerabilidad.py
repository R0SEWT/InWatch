"""¿Cuánto se degrada la red al cerrar los corredores críticos? (Hito 2, análisis B).

La betweenness dice por dónde pasan los caminos mínimos. No dice qué pasa si esa calle
se cierra: en una trama densa puede haber un desvío casi igual de bueno, y en una
avenida sin paralelas, no. Este script lo mide retirando tramos y recalculando las
distancias.

**Red.** Es la vehicular, sin el busway (``sensibilidad.py`` muestra que el ranking casi
no cambia). Quitarlo evita que el primer "corredor" que se cierra sea uno por el que
ningún auto podía pasar.

**Dos escenarios** (``python vulnerabilidad.py [anillo|recorte]``):

- ``anillo``, el principal: la red del área A más el anillo de ``borde.py``. Orígenes,
  destinos y tramos que se cierran están dentro del área A, pero los desvíos pueden salir
  al anillo, como en la calle.
- ``recorte``: el grafo del Hito 1, que termina en el límite del polígono. Ahí, cerrar un
  tramo de 6 m de la Av. José Gálvez Barrenechea partía la componente fuerte gigante en
  dos, porque el recorte había quitado los desvíos por los distritos vecinos. Se conserva
  para medir cuánto del daño era el borde y no la red.

**Medida.** Eficiencia global (Latora y Marchiori, 2001): E = ⟨1/d(s,t)⟩ sobre pares
s ≠ t, donde un par sin camino aporta 0. Así la desconexión y el desvío quedan en una
misma escala, sin descartar pares. Se estima sobre ``N_FUENTES`` orígenes muestreados de
la componente fuerte gigante, contra **todos** los destinos, y se reporta relativa a la
red intacta. Junto a ella van el % de pares que quedan sin camino, el aumento medio del
tiempo o de la distancia entre los pares que siguen conectados, y el tamaño de la
componente fuerte gigante.

**Estrategias de retiro**, de 0 a ``K_MAX`` tramos:

- ``dirigido``: por betweenness de la red intacta, de mayor a menor (ataque estático).
- ``adaptativo``: se recalcula la betweenness después de cada retiro y se quita la
  mayor (Holme et al., 2002). Usa la aproximación con ``K_ADAPTATIVO`` fuentes.
- ``azar``: orden aleatorio sobre todos los tramos candidatos (``REPETICIONES`` órdenes).
- ``arterias``: orden aleatorio solo entre las arterias declaradas. Es lo que haría
  quien solo conoce la jerarquía oficial de OSM.

Además se mide el **impacto individual** de retirar un solo tramo, para el top por
betweenness y para una muestra al azar. Si betweenness alta implicara impacto alto, no
haría falta medir la vulnerabilidad aparte. Y los **puentes** (en sentido de teoría de
grafos) del grafo no dirigido: tramos cuya remoción parte la red.

    uv run python experiments/corredores-criticos/vulnerabilidad.py           # anillo
    uv run python experiments/corredores-criticos/vulnerabilidad.py recorte
"""

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.stats import spearmanr

SLUG = "corredores-criticos"
VARIANTE = "area_a_drive"
OUT = Path(__file__).resolve().parents[2] / "data" / "silver" / SLUG
GRAPHML = "area_a_drive.graphml"
PESOS = ("length", "travel_time")
SEED = 42
N_FUENTES = 300
K_MAX = 50
REPETICIONES = 30
K_ADAPTATIVO = 1000
N_INDIVIDUAL = 200
TOP = 100
EPS = 1e-9  # csgraph trata el 0 como "sin arista"
COLUMNA_DE_PESO = {"length": "largo_m", "travel_time": "travel_time"}


def _modulo(nombre: str):
    ruta = Path(__file__).with_name(f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _par(u, v) -> tuple:
    return tuple(sorted((u, v), key=str))


# ─── la red en arreglos ───────────────────────────────────────────────────────
class Red:
    """Los arcos de ``G`` en arreglos de numpy, cada uno con el tramo al que pertenece.

    Retirar un tramo es apagar sus arcos (uno si la calle es de un sentido, dos si es
    doble), no tocar el par de nodos. Si hay una calle paralela entre los mismos dos
    cruces, el par sigue conectado por ella, con su propio largo y tiempo, que es lo que
    pasaría en la calle.
    """

    def __init__(self, G: nx.MultiDiGraph, tramos: pd.DataFrame):
        self.nodos = list(G.nodes)
        self.n = len(self.nodos)
        idx = {nodo: i for i, nodo in enumerate(self.nodos)}
        self.tramo_ids = tramos["tramo_id"].tolist()
        pos_tramo = {t: i for i, t in enumerate(self.tramo_ids)}

        candidatos: dict[tuple, list[tuple[str, float]]] = {}
        for t, u, v, largo in zip(tramos["tramo_id"], tramos["u"], tramos["v"],
                                  tramos["largo_m"], strict=True):
            candidatos.setdefault(_par(u, v), []).append((t, float(largo)))

        usados: dict[str, int] = {}
        s, d, tramo, largo, tiempo = [], [], [], [], []
        for u, v, _k, datos in G.edges(keys=True, data=True):
            opciones = candidatos.get(_par(u, v))
            if not opciones:
                raise ValueError(f"el arco ({u}, {v}) no tiene tramo")
            # Entre paralelas, el tramo de largo más parecido; si empatan, el menos usado
            # (un tramo de doble sentido junta exactamente dos arcos).
            elegido = min(opciones, key=lambda o: (abs(o[1] - float(datos["length"])),
                                                   usados.get(o[0], 0), o[0]))[0]
            usados[elegido] = usados.get(elegido, 0) + 1
            s.append(idx[u])
            d.append(idx[v])
            tramo.append(pos_tramo[elegido])
            largo.append(float(datos["length"]))
            tiempo.append(float(datos["travel_time"]))
        sin_arco = set(self.tramo_ids) - set(usados)
        if sin_arco:
            raise ValueError(f"{len(sin_arco)} tramos sin arco, p. ej. {sorted(sin_arco)[:3]}")
        self.s = np.asarray(s, dtype=np.int32)
        self.d = np.asarray(d, dtype=np.int32)
        self.tramo = np.asarray(tramo, dtype=np.int32)
        self.w = {"length": np.asarray(largo), "travel_time": np.asarray(tiempo)}

    @property
    def n_tramos(self) -> int:
        return len(self.tramo_ids)

    def matriz(self, retirados: np.ndarray, peso: str) -> csr_matrix:
        """Matriz de adyacencia con los tramos retirados apagados y paralelas al mínimo."""
        activos = ~retirados[self.tramo]
        s, d, w = self.s[activos], self.d[activos], self.w[peso][activos]
        orden = np.lexsort((w, d, s))
        s, d, w = s[orden], d[orden], w[orden]
        primero = np.ones(len(s), dtype=bool)
        primero[1:] = (s[1:] != s[:-1]) | (d[1:] != d[:-1])
        return csr_matrix((np.maximum(w[primero], EPS), (s[primero], d[primero])),
                          shape=(self.n, self.n))

    def digrafo(self, retirados: np.ndarray, peso: str) -> nx.DiGraph:
        """El mismo estado como ``nx.DiGraph`` con ids originales, para la betweenness."""
        M = self.matriz(retirados, peso).tocoo()
        D = nx.DiGraph()
        D.add_nodes_from(self.nodos)
        D.add_weighted_edges_from(
            ((self.nodos[i], self.nodos[j], float(w)) for i, j, w in
             zip(M.row, M.col, M.data, strict=True)), weight=peso)
        return D




def fuentes_od(red: Red, n: int = N_FUENTES, seed: int = SEED,
               entre: np.ndarray | None = None) -> np.ndarray:
    """Orígenes muestreados de la componente fuerte gigante de la red intacta.

    ``entre`` restringe el muestreo a esos nodos (el interior del área A en el escenario
    con anillo).
    """
    M = red.matriz(np.zeros(red.n_tramos, dtype=bool), "length")
    _, etiqueta = connected_components(M, directed=True, connection="strong")
    gigante = np.flatnonzero(etiqueta == np.bincount(etiqueta).argmax())
    if entre is not None:
        gigante = np.intersect1d(gigante, entre)
    rng = np.random.default_rng(seed)
    return np.sort(rng.choice(gigante, size=min(n, len(gigante)), replace=False))


def distancias(red: Red, retirados: np.ndarray, peso: str, fuentes: np.ndarray,
               destinos: np.ndarray | None = None) -> np.ndarray:
    """Distancias mínimas desde ``fuentes``; solo las columnas de ``destinos`` si se dan."""
    dist = dijkstra(red.matriz(retirados, peso), directed=True, indices=fuentes)
    return dist if destinos is None else dist[:, destinos]


def medir(red: Red, retirados: np.ndarray, peso: str, fuentes: np.ndarray,
          base: np.ndarray, destinos: np.ndarray | None = None) -> dict[str, float]:
    """Eficiencia relativa, % de pares que pierden el camino, aumento medio y SCC gigante.

    ``base`` son las distancias de la red intacta desde las mismas fuentes y a los mismos
    destinos (todos los nodos si ``destinos`` es None). La SCC gigante se reporta como el %
    de los destinos que caen en ella: en el escenario con anillo, lo que importa es si el
    área A sigue unida, no el anillo.
    """
    destinos = np.arange(red.n) if destinos is None else destinos
    dist = distancias(red, retirados, peso, fuentes, destinos)
    mismo = destinos[None, :] == fuentes[:, None]  # el par (s, s) no cuenta
    con_camino_base = np.isfinite(base) & ~mismo
    n_pares = float((~mismo).sum())

    def eficiencia(m: np.ndarray) -> float:
        inv = np.zeros_like(m)
        finito = np.isfinite(m) & (m > 0) & ~mismo
        inv[finito] = 1.0 / m[finito]
        return float(inv.sum()) / n_pares

    siguen = con_camino_base & np.isfinite(dist)
    _, etiqueta = connected_components(red.matriz(retirados, peso), directed=True,
                                       connection="strong")
    gigante = np.bincount(etiqueta).argmax()
    return {
        "eficiencia_rel": 100 * eficiencia(dist) / eficiencia(base),
        "pct_sin_camino": 100 * float((con_camino_base & ~np.isfinite(dist)).sum())
        / float(con_camino_base.sum()),
        # Sin pares conectados no hay aumento que medir: NaN, no 0 ni un warning de numpy.
        "aumento_pct": (100 * (float(np.mean(dist[siguen] / base[siguen])) - 1.0)
                        if siguen.any() else float("nan")),
        "scc_gigante_pct": 100 * float((etiqueta[destinos] == gigante).mean()),
    }


# ─── estrategias ──────────────────────────────────────────────────────────────
def orden_por_betweenness(red: Red, bc: pd.Series,
                          candidatos: np.ndarray | None = None) -> np.ndarray:
    """Índices de tramo de mayor a menor betweenness; el empate lo rompe el ``tramo_id``.

    Con ``candidatos``, solo esos tramos entran al orden.
    """
    pos = np.arange(red.n_tramos) if candidatos is None else np.asarray(candidatos)
    t = pd.DataFrame({"pos": pos, "tramo_id": [red.tramo_ids[i] for i in pos]})
    t["bc"] = [float(bc.get(x, 0.0)) for x in t["tramo_id"]]
    return t.sort_values(["bc", "tramo_id"], ascending=[False, True])["pos"].to_numpy()


def curva(red: Red, orden: np.ndarray, peso: str, fuentes: np.ndarray,
          k_max: int = K_MAX, destinos: np.ndarray | None = None) -> list[dict]:
    """Mide la red tras retirar los primeros k tramos de ``orden``, para k = 0..k_max."""
    base = distancias(red, np.zeros(red.n_tramos, dtype=bool), peso, fuentes, destinos)
    retirados = np.zeros(red.n_tramos, dtype=bool)
    filas = [{"k": 0, **medir(red, retirados, peso, fuentes, base, destinos)}]
    for k in range(1, k_max + 1):
        retirados[orden[k - 1]] = True
        filas.append({"k": k, **medir(red, retirados, peso, fuentes, base, destinos)})
    return filas


def curva_adaptativa(red: Red, tramos: pd.DataFrame, peso: str, fuentes: np.ndarray,
                     k_max: int = K_MAX, k_bc: int = K_ADAPTATIVO, seed: int = SEED,
                     procesos: int | None = None, destinos: np.ndarray | None = None,
                     candidatos: np.ndarray | None = None) -> tuple[list[dict], list[str]]:
    """Ataque adaptativo: antes de cada retiro se recalcula la betweenness (aproximada).

    La betweenness se recalcula sobre toda la red (con el anillo, si lo hay), y se retira
    la mayor entre los ``candidatos`` que siguen abiertos.
    """
    brandes = _modulo("brandes")
    base = distancias(red, np.zeros(red.n_tramos, dtype=bool), peso, fuentes, destinos)
    retirados = np.zeros(red.n_tramos, dtype=bool)
    filas = [{"k": 0, **medir(red, retirados, peso, fuentes, base, destinos)}]
    orden: list[str] = []
    pos = {t: i for i, t in enumerate(red.tramo_ids)}
    elegibles = (set(red.tramo_ids) if candidatos is None
                 else {red.tramo_ids[i] for i in candidatos})
    for k in range(1, k_max + 1):
        D = red.digrafo(retirados, peso)
        _, arcos = brandes.betweenness(D, peso=peso, k=k_bc, seed=seed, procesos=procesos)
        activos = tramos.loc[~retirados[[pos[t] for t in tramos["tramo_id"]]]]
        bc = brandes.a_tramos(arcos, activos, D, peso=peso).set_index("tramo_id")
        bc = bc.loc[bc.index.isin(elegibles), "betweenness"].sort_index()
        siguiente = bc.idxmax()
        retirados[pos[siguiente]] = True
        elegibles.discard(siguiente)
        orden.append(siguiente)
        filas.append({"k": k, **medir(red, retirados, peso, fuentes, base, destinos)})
    return filas, orden


def impacto_individual(red: Red, indices: np.ndarray, peso: str, fuentes: np.ndarray,
                       destinos: np.ndarray | None = None) -> list[dict]:
    """Pérdida de eficiencia (en puntos %) al retirar UN tramo, para cada índice dado."""
    base = distancias(red, np.zeros(red.n_tramos, dtype=bool), peso, fuentes, destinos)
    salida = []
    for i in indices:
        retirados = np.zeros(red.n_tramos, dtype=bool)
        retirados[i] = True
        m = medir(red, retirados, peso, fuentes, base, destinos)
        salida.append({"tramo_id": red.tramo_ids[i], "perdida_eficiencia_pp":
                       100.0 - m["eficiencia_rel"], "pct_sin_camino": m["pct_sin_camino"]})
    return salida


def puentes(tramos: pd.DataFrame) -> set[str]:
    """Tramos que son puente en el grafo simple no dirigido (y sin paralela)."""
    U = nx.Graph()
    conteo: dict[tuple, int] = {}
    por_par: dict[tuple, str] = {}
    for t, u, v in zip(tramos["tramo_id"], tramos["u"], tramos["v"], strict=True):
        p = _par(u, v)
        conteo[p] = conteo.get(p, 0) + 1
        por_par[p] = t
        U.add_edge(*p)
    return {por_par[_par(u, v)] for u, v in nx.bridges(U) if conteo[_par(u, v)] == 1}


# ─── escenarios ───────────────────────────────────────────────────────────────
ESCENARIOS = ("anillo", "recorte")


def preparar_escenario(nombre: str) -> dict:
    """Red, candidatos, orígenes, destinos y betweenness de partida de cada escenario.

    - ``anillo`` (el principal): el grafo del área A con el anillo de ``borde.py``, sin
      busway. Orígenes y destinos dentro del área A, candidatos solo los tramos del área A,
      pero los caminos pueden salir al anillo, como en la calle. La betweenness de partida
      se calcula exacta sobre ese mismo grafo.
    - ``recorte``: el grafo del Hito 1 tal cual, sin busway. Se conserva para mostrar cuánto
      del daño medido era el borde del polígono.
    """
    from inwatch import fuentes as fuentes_mod
    from inwatch.unidades import red_vial

    sensibilidad = _modulo("sensibilidad")
    arterias = _modulo("arterias")
    if nombre == "recorte":
        ruta = OUT / GRAPHML
        ruta_bc = OUT / "sensibilidad_busway_tramos.parquet"
        for r in (ruta, ruta_bc):
            if not r.exists():
                raise FileNotFoundError(f"falta {r}: corre antes loader.py y sensibilidad.py")
        G, _ = red_vial.cargar(ruta)
        H, _ = sensibilidad.sin_busway(G)
        tramos = red_vial.tramos(G)
        tramos = tramos.loc[~tramos["highway"].map(sensibilidad.es_busway)].reset_index(
            drop=True)
        red = Red(H, tramos)
        candidatos = np.arange(red.n_tramos)
        destinos = np.arange(red.n)
        bc = pd.read_parquet(ruta_bc).set_index("tramo_id")
        insumos = [ruta, ruta_bc]
    elif nombre == "anillo":
        borde = _modulo("borde")
        loader = _modulo("loader")
        centralidad = _modulo("centralidad")
        brandes = _modulo("brandes")
        G, _ = borde.obtener_anillo()
        H, _ = sensibilidad.sin_busway(G)
        tramos = red_vial.tramos(G)
        tramos = tramos.loc[~tramos["highway"].map(sensibilidad.es_busway)].reset_index(
            drop=True)
        red = Red(H, tramos)
        distritos = fuentes_mod.resolver(loader.FUENTE_POLIGONO)
        poligono = borde.a_metrico(red_vial.poligono_distritos(distritos.ruta,
                                                               loader.UBIGEOS))
        xy = np.array([[H.nodes[n]["x"], H.nodes[n]["y"]] for n in red.nodos])
        destinos = np.flatnonzero(borde.distancia_al_limite(xy, poligono) >= 0)
        centro = np.column_stack([tramos.geometry.centroid.x, tramos.geometry.centroid.y])
        candidatos = np.flatnonzero(borde.distancia_al_limite(centro, poligono) >= 0)

        ruta_bc = OUT / "vulnerabilidad_bc_anillo.parquet"
        ruta_bc_meta = OUT / "vulnerabilidad_bc_anillo.meta.json"
        sha_grafo = json.loads((OUT / borde.GRAPHML_ANILLO).with_suffix(".meta.json")
                               .read_text(encoding="utf-8")).get("sha256")
        guardado = (json.loads(ruta_bc_meta.read_text(encoding="utf-8"))
                    if ruta_bc_meta.exists() else {})
        vigente = (ruta_bc.exists() and guardado.get("sha256_grafo") == sha_grafo
                   and guardado.get("adjudicacion") == brandes.ADJUDICACION)
        # La caché solo vale para el mismo GraphML y el mismo criterio de adjudicación.
        if not vigente:
            D = centralidad.a_digrafo(H)
            tabla = tramos[["tramo_id"]].copy()
            for peso in PESOS:
                _, arcos = brandes.betweenness(D, peso=peso)
                por_tramo = brandes.a_tramos(arcos, tramos, D, peso=peso)
                tabla = tabla.merge(por_tramo.rename(columns={"betweenness": f"bc_{peso}"}),
                                    on="tramo_id")
            tabla.to_parquet(ruta_bc, index=False)
            ruta_bc_meta.write_text(json.dumps({"sha256_grafo": sha_grafo,
                                                "adjudicacion": brandes.ADJUDICACION},
                                               indent=2) + "\n", encoding="utf-8")
        bc = pd.read_parquet(ruta_bc).set_index("tramo_id")
        insumos = [OUT / borde.GRAPHML_ANILLO, distritos.ruta, ruta_bc]
    else:
        raise ValueError(f"escenario desconocido '{nombre}': {ESCENARIOS}")

    arterial = arterias.clasificar(tramos)["arterial"].to_numpy()
    return {"red": red, "tramos": tramos, "candidatos": candidatos, "destinos": destinos,
            "fuentes": fuentes_od(red, entre=destinos), "bc": bc, "insumos": insumos,
            "arteriales": np.intersect1d(np.flatnonzero(arterial), candidatos)}


# ─── ejecución ────────────────────────────────────────────────────────────────
def _tarea(nombre: str, red: Red, peso: str, fuentes: np.ndarray, orden: np.ndarray,
           rep: int, destinos: np.ndarray) -> list[dict]:
    return [{"estrategia": nombre, "peso": peso, "rep": rep, **f}
            for f in curva(red, orden, peso, fuentes, destinos=destinos)]


def _tarea_individual(red: Red, indices: np.ndarray, peso: str, fuentes: np.ndarray,
                      destinos: np.ndarray):
    return [{"peso": peso, **f}
            for f in impacto_individual(red, indices, peso, fuentes, destinos)]


def main(escenario: str = "anillo") -> None:
    from inwatch import canon

    brandes = _modulo("brandes")
    e = preparar_escenario(escenario)
    red, tramos, bc = e["red"], e["tramos"], e["bc"]
    fuentes, destinos, candidatos = e["fuentes"], e["destinos"], e["candidatos"]
    sufijo = "" if escenario == "anillo" else f"_{escenario}"
    prefijo = "" if escenario == "anillo" else f"{escenario}_"

    rng = np.random.default_rng(SEED)
    tareas = []
    ordenes = []
    for peso in PESOS:
        dirigido = orden_por_betweenness(red, bc[f"bc_{peso}"], candidatos)
        tareas.append(delayed(_tarea)("dirigido", red, peso, fuentes, dirigido, 0, destinos))
        ordenes += [{"estrategia": "dirigido", "peso": peso, "paso": i + 1,
                     "tramo_id": red.tramo_ids[j]} for i, j in enumerate(dirigido[:K_MAX])]
        for rep in range(REPETICIONES):
            tareas.append(delayed(_tarea)("azar", red, peso, fuentes,
                                          rng.permutation(candidatos)[:K_MAX], rep, destinos))
            tareas.append(delayed(_tarea)("arterias", red, peso, fuentes,
                                          rng.permutation(e["arteriales"])[:K_MAX], rep,
                                          destinos))

    individuales = []
    for peso in PESOS:
        dirigido = orden_por_betweenness(red, bc[f"bc_{peso}"], candidatos)
        top = dirigido[:N_INDIVIDUAL]
        resto = np.setdiff1d(candidatos, top)
        azar = rng.choice(resto, size=N_INDIVIDUAL, replace=False)
        for bloque in np.array_split(np.concatenate([top, azar]), 16):
            individuales.append(delayed(_tarea_individual)(red, bloque, peso, fuentes,
                                                           destinos))

    t0 = time.perf_counter()
    resultados = Parallel(n_jobs=brandes.n_procesos(), verbose=0)(tareas + individuales)
    curvas, impactos = [], []
    for r in resultados[:len(tareas)]:
        curvas += r
    for r in resultados[len(tareas):]:
        impactos += r
    # El adaptativo va aparte y en serie: cada paso ya reparte su betweenness entre
    # procesos, y anidarlo dentro de joblib lo dejaría en un solo núcleo.
    for peso in PESOS:
        filas, orden = curva_adaptativa(red, tramos, peso, fuentes, destinos=destinos,
                                        candidatos=candidatos)
        curvas += [{"estrategia": "adaptativo", "peso": peso, "rep": 0, **f} for f in filas]
        ordenes += [{"estrategia": "adaptativo", "peso": peso, "paso": i + 1, "tramo_id": t}
                    for i, t in enumerate(orden)]
    segundos = round(time.perf_counter() - t0, 1)
    curvas = pd.DataFrame(curvas)
    ordenes = pd.DataFrame(ordenes)
    impactos = pd.DataFrame(impactos)
    impactos["bc"] = [float(bc.loc[t, f"bc_{p}"]) for t, p in
                      zip(impactos["tramo_id"], impactos["peso"], strict=True)]

    def emitir(clave: str, valor: float, unidad: str, estimador: str) -> None:
        canon.emit(clave, float(valor), variant=VARIANTE, unit=unidad, estimator=estimador,
                   inputs=e["insumos"], script=__file__)

    alcance = ("área A con anillo de amortiguamiento; orígenes, destinos y tramos "
               "candidatos dentro del área A" if escenario == "anillo"
               else "grafo del Hito 1 recortado al área A")
    est = (f"eficiencia global relativa, {len(fuentes)} orígenes de la SCC gigante "
           f"(seed={SEED}), red vehicular sin busway, {alcance}")
    meta: dict = {"escenario": escenario, "fuentes": len(fuentes), "destinos": len(destinos),
                  "candidatos": len(candidatos), "k_max": K_MAX,
                  "repeticiones": REPETICIONES, "k_adaptativo": K_ADAPTATIVO, "seed": SEED,
                  "segundos": segundos, "resumen": {}}
    for peso in PESOS:
        c = curvas[curvas["peso"] == peso]
        resumen = {}
        for estrategia in ("dirigido", "adaptativo", "azar", "arterias"):
            for k in (10, K_MAX):
                fila = c[(c["estrategia"] == estrategia) & (c["k"] == k)]
                resumen[f"{estrategia}_k{k}"] = float(fila["eficiencia_rel"].mean())
                emitir(f"corredores.vuln.{prefijo}eficiencia_{estrategia}_k{k}_{peso}",
                       resumen[f"{estrategia}_k{k}"], "% de la eficiencia de la red intacta",
                       est + (f", media de {REPETICIONES} órdenes"
                              if estrategia in ("azar", "arterias") else ""))
        dir_c = c[c["estrategia"] == "dirigido"].set_index("k")
        resumen["sin_camino_dirigido"] = float(dir_c.loc[K_MAX, "pct_sin_camino"])
        resumen["aumento_dirigido"] = float(dir_c.loc[K_MAX, "aumento_pct"])
        resumen["scc_k0"] = float(dir_c.loc[0, "scc_gigante_pct"])
        resumen["scc_k1"] = float(dir_c.loc[1, "scc_gigante_pct"])
        resumen["primero"] = ordenes[(ordenes["estrategia"] == "dirigido")
                                     & (ordenes["peso"] == peso)
                                     & (ordenes["paso"] == 1)]["tramo_id"].iloc[0]
        resumen["primero_nombre"] = str(tramos.set_index("tramo_id").loc[
            resumen["primero"], "name"])
        resumen["primero_largo_m"] = float(tramos.set_index("tramo_id").loc[
            resumen["primero"], "largo_m"])
        emitir(f"corredores.conteo.{prefijo}largo_primero_dirigido_{peso}",
               resumen["primero_largo_m"], "metros",
               f"largo del primer tramo que cierra el ataque dirigido, {alcance}")
        emitir(f"corredores.vuln.{prefijo}sin_camino_dirigido_k{K_MAX}_{peso}",
               resumen["sin_camino_dirigido"], "% de pares O-D que pierden el camino", est)
        emitir(f"corredores.vuln.{prefijo}aumento_dirigido_k{K_MAX}_{peso}",
               resumen["aumento_dirigido"],
               "% de aumento medio entre pares que siguen conectados", est)
        for k in (0, 1):
            emitir(f"corredores.vuln.{prefijo}scc_dirigido_k{k}_{peso}", resumen[f"scc_k{k}"],
                   "% de los destinos en la SCC gigante",
                   f"tras {k} cierre(s) del ataque dirigido, {alcance}")

        imp = impactos[impactos["peso"] == peso]
        rho = float(spearmanr(imp["bc"], imp["perdida_eficiencia_pp"]).statistic)
        resumen["rho_bc_impacto"] = rho
        emitir(f"corredores.corr.{prefijo}bc_vs_impacto_individual_{peso}", rho,
               "rho de Spearman", f"top-{N_INDIVIDUAL} por betweenness + {N_INDIVIDUAL} al "
               f"azar, retiro de un tramo, pérdida de eficiencia, {alcance}")
        meta["resumen"][peso] = resumen

    candidatos_t = tramos.iloc[candidatos]
    son_puente = puentes(tramos) & set(candidatos_t["tramo_id"])
    meta["puentes"] = len(son_puente)
    emitir(f"corredores.conteo.{prefijo}puentes", len(son_puente), "tramos",
           f"nx.bridges sobre el grafo simple no dirigido, sin paralelas, {alcance}")
    emitir(f"corredores.conteo.{prefijo}fuentes_od", len(fuentes), "orígenes",
           f"muestreados de la SCC gigante para la eficiencia, {alcance}")
    for peso in PESOS:
        top = set(bc.loc[bc.index.isin(candidatos_t["tramo_id"]), f"bc_{peso}"]
                  .nlargest(TOP).index)
        pct = 100 * len(top & son_puente) / TOP
        meta["resumen"][peso]["pct_puentes_top"] = pct
        emitir(f"corredores.pct.{prefijo}puentes_en_top_{peso}", pct, f"% del top-{TOP}",
               f"tramos del top por betweenness que son puente, {alcance}")

    curvas.to_parquet(OUT / f"vulnerabilidad{sufijo}_curvas.parquet", index=False)
    ordenes.to_parquet(OUT / f"vulnerabilidad{sufijo}_orden.parquet", index=False)
    impactos.to_parquet(OUT / f"vulnerabilidad{sufijo}_individual.parquet", index=False)
    (OUT / f"vulnerabilidad{sufijo}.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for peso in PESOS:
        r = meta["resumen"][peso]
        ef = {s: r[f"{s}_k{K_MAX}"] for s in ("dirigido", "adaptativo", "azar", "arterias")}
        print(f"  [{escenario}] {peso}: E tras {K_MAX} retiros → "
              + " · ".join(f"{s} {v:.1f} %" for s, v in ef.items())
              + f" · ρ(bc, impacto)={r['rho_bc_impacto']:.2f}"
              + f" · SCC {r['scc_k0']:.1f} → {r['scc_k1']:.1f} % con el 1.er cierre")
    print(f"  → {OUT}/vulnerabilidad{sufijo}_*  ({segundos} s)")


if __name__ == "__main__":
    import sys

    main(sys.argv[1] if len(sys.argv) > 1 else "anillo")
