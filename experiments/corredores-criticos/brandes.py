"""Betweenness de nodos y de arcos en UNA pasada de Brandes, repartida entre procesos.

``centralidad.py`` llama dos veces a networkx (``betweenness_centrality`` y
``edge_betweenness_centrality``), y cada llamada recorre todos los caminos mínimos. Las
dos acumulaciones salen del mismo Dijkstra por fuente, así que aquí se hacen juntas. Las
fuentes se reparten entre procesos, porque cada una aporta una suma independiente.

El Hito 2 recalcula la betweenness varias veces: sin el busway, sobre el grafo ampliado
con el anillo y en el ataque adaptativo. Por eso hace falta que cada cálculo cueste
minutos y no horas.

**Mismas cifras que networkx.** El Dijkstra y el reescalado son los de networkx (se
importan sus funciones internas). La acumulación es propia, porque junta en un solo
recorrido la de nodos y la de arcos, y admite pesos por par; sigue las mismas fórmulas que
las de networkx. ``k`` toma las mismas fuentes que networkx con la misma semilla.
``tests/test_corredores_brandes.py`` compara contra networkx, exacta y muestreada.
"""

from __future__ import annotations

import os
import random
from collections.abc import Hashable, Mapping, Sequence

import networkx as nx
import pandas as pd
from joblib import Parallel, delayed
from networkx.algorithms.centrality.betweenness import (
    _rescale,
    _single_source_dijkstra_path_basic,
)

SEED = 42
# Cómo se adjudica la betweenness de arcos a tramos. Las cachés la guardan, para que un
# cambio de criterio las invalide aunque el grafo sea el mismo.
ADJUDICACION = "por-sentido-1"
COLUMNA_DE_PESO = {"length": "largo_m", "travel_time": "travel_time"}


def fuentes_muestreadas(D: nx.DiGraph, k: int | None, seed: int = SEED) -> list[Hashable]:
    """Las mismas ``k`` fuentes que elegiría networkx con ``seed``; todas si ``k`` es None."""
    if k is None or k >= len(D):
        return list(D.nodes())
    return random.Random(seed).sample(list(D.nodes()), k)


def _acumular(D: nx.DiGraph, fuentes: Sequence[Hashable], peso: str,
              demanda: Mapping[Hashable, float] | None = None) -> tuple[dict, dict]:
    """Dependencias crudas (sin reescalar) de nodos y arcos para un bloque de fuentes.

    Con ``demanda``, el par (s, t) pesa ``demanda[s] · demanda[t]`` en vez de 1: es la
    acumulación de Brandes con pesos en los destinos, multiplicada por el peso del origen.
    """
    nodos: dict = {}
    arcos: dict = {}
    for s in fuentes:
        ws = 1.0 if demanda is None else float(demanda.get(s, 0.0))
        if ws == 0.0:
            continue
        S, P, sigma, _ = _single_source_dijkstra_path_basic(D, s, peso)
        delta = dict.fromkeys(S, 0.0)
        while S:
            w = S.pop()
            pw = 1.0 if demanda is None else float(demanda.get(w, 0.0))
            coef = (pw + delta[w]) / sigma[w]
            for v in P[w]:
                c = sigma[v] * coef
                arcos[(v, w)] = arcos.get((v, w), 0.0) + ws * c
                delta[v] += c
            if w != s:
                nodos[w] = nodos.get(w, 0.0) + ws * delta[w]
    return nodos, arcos


def _bloques(seq: Sequence, n: int) -> list[list]:
    n = max(1, min(n, len(seq)))
    return [list(seq[i::n]) for i in range(n)]


def n_procesos() -> int:
    """Núcleos disponibles menos uno; ``INWATCH_PROCESOS`` lo fija a mano."""
    pedido = os.environ.get("INWATCH_PROCESOS")
    if pedido:
        return max(1, int(pedido))
    return max(1, (os.cpu_count() or 2) - 1)


def betweenness(
    D: nx.DiGraph,
    *,
    peso: str,
    k: int | None = None,
    seed: int = SEED,
    fuentes: Sequence[Hashable] | None = None,
    procesos: int | None = None,
) -> tuple[pd.Series, pd.Series]:
    """Betweenness normalizada de nodos y de arcos de un grafo dirigido.

    ``k=None`` es exacta. ``fuentes`` reemplaza al muestreo cuando se quiere elegir las
    fuentes a mano (p. ej. solo dentro de una región); se reescala como un muestreo de
    ``len(fuentes)``.
    """
    if not D.is_directed() or D.is_multigraph():
        raise ValueError("se espera un nx.DiGraph simple: colapsa antes las paralelas")
    elegidas = list(fuentes) if fuentes is not None else fuentes_muestreadas(D, k, seed)
    exacta = fuentes is None and (k is None or k >= len(D))
    procesos = procesos or n_procesos()

    if procesos == 1 or len(elegidas) < 64:
        partes = [_acumular(D, elegidas, peso)]
    else:
        partes = Parallel(n_jobs=procesos)(
            delayed(_acumular)(D, bloque, peso) for bloque in _bloques(elegidas, procesos)
        )

    nodos = dict.fromkeys(D.nodes(), 0.0)
    arcos = dict.fromkeys(D.edges(), 0.0)
    for parcial_n, parcial_a in partes:
        for v, x in parcial_n.items():
            nodos[v] += x
        for e, x in parcial_a.items():
            arcos[e] += x

    muestra = None if exacta else elegidas
    nodos = _rescale(nodos, len(D), normalized=True, directed=True, endpoints=False,
                     sampled_nodes=muestra)
    arcos = _rescale(arcos, len(D), normalized=True, directed=True, sampled_nodes=muestra)
    return pd.Series(nodos, dtype=float), pd.Series(arcos, dtype=float)


def betweenness_demanda(
    D: nx.DiGraph,
    *,
    peso: str,
    demanda: Mapping[Hashable, float],
    procesos: int | None = None,
) -> tuple[pd.Series, pd.Series]:
    """Betweenness con pares ponderados por demanda, exacta sobre los orígenes con demanda.

    El par (s, t) aporta ``demanda[s] · demanda[t]`` en lugar de 1, y el resultado se
    normaliza por la suma de esos pesos sobre todos los pares s ≠ t. Se lee como la
    fracción de los **viajes** (no de los pares) que pasa por cada nodo o arco, si cada
    persona intercambiara un viaje con cada otra por el camino mínimo. Con demanda 1 en
    todos los nodos es la betweenness normalizada de siempre, salvo la escala de nodos.
    """
    if not D.is_directed() or D.is_multigraph():
        raise ValueError("se espera un nx.DiGraph simple: colapsa antes las paralelas")
    origenes = [n for n in D.nodes() if float(demanda.get(n, 0.0)) > 0.0]
    procesos = procesos or n_procesos()
    if procesos == 1 or len(origenes) < 64:
        partes = [_acumular(D, origenes, peso, demanda)]
    else:
        partes = Parallel(n_jobs=procesos)(
            delayed(_acumular)(D, bloque, peso, demanda)
            for bloque in _bloques(origenes, procesos)
        )
    nodos = dict.fromkeys(D.nodes(), 0.0)
    arcos = dict.fromkeys(D.edges(), 0.0)
    for parcial_n, parcial_a in partes:
        for v, x in parcial_n.items():
            nodos[v] += x
        for e, x in parcial_a.items():
            arcos[e] += x
    w = pd.Series({n: float(demanda.get(n, 0.0)) for n in D.nodes()})
    total = float(w.sum() ** 2 - (w**2).sum())  # Σ_{s≠t} w_s·w_t
    if total <= 0:
        raise ValueError("la demanda tiene menos de dos nodos con peso positivo")
    return (pd.Series(nodos, dtype=float) / total, pd.Series(arcos, dtype=float) / total)


def _par(u, v) -> tuple:
    return tuple(sorted((u, v), key=str))


def a_tramos(arcos: pd.Series, tramos: pd.DataFrame, D: nx.DiGraph, *, peso: str
             ) -> pd.DataFrame:
    """Suma la betweenness de cada arco en el tramo que ese arco recorre.

    ``centralidad.a_tramos`` (Hito 1) junta los dos sentidos de un par de intersecciones y
    se los da a la paralela de menor peso. Eso falla cuando dos paralelas llevan sentidos
    distintos: si entre a y b hay un tramo corto de un solo sentido (b→a) y otro largo de
    doble sentido, el flujo a→b solo puede ir por el largo, pero quedaba en el corto.

    Aquí cada arco (x, y) va al tramo del par {x, y} cuyo peso coincide con el del arco en
    ``D``. ``a_digrafo`` se queda, en cada sentido, con la paralela de menor peso, que es la
    que usan los caminos mínimos en ese sentido, y su peso es el del arco. Si dos paralelas
    pesan exactamente lo mismo, el peso no dice cuál recorre el arco (una podría ser de un
    solo sentido en contra), así que se lanza un error en lugar de elegir una. En los grafos
    del TP no hay empates.
    """
    columna = COLUMNA_DE_PESO.get(peso)
    if columna is None or columna not in tramos:
        raise ValueError(f"la tabla de tramos no trae el peso de '{peso}'")
    filas = [(x, y, float(valor), float(D[x][y][peso])) for (x, y), valor in arcos.items()]
    a = pd.DataFrame(filas, columns=["x", "y", "valor", "peso_arco"])
    a["arco"] = range(len(a))
    a["_par"] = [_par(x, y) for x, y in zip(a["x"], a["y"], strict=True)]
    t = tramos[["tramo_id", "u", "v", columna]].copy()
    t["_par"] = [_par(u, v) for u, v in zip(t["u"], t["v"], strict=True)]
    m = a.merge(t[["_par", "tramo_id", columna]], on="_par", how="left")
    if m["tramo_id"].isna().any():
        faltan = m.loc[m["tramo_id"].isna(), "_par"].head(3).tolist()
        raise ValueError(f"hay arcos sin tramo, p. ej. {faltan}")
    m["dif"] = (m[columna].astype(float) - m["peso_arco"]).abs()
    orden = m.sort_values(["arco", "dif", "tramo_id"])
    rango = orden.groupby("arco").cumcount()
    mejor = orden.loc[rango == 0].set_index("arco")["dif"]
    segundo = orden.loc[rango == 1].set_index("arco")["dif"]
    empate = segundo[(segundo - mejor.reindex(segundo.index)).abs() <= 1e-9]
    if len(empate):
        ejemplo = orden.loc[orden["arco"] == empate.index[0], "tramo_id"].tolist()
        raise ValueError(f"{len(empate)} arcos con paralelas del mismo peso, p. ej. {ejemplo}: "
                         "el peso no dice cuál recorre el arco")
    elegidos = orden.drop_duplicates("arco")
    suma = elegidos.groupby("tramo_id")["valor"].sum()
    salida = tramos[["tramo_id"]].copy()
    salida["betweenness"] = salida["tramo_id"].map(suma).fillna(0.0).astype(float)
    return salida.reset_index(drop=True)
