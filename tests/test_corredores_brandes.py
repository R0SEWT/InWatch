"""El Brandes de una pasada da las mismas cifras que networkx (Hito 2 del TP).

Si estos tests fallan, las comparaciones del Hito 2 contra la betweenness del Hito 1
dejarían de ser manzanas con manzanas.
"""

from __future__ import annotations

import importlib.util
import random
from pathlib import Path

import networkx as nx
import pytest

_MOD = Path(__file__).resolve().parents[1] / "experiments/corredores-criticos/brandes.py"
_spec = importlib.util.spec_from_file_location("corredores_brandes", _MOD)
brandes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(brandes)


def _aleatorio(n: int = 60, p: float = 0.08, seed: int = 3) -> nx.DiGraph:
    """Digrafo con pesos enteros pequeños, para que haya empates de caminos mínimos."""
    rng = random.Random(seed)
    D = nx.gnp_random_graph(n, p, seed=seed, directed=True)
    for u, v in D.edges():
        D[u][v]["w"] = float(rng.randint(1, 4))
    return D


@pytest.mark.parametrize("procesos", [1, 3])
def test_exacta_igual_a_networkx(procesos):
    D = _aleatorio()
    nodos, arcos = brandes.betweenness(D, peso="w", procesos=procesos)
    ref_n = nx.betweenness_centrality(D, weight="w", normalized=True)
    ref_a = nx.edge_betweenness_centrality(D, weight="w", normalized=True)
    assert nodos.to_dict() == pytest.approx(ref_n, abs=1e-12)
    assert arcos.to_dict() == pytest.approx(ref_a, abs=1e-12)


def test_muestreada_usa_las_mismas_fuentes_que_networkx():
    D = _aleatorio(n=120, p=0.04)
    nodos, arcos = brandes.betweenness(D, peso="w", k=30, seed=7, procesos=1)
    ref_n = nx.betweenness_centrality(D, k=30, seed=7, weight="w", normalized=True)
    ref_a = nx.edge_betweenness_centrality(D, k=30, seed=7, weight="w", normalized=True)
    assert nodos.to_dict() == pytest.approx(ref_n, abs=1e-12)
    assert arcos.to_dict() == pytest.approx(ref_a, abs=1e-12)


def test_paralelo_reparte_sin_perder_fuentes():
    """Con más de 64 fuentes entra joblib: el resultado no puede cambiar."""
    D = _aleatorio(n=150, p=0.03, seed=11)
    uno = brandes.betweenness(D, peso="w", procesos=1)
    varios = brandes.betweenness(D, peso="w", procesos=4)
    assert uno[0].to_dict() == pytest.approx(varios[0].to_dict(), abs=1e-12)
    assert uno[1].to_dict() == pytest.approx(varios[1].to_dict(), abs=1e-12)


def test_cadena_a_mano():
    """1→2→3: el nodo 2 está en el único camino 1→3, de 6 pares ordenados posibles... de 2."""
    D = nx.DiGraph()
    D.add_edge(1, 2, w=1.0)
    D.add_edge(2, 3, w=1.0)
    nodos, arcos = brandes.betweenness(D, peso="w", procesos=1)
    # normalizada por (n−1)(n−2) = 2 pares que podrían pasar por un nodo intermedio
    assert nodos[2] == pytest.approx(0.5)
    assert nodos[1] == 0.0 and nodos[3] == 0.0
    # aristas: (1,2) lleva 1→2 y 1→3; normalizada por n(n−1) = 6
    assert arcos[(1, 2)] == pytest.approx(2 / 6)


def test_rechaza_multigrafo():
    with pytest.raises(ValueError, match="DiGraph simple"):
        brandes.betweenness(nx.MultiDiGraph([(1, 2)]), peso="w")


def test_demanda_uniforme_es_la_betweenness_de_siempre_en_arcos():
    """Con demanda 1, los arcos coinciden con networkx (misma normalización n(n−1))."""
    D = _aleatorio(n=50, p=0.1, seed=5)
    _, arcos = brandes.betweenness_demanda(D, peso="w", demanda=dict.fromkeys(D, 1.0),
                                           procesos=1)
    ref = nx.edge_betweenness_centrality(D, weight="w", normalized=True)
    assert arcos.to_dict() == pytest.approx(ref, abs=1e-12)


def test_demanda_a_mano_en_una_cadena():
    """1→2→3 y 3→2→1, demanda {1: 2, 2: 1, 3: 3}.

    Por el nodo 2 pasan los viajes 1→3 (2·3) y 3→1 (3·2) = 12, sobre un total de
    Σ_{s≠t} w_s w_t = 6² − (4 + 1 + 9) = 22.
    """
    D = nx.DiGraph()
    for u, v in ((1, 2), (2, 3), (2, 1), (3, 2)):
        D.add_edge(u, v, w=1.0)
    nodos, arcos = brandes.betweenness_demanda(D, peso="w", demanda={1: 2.0, 2: 1.0, 3: 3.0},
                                               procesos=1)
    assert nodos[2] == pytest.approx(12 / 22)
    assert nodos[1] == 0.0 and nodos[3] == 0.0
    # el arco 1→2 lleva 1→2 (2·1) y 1→3 (2·3) = 8
    assert arcos[(1, 2)] == pytest.approx(8 / 22)


def test_demanda_cero_no_genera_viajes():
    D = nx.DiGraph()
    D.add_edge(1, 2, w=1.0)
    D.add_edge(2, 3, w=1.0)
    with pytest.raises(ValueError, match="menos de dos nodos"):
        brandes.betweenness_demanda(D, peso="w", demanda={1: 5.0}, procesos=1)


def _tramos(filas):
    import pandas as pd
    return pd.DataFrame(filas, columns=["tramo_id", "u", "v", "largo_m"])


def test_a_tramos_respeta_el_sentido_de_las_paralelas():
    """Corta de un sentido (b→a) y larga de doble sentido: a→b solo puede ir por la larga."""
    import pandas as pd

    D = nx.DiGraph()
    D.add_edge("a", "b", length=270.0)  # solo la larga lleva a→b
    D.add_edge("b", "a", length=131.0)  # la corta gana en b→a
    tramos = _tramos([("a-b-0", "a", "b", 131.0), ("a-b-2", "a", "b", 270.0)])
    arcos = pd.Series({("a", "b"): 0.3, ("b", "a"): 0.5})
    t = brandes.a_tramos(arcos, tramos, D, peso="length").set_index("tramo_id")
    assert t.loc["a-b-2", "betweenness"] == pytest.approx(0.3)
    assert t.loc["a-b-0", "betweenness"] == pytest.approx(0.5)


def test_a_tramos_coincide_con_el_hito1_sin_paralelas_en_conflicto():
    """Sin paralelas de sentidos distintos, el criterio nuevo da lo mismo que el del Hito 1."""
    import pandas as pd

    mod = Path(__file__).resolve().parents[1] / "experiments/corredores-criticos/centralidad.py"
    spec = importlib.util.spec_from_file_location("corredores_centralidad_t", mod)
    centralidad = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(centralidad)
    D = nx.DiGraph()
    for u, v, w in (("a", "b", 2.0), ("b", "c", 1.0), ("c", "a", 3.0)):
        D.add_edge(u, v, length=w)
        D.add_edge(v, u, length=w)
    # Una paralela de doble sentido más larga entre a y b: no la usa ningún camino.
    tramos = _tramos([("a-b-0", "a", "b", 2.0), ("a-b-1", "a", "b", 5.0),
                      ("b-c-0", "b", "c", 1.0), ("a-c-0", "a", "c", 3.0)])
    _, arcos = brandes.betweenness(D, peso="length", procesos=1)
    nuevo = brandes.a_tramos(arcos, tramos, D, peso="length").set_index("tramo_id")
    viejo = centralidad.a_tramos(arcos, tramos, peso="length").set_index("tramo_id")
    pd.testing.assert_series_equal(nuevo["betweenness"].sort_index(),
                                   viejo["betweenness"].sort_index())


def test_a_tramos_rechaza_arcos_sin_tramo():
    import pandas as pd

    D = nx.DiGraph()
    D.add_edge("a", "b", length=1.0)
    with pytest.raises(ValueError, match="sin tramo"):
        brandes.a_tramos(pd.Series({("a", "b"): 1.0}), _tramos([("a-c-0", "a", "c", 1.0)]),
                         D, peso="length")


def test_a_tramos_rechaza_paralelas_del_mismo_peso():
    """Con dos paralelas de igual peso, el peso no dice cuál recorre el arco."""
    import pandas as pd

    D = nx.DiGraph()
    D.add_edge("a", "b", length=5.0)
    tramos = _tramos([("a-b-0", "a", "b", 5.0), ("a-b-1", "a", "b", 5.0)])
    with pytest.raises(ValueError, match="mismo peso"):
        brandes.a_tramos(pd.Series({("a", "b"): 1.0}), tramos, D, peso="length")
