"""Tests del efecto de borde de `corredores-criticos` (Hito 2, análisis C)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

pytest.importorskip("osmnx")

_MOD = Path(__file__).resolve().parents[1] / "experiments/corredores-criticos/borde.py"
_spec = importlib.util.spec_from_file_location("corredores_borde", _MOD)
borde = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(borde)


def test_distancia_al_limite_con_signo():
    cuadrado = box(0, 0, 100, 100)
    xy = np.array([[50.0, 50.0], [10.0, 50.0], [150.0, 50.0]])
    d = borde.distancia_al_limite(xy, cuadrado)
    assert d.tolist() == pytest.approx([50.0, 10.0, -50.0])


def test_ampliar_crece_el_area_en_metros():
    from shapely.geometry import Point
    # un punto en Lima, en grados, crecido 1000 m → ~π km²
    lima = Point(-77.03, -12.06)
    pol = borde.ampliar(lima, 1000)
    assert borde.a_metrico(pol).area == pytest.approx(np.pi * 1e6, rel=0.01)


def test_comparar_y_solape():
    o = pd.Series({"a": 3.0, "b": 2.0, "c": 1.0, "d": 0.0})
    a = pd.Series({"a": 30.0, "b": 10.0, "c": 20.0, "x": 99.0})
    r = borde.comparar(o, a, top=2)
    assert r["n_comunes"] == 3
    assert r["solape_top"] == 0.5  # {a,b} vs {a,c}
    assert r["spearman"] == pytest.approx(0.5)


def test_sesgo_por_banda_signo():
    """La unidad cercana al límite sube de percentil con el anillo → cambio positivo."""
    o = pd.Series({"cerca": 1.0, "medio": 2.0, "lejos": 3.0})
    a = pd.Series({"cerca": 3.0, "medio": 2.0, "lejos": 1.0})
    d = pd.Series({"cerca": 100.0, "medio": 800.0, "lejos": 3000.0})
    t = borde.sesgo_por_banda(o, a, d, bandas=(0, 500, 2000, np.inf)).set_index("banda")
    assert t["cambio_medio"].iloc[0] > 0  # [0, 500)
    assert t["cambio_medio"].iloc[-1] < 0  # [2000, inf)


def test_emparejar_tramos_descarta_paralelas_y_largos_distintos():
    o = pd.DataFrame({"tramo_id": ["1-2-0", "2-3-0", "2-3-1", "3-4-0"],
                      "u": [1, 2, 2, 3], "v": [2, 3, 3, 4],
                      "largo_m": [10.0, 5.0, 6.0, 7.0]})
    a = pd.DataFrame({"tramo_id": ["1-2-0", "2-3-0", "3-4-0"], "u": [1, 2, 3],
                      "v": [2, 3, 4], "largo_m": [10.4, 5.0, 9.0]})
    m = borde.emparejar_tramos(o, a)
    assert m["tramo_id"].tolist() == ["1-2-0"]  # 2–3 tiene paralela, 3–4 cambió de largo
