"""Tests de la vulnerabilidad de `corredores-criticos` (Hito 2, análisis B).

Sobre grafos de pocos nodos, donde la eficiencia y los puentes se calculan a mano.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
import pytest

_MOD = Path(__file__).resolve().parents[1] / "experiments/corredores-criticos/vulnerabilidad.py"
_spec = importlib.util.spec_from_file_location("corredores_vulnerabilidad", _MOD)
vuln = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vuln)


def _red(aristas, *, doble=True):
    """(u, v, largo) → MultiDiGraph (doble sentido salvo doble=False) y tabla de tramos."""
    G = nx.MultiDiGraph()
    filas = []
    for i, (u, v, largo) in enumerate(aristas):
        G.add_edge(u, v, key=0, length=largo, travel_time=largo / 10)
        if doble:
            G.add_edge(v, u, key=0, length=largo, travel_time=largo / 10)
        a, b = sorted((u, v), key=str)
        filas.append({"tramo_id": f"{a}-{b}-{i}", "u": a, "v": b, "largo_m": largo,
                      "travel_time": largo / 10})
    return G, pd.DataFrame(filas)


def test_red_asigna_cada_arco_a_su_tramo():
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0)])
    red = vuln.Red(G, t)
    assert red.n_tramos == 2
    assert sorted(np.bincount(red.tramo).tolist()) == [2, 2]  # dos arcos por tramo


def test_paralelas_se_reparten_por_largo():
    """Dos calles entre 1 y 2, de largo distinto: cada una conserva sus dos arcos."""
    G = nx.MultiDiGraph()
    for k, largo in ((0, 1.0), (1, 5.0)):
        G.add_edge(1, 2, key=k, length=largo, travel_time=largo)
        G.add_edge(2, 1, key=k, length=largo, travel_time=largo)
    t = pd.DataFrame([{"tramo_id": "1-2-0", "u": 1, "v": 2, "largo_m": 1.0},
                      {"tramo_id": "1-2-1", "u": 1, "v": 2, "largo_m": 5.0}])
    red = vuln.Red(G, t)
    assert np.bincount(red.tramo).tolist() == [2, 2]
    # retirar la corta deja el par conectado por la larga
    retirados = np.array([True, False])
    M = red.matriz(retirados, "length").toarray()
    assert M[0, 1] == 5.0 and M[1, 0] == 5.0


def test_eficiencia_de_una_cadena_a_mano():
    """1–2–3 de doble sentido, largos 1: E = (1 + 1/2 + 1 + 1 + 1/2 + 1) / 6 = 5/6.

    Al retirar el tramo 2–3, solo quedan 1↔2: E = (1 + 1) / 6 = 1/3, o sea 40 % de la base.
    """
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0)])
    red = vuln.Red(G, t)
    fuentes = np.arange(3)
    base = vuln.distancias(red, np.zeros(2, dtype=bool), "length", fuentes)
    intacta = vuln.medir(red, np.zeros(2, dtype=bool), "length", fuentes, base)
    assert intacta["eficiencia_rel"] == pytest.approx(100.0)
    assert intacta["pct_sin_camino"] == 0.0
    retirados = np.array([False, True])
    m = vuln.medir(red, retirados, "length", fuentes, base)
    assert m["eficiencia_rel"] == pytest.approx(40.0)
    assert m["pct_sin_camino"] == pytest.approx(100 * 4 / 6)  # 1→3, 3→1, 2→3, 3→2
    assert m["scc_gigante_pct"] == pytest.approx(100 * 2 / 3)


def test_desvio_sube_el_tiempo_sin_cortar_pares():
    """Un triángulo con un lado corto: al cerrarlo, el par usa el desvío de largo 2."""
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0), (1, 3, 1.0)])
    red = vuln.Red(G, t)
    fuentes = np.arange(3)
    base = vuln.distancias(red, np.zeros(3, dtype=bool), "length", fuentes)
    retirados = np.array([False, False, True])  # cierra 1–3
    m = vuln.medir(red, retirados, "length", fuentes, base)
    assert m["pct_sin_camino"] == 0.0
    assert m["aumento_pct"] == pytest.approx(100 * (8 / 6 - 1))  # 1↔3 pasa de 1 a 2


def test_curva_parte_en_100_y_es_monotona_al_retirar():
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0), (3, 4, 1.0), (4, 1, 1.0), (1, 3, 1.5)])
    red = vuln.Red(G, t)
    fuentes = np.arange(4)
    filas = vuln.curva(red, np.arange(5), "length", fuentes, k_max=5)
    e = [f["eficiencia_rel"] for f in filas]
    assert e[0] == pytest.approx(100.0)
    assert all(a >= b - 1e-9 for a, b in zip(e, e[1:], strict=False))
    assert e[-1] == pytest.approx(0.0)


def test_orden_por_betweenness_desempata_por_id():
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0), (3, 4, 1.0)])
    red = vuln.Red(G, t)
    bc = pd.Series({t.tramo_id[0]: 0.5, t.tramo_id[1]: 0.9, t.tramo_id[2]: 0.5})
    orden = vuln.orden_por_betweenness(red, bc)
    assert [red.tramo_ids[i] for i in orden] == [t.tramo_id[1], t.tramo_id[0], t.tramo_id[2]]


def test_puentes_excluye_pares_con_paralela():
    """En 1–2–3 con 2–3 duplicada, solo 1–2 es puente."""
    t = pd.DataFrame([{"tramo_id": "a", "u": 1, "v": 2}, {"tramo_id": "b", "u": 2, "v": 3},
                      {"tramo_id": "c", "u": 2, "v": 3}])
    assert vuln.puentes(t) == {"a"}


def test_medir_con_destinos_solo_cuenta_esos_pares():
    """Cadena 1–2–3 con destinos {1, 2}: al cortar 2–3 no se pierde ningún par contado."""
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0)])
    red = vuln.Red(G, t)
    fuentes = np.array([0, 1])
    destinos = np.array([0, 1])
    base = vuln.distancias(red, np.zeros(2, dtype=bool), "length", fuentes, destinos)
    m = vuln.medir(red, np.array([False, True]), "length", fuentes, base, destinos)
    assert m["eficiencia_rel"] == pytest.approx(100.0)
    assert m["pct_sin_camino"] == 0.0
    assert m["scc_gigante_pct"] == pytest.approx(100.0)  # 1 y 2 siguen juntos


def test_desvio_por_fuera_del_area_salva_el_par():
    """El par 1→3 tiene un desvío por el nodo 9, que no es destino (el 'anillo')."""
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0), (1, 9, 2.0), (9, 3, 2.0)])
    red = vuln.Red(G, t)
    idx = {n: i for i, n in enumerate(red.nodos)}
    fuentes = np.array([idx[1], idx[2], idx[3]])
    destinos = np.array([idx[1], idx[2], idx[3]])
    base = vuln.distancias(red, np.zeros(red.n_tramos, dtype=bool), "length", fuentes,
                           destinos)
    corte = np.array([t_id == t.tramo_id[1] for t_id in red.tramo_ids])  # cierra 2–3
    m = vuln.medir(red, corte, "length", fuentes, base, destinos)
    assert m["pct_sin_camino"] == 0.0  # 2→3 y 3→2 se desvían por 1 y 9
    assert m["aumento_pct"] > 0


def test_orden_por_betweenness_respeta_candidatos():
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0), (3, 4, 1.0)])
    red = vuln.Red(G, t)
    bc = pd.Series({t.tramo_id[0]: 0.1, t.tramo_id[1]: 0.9, t.tramo_id[2]: 0.5})
    orden = vuln.orden_por_betweenness(red, bc, candidatos=np.array([0, 2]))
    assert [red.tramo_ids[i] for i in orden] == [t.tramo_id[2], t.tramo_id[0]]


def test_adaptativo_solo_cierra_candidatos():
    G, t = _red([(1, 2, 1.0), (2, 3, 1.0), (3, 4, 1.0), (4, 1, 1.0)])
    red = vuln.Red(G, t)
    fuentes = np.arange(red.n)
    _, orden = vuln.curva_adaptativa(red, t, "length", fuentes, k_max=2, k_bc=None,
                                     procesos=1, candidatos=np.array([1, 3]))
    assert set(orden) == {t.tramo_id[1], t.tramo_id[3]}
