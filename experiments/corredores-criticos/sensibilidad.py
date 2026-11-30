"""¿Los corredores se sostienen sin el busway del Metropolitano? (Hito 2, análisis A).

En el Hito 1 el grupo decidió mantener el busway en el grafo ``drive`` y declararlo como
limitación (``inwatch-92d.8``). OSM marca esas vías ``access=no``, así que un camino
mínimo que las use no está disponible para un auto particular. Ese tramo encabezaba el
ranking por tiempo de viaje. Este script hace el análisis de sensibilidad que quedó
prometido:

1. quita del grafo las aristas ``highway=busway``, con el mismo criterio de clase que
   ``arterias.py``;
2. recalcula la betweenness **exacta** por longitud y por tiempo, con el Brandes de una
   pasada, que reproduce la del Hito 1 con diferencias menores a 1e-12;
3. compara contra el Hito 1, sobre las mismas unidades: Spearman, solape del top-100 y
   la precisión@100 contra las arterias declaradas. La línea base es la betweenness del
   Hito 1 adjudicada a tramos por sentido (``brandes.a_tramos``); se cuenta cuántos
   tramos cambian respecto del parquet del Hito 1;
4. dice adónde se va el flujo potencial que cargaba el busway.

    uv run python experiments/corredores-criticos/sensibilidad.py
"""

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

import networkx as nx
import pandas as pd
from scipy.stats import spearmanr

SLUG = "corredores-criticos"
VARIANTE = "area_a_drive"
OUT = Path(__file__).resolve().parents[2] / "data" / "silver" / SLUG
GRAPHML = "area_a_drive.graphml"
PESOS = ("length", "travel_time")
TOP = 100
N_ABSORCION = 10
N_TOP_IMPACTO = 200
# Betweenness del Hito 1 recalculada con la adjudicación por sentido; borde.py la usa
# como línea base.
BASE_HITO1 = "hito1_por_sentido_tramos.parquet"


def _modulo(nombre: str):
    """Importa un script hermano por ruta, sin depender del cwd ni de sys.path."""
    ruta = Path(__file__).with_name(f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


arterias = _modulo("arterias")


def es_busway(highway) -> bool:
    """Mismo criterio que ``arterias.clase_osm``: listas al primer elemento."""
    return arterias.clase_osm(highway) == arterias.CLASE_BUSWAY


def sin_busway(G: nx.MultiDiGraph) -> tuple[nx.MultiDiGraph, int]:
    """Copia de ``G`` sin las aristas busway. Los nodos se quedan aunque queden aislados.

    Quedarse con todos los nodos mantiene el mismo universo de pares que en el Hito 1.
    Un nodo al que solo llegaba el busway pasa a ser inalcanzable, y eso es parte del
    efecto que se mide, no un error que haya que esconder.
    """
    H = G.copy()
    quitar = [(u, v, k) for u, v, k, d in H.edges(keys=True, data=True)
              if es_busway(d.get("highway"))]
    H.remove_edges_from(quitar)
    return H, len(quitar)


def comparar(antes: pd.Series, despues: pd.Series, *, top: int = TOP) -> dict[str, float]:
    """Spearman y solape del top entre dos rankings, sobre las unidades que comparten."""
    comunes = antes.index.intersection(despues.index)
    if len(comunes) < top:
        raise ValueError(f"solo {len(comunes)} unidades en común; top={top} no cabe")
    a, d = antes.loc[comunes], despues.loc[comunes]
    return {
        "spearman": float(spearmanr(a.to_numpy(), d.to_numpy()).statistic),
        "solape_top": len(set(a.nlargest(top).index) & set(d.nlargest(top).index)) / top,
        "n_comunes": int(len(comunes)),
    }


def absorcion(antes: pd.Series, despues: pd.Series, atributos: pd.DataFrame,
              *, n: int = N_ABSORCION) -> pd.DataFrame:
    """Los ``n`` tramos que más betweenness ganan al cerrar el busway, con nombre y tipo."""
    delta = (despues - antes.reindex(despues.index).fillna(0.0)).rename("ganancia")
    top = delta.nlargest(n).reset_index().rename(columns={"index": "tramo_id"})
    top = top.merge(atributos[["tramo_id", "name", "highway"]], on="tramo_id", how="left")
    top["antes"] = top["tramo_id"].map(antes)
    top["despues"] = top["tramo_id"].map(despues)
    return top[["tramo_id", "name", "highway", "antes", "despues", "ganancia"]]


# ─── ejecución ────────────────────────────────────────────────────────────────
def main() -> None:
    from inwatch import canon
    from inwatch.unidades import red_vial

    centralidad = _modulo("centralidad")
    brandes = _modulo("brandes")

    ruta = OUT / GRAPHML
    ruta_bc_t = OUT / "betweenness_tramos.parquet"
    ruta_bc_n = OUT / "betweenness_intersecciones.parquet"
    for r in (ruta, ruta_bc_t, ruta_bc_n):
        if not r.exists():
            raise FileNotFoundError(f"falta {r}: corre antes loader.py y centralidad.py")

    G, _ = red_vial.cargar(ruta)
    tramos = red_vial.tramos(G)
    bus = tramos["highway"].map(es_busway)
    tramos_sin = tramos.loc[~bus].reset_index(drop=True)

    H, n_quitadas = sin_busway(G)
    D = centralidad.a_digrafo(H)
    aislados = {str(n) for n in D.nodes if D.degree(n) == 0}

    bc_t_hito1 = pd.read_parquet(ruta_bc_t).set_index("tramo_id")
    bc_n = pd.read_parquet(ruta_bc_n).set_index("node_id")

    def emitir(clave: str, valor: float, unidad: str, estimador: str) -> None:
        canon.emit(clave, float(valor), variant=VARIANTE, unit=unidad, estimator=estimador,
                   inputs=[ruta, ruta_bc_t, ruta_bc_n], script=__file__)

    tabla_t = tramos_sin[["tramo_id"]].copy()
    tabla_n = pd.DataFrame({"node_id": [str(n) for n in D.nodes]})
    meta: dict = {"aristas_busway_quitadas": n_quitadas, "tramos_busway": int(bus.sum()),
                  "nodos_aislados": len(aislados), "segundos": {}, "comparacion": {},
                  "absorcion": {}, "precision": {}, "readjudicacion_hito1": {}}

    # Línea base: el Hito 1 con la betweenness adjudicada por sentido (brandes.a_tramos).
    # El parquet del Hito 1 usó centralidad.a_tramos, que en paralelas de sentidos distintos
    # le daba el flujo a la paralela equivocada. Se recalcula para que todo el Hito 2 use el
    # mismo criterio, y se cuenta cuántos tramos cambian y cuántos están en el top-200.
    D_hito1 = centralidad.a_digrafo(G)
    base = tramos[["tramo_id"]].copy()
    for peso in PESOS:
        _, arcos_h1 = brandes.betweenness(D_hito1, peso=peso)
        nuevo = brandes.a_tramos(arcos_h1, tramos, D_hito1, peso=peso).set_index(
            "tramo_id")["betweenness"]
        viejo = bc_t_hito1[f"bc_{peso}"].reindex(nuevo.index)
        cambian = set(nuevo.index[(nuevo - viejo).abs() > 1e-9])
        top200 = set(viejo.nlargest(N_TOP_IMPACTO).index) | set(
            nuevo.nlargest(N_TOP_IMPACTO).index)
        meta["readjudicacion_hito1"][peso] = {
            "tramos": len(cambian), "en_top200": len(cambian & top200),
            "max_dif": float((nuevo - viejo).abs().max())}
        emitir(f"corredores.conteo.readjudicados_hito1_{peso}", len(cambian), "tramos",
               "tramos del Hito 1 cuya betweenness cambia al adjudicarla por sentido")
        emitir(f"corredores.conteo.readjudicados_hito1_top200_{peso}",
               len(cambian & top200), "tramos", "de esos, los que están en el top-200 "
               "del Hito 1 con uno u otro criterio")
        base[f"bc_{peso}"] = base["tramo_id"].map(nuevo)
    base.to_parquet(OUT / BASE_HITO1, index=False)
    bc_t = base.set_index("tramo_id")

    for peso in PESOS:
        t0 = time.perf_counter()
        nodos, arcos = brandes.betweenness(D, peso=peso)
        meta["segundos"][peso] = round(time.perf_counter() - t0, 1)
        nodos.index = nodos.index.astype(str)
        por_tramo = brandes.a_tramos(arcos, tramos_sin, D, peso=peso).set_index("tramo_id")
        tabla_t[f"bc_{peso}"] = tabla_t["tramo_id"].map(por_tramo["betweenness"])
        tabla_n[f"bc_{peso}"] = tabla_n["node_id"].map(nodos)

        despues_t = por_tramo["betweenness"]
        despues_n = nodos.drop(index=list(aislados), errors="ignore")
        cmp_t = comparar(bc_t[f"bc_{peso}"], despues_t)
        cmp_n = comparar(bc_n[f"bc_{peso}"], despues_n)
        meta["comparacion"][peso] = {"tramos": cmp_t, "nodos": cmp_n}
        est = "betweenness exacta sin highway=busway vs Hito 1, mismas unidades"
        for unidad, cmp in (("tramos", cmp_t), ("nodos", cmp_n)):
            emitir(f"corredores.corr.sin_busway_spearman_{unidad}_{peso}", cmp["spearman"],
                   "rho de Spearman", est)
            emitir(f"corredores.corr.sin_busway_solape_top_{unidad}_{peso}",
                   cmp["solape_top"], f"fracción del top-{TOP} compartida", est)

        meta["absorcion"][peso] = absorcion(bc_t[f"bc_{peso}"], despues_t, tramos_sin
                                            ).to_dict(orient="records")

    # ¿El hallazgo principal del Hito 1 (4 de cada 5 críticos no declarados) se sostiene?
    unida = arterias.unir(tramos_sin, tabla_t)
    for peso in PESOS:
        p = arterias.precision_en_k(unida, peso=peso, k=TOP)
        meta["precision"][peso] = p
        emitir(f"corredores.pct.sin_busway_precision_top_{peso}", p["precision"],
               f"% del top-{TOP} que es arterial declarada",
               "precisión@100 contra motorway/trunk/primary, grafo sin busway")
    emitir("corredores.conteo.aristas_busway", n_quitadas, "aristas dirigidas",
           "highway=busway (primer elemento), quitadas del grafo drive")

    tabla_t.to_parquet(OUT / "sensibilidad_busway_tramos.parquet", index=False)
    tabla_n.to_parquet(OUT / "sensibilidad_busway_intersecciones.parquet", index=False)
    (OUT / "sensibilidad_busway.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    for peso in PESOS:
        c = meta["comparacion"][peso]["tramos"]
        print(f"  {peso}: ρ tramos={c['spearman']:.3f} · solape top-{TOP}={c['solape_top']:.2f}"
              f" · precisión@{TOP}={meta['precision'][peso]['precision']:.1f} %")
    print(f"  → {OUT}/sensibilidad_busway_*  ({n_quitadas} aristas busway quitadas)")


if __name__ == "__main__":
    main()
