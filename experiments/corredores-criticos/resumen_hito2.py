"""Cifras de control del Hito 2, calculadas sobre los artefactos ya generados.

No repite los análisis largos. Lee lo que dejaron ``vulnerabilidad.py``, ``borde.py`` y
``centralidad.py`` y emite las cifras que el artículo necesita para discutir el error y
los sesgos:

1. **ρ por grupo.** La correlación entre betweenness e impacto individual mezcla el top-200
   con 200 tramos al azar, y mezclar dos grupos infla ρ. Aquí se reporta dentro de cada
   grupo: lo que importa es si la betweenness ordena bien a los corredores entre sí.
2. **El mismo tramo, con anillo.** En el recorte, el primer cierre del ataque dirigido
   (Av. José Gálvez Barrenechea) partía la red. Aquí se cierra ese mismo tramo en el grafo
   con anillo y se mide la componente fuerte y la eficiencia.
3. **Error de la aproximación del adaptativo.** El ataque adaptativo elige cada cierre con
   betweenness aproximada (k = 1000). Aquí se mide contra la exacta del grafo con anillo.
4. **Error de muestreo de la eficiencia.** La eficiencia usa 300 orígenes. Aquí se repite
   el estado final (50 cierres) de los ataques dirigido y adaptativo con otras 10 muestras
   de orígenes y se reporta la desviación estándar.
5. **Diámetro y eficiencia global absoluta** del grafo del Hito 1 (componente fuerte
   gigante), que el enunciado lista entre las métricas globales.
6. **Tasa base de arterias con anillo:** la proporción de tramos arteriales del área A en
   el grafo con anillo sin busway, contra la que se lee la precisión@100 de ``demanda.py``.
7. **Tasa base de las capas de transporte:** qué parte de TODOS los tramos cae a menos de
   300 m de una estación o un estadio, contra la que se lee el 26 % del top-100.
8. **Conectividad del top-100:** en cuántas piezas conexas se reparten los 100 tramos de
   mayor betweenness del Hito 1, y qué parte reúne la mayor. Que un tramo crítico tenga sus
   dos extremos críticos es casi automático; que el top forme pocas piezas, no.
9. **Semilla del ataque adaptativo:** el adaptativo elige cada cierre con 1000 fuentes
   muestreadas con una semilla fija. Aquí se repite por tiempo con otras ``N_SEMILLAS_ADAPT``
   semillas de fuentes y se reporta el rango de la eficiencia tras 50 cierres.

    uv run python experiments/corredores-criticos/resumen_hito2.py
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.stats import spearmanr

SLUG = "corredores-criticos"
VARIANTE = "area_a_drive"
OUT = Path(__file__).resolve().parents[2] / "data" / "silver" / SLUG
PESOS = ("length", "travel_time")
N_SEMILLAS = 10
N_SEMILLAS_ADAPT = 3
K_ADAPTATIVO = 1000
TOP = 100


def _modulo(nombre: str):
    ruta = Path(__file__).with_name(f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rho_por_grupo(individual: pd.DataFrame, n_top: int) -> dict[str, float]:
    """ρ de Spearman entre betweenness y pérdida de eficiencia, por grupo y en conjunto.

    El top es el de mayor betweenness de la muestra: la muestra se armó con el top-``n_top``
    más ``n_top`` tramos al azar fuera de él.
    """
    t = individual.sort_values("bc", ascending=False).reset_index(drop=True)
    top, azar = t.iloc[:n_top], t.iloc[n_top:]

    def rho(d: pd.DataFrame) -> float:
        return float(spearmanr(d["bc"], d["perdida_eficiencia_pp"]).statistic)

    return {"conjunto": rho(t), "top": rho(top), "azar": rho(azar)}


def diametro_y_eficiencia(M) -> tuple[float, float]:
    """Diámetro (máxima distancia mínima) y eficiencia global, en la componente fuerte gigante."""
    _, etiqueta = connected_components(M, directed=True, connection="strong")
    gigante = np.flatnonzero(etiqueta == np.bincount(etiqueta).argmax())
    sub = M[gigante][:, gigante]
    dist = dijkstra(sub, directed=True)
    n = len(gigante)
    fuera = ~np.eye(n, dtype=bool)
    inv = np.zeros_like(dist)
    inv[fuera] = 1.0 / dist[fuera]
    return float(dist[fuera].max()), float(inv.sum() / (n * (n - 1)))


# ─── ejecución ────────────────────────────────────────────────────────────────
def main() -> None:
    from inwatch import canon
    from inwatch.unidades import red_vial

    vuln = _modulo("vulnerabilidad")
    brandes = _modulo("brandes")
    arterias = _modulo("arterias")

    ruta_ind = OUT / "vulnerabilidad_individual.parquet"
    ruta_orden = OUT / "vulnerabilidad_orden.parquet"
    ruta_meta_rec = OUT / "vulnerabilidad_recorte.meta.json"
    ruta_bc = OUT / "vulnerabilidad_bc_anillo.parquet"
    ruta_h1 = OUT / "area_a_drive.graphml"
    # El grafo con anillo y el polígono también son insumos: las secciones que pasan por
    # preparar_escenario("anillo") los usan, y sin ellos canon no marcaría STALE sus cifras.
    from inwatch import fuentes as fuentes_mod

    ruta_anillo = OUT / _modulo("borde").GRAPHML_ANILLO
    ruta_poligono = fuentes_mod.resolver(_modulo("loader").FUENTE_POLIGONO).ruta
    insumos = [ruta_ind, ruta_orden, ruta_meta_rec, ruta_bc, ruta_h1, ruta_anillo, ruta_poligono,
               OUT / "capas_tramos_cercanos.parquet", OUT / "betweenness_tramos.parquet"]
    for r in insumos:
        if not r.exists():
            raise FileNotFoundError(f"falta {r}: corre antes vulnerabilidad.py (anillo y recorte)")

    def emitir(clave: str, valor: float, unidad: str, estimador: str) -> None:
        canon.emit(clave, float(valor), variant=VARIANTE, unit=unidad, estimator=estimador,
                   inputs=insumos, script=__file__)

    meta: dict = {}

    # 1. ρ por grupo
    individual = pd.read_parquet(ruta_ind)
    n_top = vuln.N_INDIVIDUAL
    meta["rho"] = {}
    for peso in PESOS:
        r = rho_por_grupo(individual[individual["peso"] == peso], n_top)
        meta["rho"][peso] = r
        emitir(f"corredores.corr.bc_vs_impacto_top_{peso}", r["top"], "rho de Spearman",
               f"solo el top-{n_top} por betweenness, retiro de un tramo, red con anillo")
        emitir(f"corredores.corr.bc_vs_impacto_azar_{peso}", r["azar"], "rho de Spearman",
               f"solo los {n_top} tramos al azar fuera del top, retiro de un tramo")

    # Red con anillo (la misma del análisis B)
    e = vuln.preparar_escenario("anillo")
    red, fuentes, destinos = e["red"], e["fuentes"], e["destinos"]
    pos = {t: i for i, t in enumerate(red.tramo_ids)}

    # 2. el mismo tramo del recorte, cerrado con anillo
    meta_rec = json.loads(ruta_meta_rec.read_text(encoding="utf-8"))
    primero = meta_rec["resumen"]["travel_time"]["primero"]
    if primero not in pos:
        u, v, _ = primero.split("-")
        par = tuple(sorted((u, v)))
        candidatos = [t for t in red.tramo_ids if tuple(sorted(t.split("-")[:2])) == par]
        if not candidatos:
            raise ValueError(f"el tramo {primero} no está en el grafo con anillo")
        primero = sorted(candidatos)[0]
    retirados = np.zeros(red.n_tramos, dtype=bool)
    retirados[pos[primero]] = True
    base = vuln.distancias(red, np.zeros(red.n_tramos, dtype=bool), "travel_time", fuentes,
                           destinos)
    m = vuln.medir(red, retirados, "travel_time", fuentes, base, destinos)
    meta["mismo_tramo"] = {"tramo_id": primero, **m}
    emitir("corredores.vuln.anillo_mismo_tramo_scc_travel_time", m["scc_gigante_pct"],
           "% de los destinos en la SCC gigante", "cerrar con anillo el primer tramo del "
           "ataque dirigido del recorte (Av. José Gálvez Barrenechea)")
    emitir("corredores.vuln.anillo_mismo_tramo_eficiencia_travel_time", m["eficiencia_rel"],
           "% de la eficiencia de la red intacta", "ídem, eficiencia global por tiempo")

    # 3. error de la aproximación con k = 1000 en el grafo con anillo
    bc_exacta = pd.read_parquet(ruta_bc).set_index("tramo_id")
    meta["error_k"] = {}
    for peso in PESOS:
        D = red.digrafo(np.zeros(red.n_tramos, dtype=bool), peso)
        _, arcos = brandes.betweenness(D, peso=peso, k=K_ADAPTATIVO)
        aprox = brandes.a_tramos(arcos, e["tramos"], D, peso=peso).set_index("tramo_id")
        interior = [red.tramo_ids[i] for i in e["candidatos"]]
        a = aprox.loc[interior, "betweenness"]
        x = bc_exacta.loc[interior, f"bc_{peso}"]
        rho = float(spearmanr(a, x).statistic)
        solape = len(set(a.nlargest(TOP).index) & set(x.nlargest(TOP).index)) / TOP
        meta["error_k"][peso] = {"spearman": rho, "solape_top": solape}
        emitir(f"corredores.error.k{K_ADAPTATIVO}_anillo_spearman_tramos_{peso}", rho,
               "rho de Spearman",
               f"k={K_ADAPTATIVO} vs exacta, tramos del área A, grafo con anillo")
        emitir(f"corredores.error.k{K_ADAPTATIVO}_anillo_solape_top_tramos_{peso}", solape,
               f"fracción del top-{TOP} compartida", f"k={K_ADAPTATIVO} vs exacta, ídem")

    # 4. error de muestreo de la eficiencia (otras muestras de orígenes)
    orden = pd.read_parquet(ruta_orden)
    meta["sd_origenes"] = {}
    for peso in PESOS:
        for est in ("dirigido", "adaptativo"):
            o = orden[(orden["estrategia"] == est) & (orden["peso"] == peso)]
            ret = np.zeros(red.n_tramos, dtype=bool)
            ret[[pos[t] for t in o["tramo_id"]]] = True
            valores = []
            for semilla in range(1, N_SEMILLAS + 1):
                f = vuln.fuentes_od(red, seed=1000 + semilla, entre=destinos)
                b = vuln.distancias(red, np.zeros(red.n_tramos, dtype=bool), peso, f, destinos)
                valores.append(vuln.medir(red, ret, peso, f, b, destinos)["eficiencia_rel"])
            sd = float(np.std(valores, ddof=1))
            meta["sd_origenes"][f"{est}_{peso}"] = {"valores": valores, "sd": sd}
            emitir(f"corredores.vuln.sd_origenes_{est}_k50_{peso}", sd,
                   "desviación estándar, puntos de eficiencia",
                   f"{N_SEMILLAS} muestras de {len(fuentes)} orígenes, estado tras 50 cierres")

    # 5. diámetro y eficiencia absoluta del grafo del Hito 1
    G, _ = red_vial.cargar(ruta_h1)
    tramos_h1 = red_vial.tramos(G)
    red_h1 = vuln.Red(G, tramos_h1)
    meta["global_hito1"] = {}
    for peso, escala, unidad in (("length", 1 / 1000, "km"), ("travel_time", 1 / 60, "min")):
        M = red_h1.matriz(np.zeros(red_h1.n_tramos, dtype=bool), peso)
        diametro, efic = diametro_y_eficiencia(M)
        meta["global_hito1"][peso] = {"diametro": diametro, "eficiencia": efic}
        emitir(f"corredores.red.diametro_{unidad}", diametro * escala, unidad,
               f"máxima distancia mínima en la SCC gigante, peso {peso}, grafo del Hito 1")
        emitir(f"corredores.red.eficiencia_global_por_{unidad}", efic / escala,
               f"1/{unidad}", f"media de 1/d sobre pares de la SCC gigante, peso {peso}")

    # 6. tasa base de arterias con anillo
    interior_t = e["tramos"].iloc[e["candidatos"]]
    tasa = 100 * float(arterias.clasificar(interior_t)["arterial"].mean())
    meta["tasa_base_anillo"] = tasa
    emitir("corredores.pct.arterial_declarada_tramos_anillo", tasa, "% de tramos",
           "tramos del área A en el grafo con anillo, sin busway")

    # 7. tasa base de las capas de transporte (sobre el grafo del Hito 1)
    cercanos = set(pd.read_parquet(OUT / "capas_tramos_cercanos.parquet")["tramo_id"])
    tasa_capas = 100 * len(cercanos & set(tramos_h1["tramo_id"])) / len(tramos_h1)
    meta["tasa_base_capas"] = tasa_capas
    emitir("corredores.pct.tramos_con_capa_red", tasa_capas, "% de tramos",
           "tramos de toda la red a menos de 300 m de una estación o un estadio (capas.py)")

    # 8. conectividad del top-100 del Hito 1
    bc_h1 = pd.read_parquet(OUT / "betweenness_tramos.parquet").set_index("tramo_id")
    extremos = tramos_h1.set_index("tramo_id")[["u", "v"]]
    meta["top100_piezas"] = {}
    for peso in PESOS:
        top = bc_h1[f"bc_{peso}"].nlargest(TOP).index
        U = nx.Graph()
        U.add_edges_from((extremos.loc[t, "u"], extremos.loc[t, "v"], {"t": t}) for t in top)
        piezas = list(nx.connected_components(U))
        mayor = max(piezas, key=len)
        en_mayor = sum(1 for _, _, d in U.subgraph(mayor).edges(data=True))
        meta["top100_piezas"][peso] = {"piezas": len(piezas), "tramos_mayor": en_mayor}
        emitir(f"corredores.conteo.piezas_top100_{peso}", len(piezas), "piezas conexas",
               f"componentes conexas del subgrafo de los {TOP} tramos de mayor betweenness")
        emitir(f"corredores.pct.mayor_pieza_top100_{peso}", 100 * en_mayor / TOP,
               f"% de los {TOP} tramos", "tramos del top en la pieza conexa más grande")

    # 9. el adaptativo con otras semillas de fuentes (solo por tiempo: es la cifra titular)
    valores_adapt = []
    for semilla in range(1, N_SEMILLAS_ADAPT + 1):
        filas, _ = vuln.curva_adaptativa(red, e["tramos"], "travel_time", fuentes,
                                         seed=100 + semilla, destinos=destinos,
                                         candidatos=e["candidatos"])
        valores_adapt.append(filas[-1]["eficiencia_rel"])
    meta["adaptativo_semillas"] = valores_adapt
    emitir("corredores.vuln.adaptativo_k50_min_semillas_travel_time", min(valores_adapt),
           "% de la eficiencia de la red intacta",
           f"mínimo sobre {N_SEMILLAS_ADAPT} semillas de fuentes de la betweenness aproximada")
    emitir("corredores.vuln.adaptativo_k50_max_semillas_travel_time", max(valores_adapt),
           "% de la eficiencia de la red intacta",
           f"máximo sobre {N_SEMILLAS_ADAPT} semillas de fuentes de la betweenness aproximada")

    (OUT / "resumen_hito2.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    for peso in PESOS:
        r = meta["rho"][peso]
        print(f"  {peso}: ρ top={r['top']:.2f} · azar={r['azar']:.2f}"
              f" · error k={K_ADAPTATIVO}: ρ={meta['error_k'][peso]['spearman']:.3f} "
              f"solape={meta['error_k'][peso]['solape_top']:.2f}")
    print(f"  mismo tramo con anillo: SCC {m['scc_gigante_pct']:.1f} % · "
          f"E {m['eficiencia_rel']:.2f} %")
    sds = {k: round(v["sd"], 3) for k, v in meta["sd_origenes"].items()}
    print(f"  sd orígenes: {json.dumps(sds)}")
    print(f"  diámetro/eficiencia Hito 1: {meta['global_hito1']}")
    print(f"  tasa base anillo: {tasa:.1f} % · tramos con capa en la red: {tasa_capas:.1f} %")
    print(f"  piezas del top-100: {meta['top100_piezas']}")
    print(f"  adaptativo con otras semillas (tiempo, k=50): {valores_adapt}")


if __name__ == "__main__":
    main()
