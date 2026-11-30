"""Tests del Hito 2: sensibilidad al busway (A) y demanda por población (D)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
import pytest

pytest.importorskip("osmnx")

_DIR = Path(__file__).resolve().parents[1] / "experiments/corredores-criticos"


def _cargar(nombre: str):
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", _DIR / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sens = _cargar("sensibilidad")
dem = _cargar("demanda")


# ─── A: busway ────────────────────────────────────────────────────────────────
def test_es_busway_usa_el_primer_elemento_como_arterias():
    assert sens.es_busway("busway")
    assert sens.es_busway(["busway", "primary"])
    assert not sens.es_busway(["primary", "busway"])
    assert not sens.es_busway(None)


def test_sin_busway_quita_aristas_y_conserva_nodos():
    G = nx.MultiDiGraph()
    G.add_edge(1, 2, key=0, highway="busway")
    G.add_edge(2, 3, key=0, highway="primary")
    H, n = sens.sin_busway(G)
    assert n == 1
    assert set(H.nodes) == {1, 2, 3}
    assert list(H.edges(keys=True)) == [(2, 3, 0)]
    assert G.number_of_edges() == 2  # el original no se toca


def test_comparar_mismas_unidades():
    antes = pd.Series({"a": 3.0, "b": 2.0, "c": 1.0, "bus": 9.0})
    despues = pd.Series({"a": 3.0, "b": 1.0, "c": 2.0})
    r = sens.comparar(antes, despues, top=1)
    assert r["n_comunes"] == 3  # el busway no está después y no cuenta
    assert r["solape_top"] == 1.0
    assert r["spearman"] == pytest.approx(0.5)


def test_absorcion_ordena_por_ganancia():
    antes = pd.Series({"a": 0.1, "b": 0.5})
    despues = pd.Series({"a": 0.9, "b": 0.6, "c": 0.2})
    attrs = pd.DataFrame({"tramo_id": ["a", "b", "c"], "name": ["A", "B", "C"],
                          "highway": ["primary"] * 3})
    t = sens.absorcion(antes, despues, attrs, n=2)
    assert t["tramo_id"].tolist() == ["a", "c"]
    assert t["ganancia"].tolist() == pytest.approx([0.8, 0.2])


# ─── D: demanda ───────────────────────────────────────────────────────────────
def test_asignar_poblacion_al_nodo_mas_cercano_y_descarta_lejanos():
    """Tres píxeles en Lima: dos junto a un nodo, uno a varios km de todo."""
    from pyproj import Transformer

    a_m = Transformer.from_crs("EPSG:4326", "EPSG:32718", always_xy=True)
    lon0, lat0, dx, dy = -77.05, -12.05, 0.001, 0.001
    valores = np.zeros((1, 40))
    valores[0, 0] = 10.0
    valores[0, 1] = 5.0
    valores[0, 39] = 7.0  # ~4 km al este
    x, y = a_m.transform(lon0 + 0.5 * dx, lat0 - 0.5 * dy)
    nodos_xy = np.array([[x, y]])
    demanda, asignada, descartada = dem.asignar_poblacion(valores, lon0, lat0, dx, dy,
                                                          nodos_xy, ["n1"], radio_m=300)
    assert demanda == {"n1": pytest.approx(15.0)}
    assert asignada == pytest.approx(15.0)
    assert descartada == pytest.approx(7.0)


def test_comparar_demanda():
    u = pd.Series({"a": 1.0, "b": 2.0, "c": 3.0})
    d = pd.Series({"a": 1.0, "b": 3.0, "c": 2.0})
    r = dem.comparar(u, d, top=1)
    assert r["solape_top"] == 0.0
    assert r["n"] == 3
