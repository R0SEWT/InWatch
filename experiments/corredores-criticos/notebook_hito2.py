"""Notebook de entrega del Hito 2: robustez, borde, vulnerabilidad y demanda.

Solo lee: los artefactos de ``data/silver/corredores-criticos/``, el registro canónico y las
figuras de ``entrega/hito2/img/``. No recalcula nada; para regenerar los resultados, correr
los scripts en el orden del README. Se exporta a ``entrega/hito2.ipynb`` con sus salidas:

    uv run --extra geo --extra viz --with nbformat python -m marimo export ipynb \\
        experiments/corredores-criticos/notebook_hito2.py --include-outputs \\
        -o experiments/corredores-criticos/entrega/hito2.ipynb
"""

import marimo

__generated_with = "0.24.2"
app = marimo.App(width="medium")


@app.cell
def _():
    import json
    from pathlib import Path

    import marimo as mo
    import matplotlib.pyplot as plt
    import pandas as pd

    def _raiz() -> Path:
        """Raíz del repo: sube hasta encontrar ``registry/``.

        En marimo existe ``__file__``; en el ``.ipynb`` exportado, que Jupyter ejecuta desde
        ``entrega/``, no. Subir desde el directorio de trabajo cubre los dos casos.
        """
        try:
            base = Path(__file__).resolve().parent
        except NameError:
            base = Path.cwd().resolve()
        for d in (base, *base.parents):
            if (d / "registry" / "canonical_numbers.json").exists():
                return d
        raise FileNotFoundError("no encuentro registry/: ejecuta el notebook dentro del repo")

    RAIZ = _raiz()
    AQUI = RAIZ / "experiments" / "corredores-criticos"
    DATOS = RAIZ / "data" / "silver" / "corredores-criticos"
    IMG = AQUI / "entrega" / "hito2" / "img"
    REG = json.loads((RAIZ / "registry" / "canonical_numbers.json").read_text("utf-8"))["entries"]

    def c(clave: str) -> str:
        """Cifra del registro canónico, como la muestra el artículo."""
        return REG[f"corredores.{clave}.area_a_drive"]["display"]

    def meta(nombre: str) -> dict:
        return json.loads((DATOS / f"{nombre}.meta.json").read_text("utf-8"))

    def figura(nombre: str, ancho: float = 12.0):
        """Muestra una figura ya generada por figuras_hito2.py, sin recalcularla."""
        imagen = plt.imread(IMG / f"{nombre}.png")
        alto = ancho * imagen.shape[0] / imagen.shape[1]
        fig, ax = plt.subplots(figsize=(ancho, alto), dpi=90)
        ax.imshow(imagen)
        ax.set_axis_off()
        fig.subplots_adjust(0, 0, 1, 1)
        return fig

    return IMG, c, figura, meta, mo, pd


@app.cell
def _(c, mo):
    mo.md(f"""
    # Corredores críticos del eje Metropolitano centro-sur · Hito 2

    Proyecto final (EB1) de Complex Networks, tema 2. Retoma el Hito 1 (`hito1.ipynb`) y trabaja
    sus cuatro limitaciones: el busway dentro del grafo (A), la vulnerabilidad sin medir (B), el
    efecto de borde (C) y la demanda uniforme (D). Cada cifra sale del registro canónico.

    - Área A: {c("area.km2")} km², {c("conteo.nodos")} intersecciones en el grafo del Hito 1.
    - Anillo de amortiguamiento: {c("conteo.anillo_m")} m,
      {c("conteo.nodos_anillo")} intersecciones.
    """)
    return


@app.cell
def _(c, figura, mo, pd):
    tabla_a = pd.DataFrame({
        "métrica": ["ρ de Spearman, tramos", "solape del top-100", "precisión@100 (%)"],
        "longitud": [c("corr.sin_busway_spearman_tramos_length"),
                     c("corr.sin_busway_solape_top_tramos_length"),
                     c("pct.sin_busway_precision_top_length")],
        "tiempo de viaje": [c("corr.sin_busway_spearman_tramos_travel_time"),
                            c("corr.sin_busway_solape_top_tramos_travel_time"),
                            c("pct.sin_busway_precision_top_travel_time")],
    })
    mo.vstack([
        mo.md("## A · Sin el busway, los corredores casi no cambian"),
        tabla_a,
        figura("busway-absorcion", 9),
    ])
    return


@app.cell
def _(IMG, c, figura, mo, pd):
    tabla_c = pd.DataFrame({
        "métrica": ["ρ de Spearman, tramos", "solape del top-100",
                    "cambio de percentil < 250 m del límite (pp)",
                    "cambio de percentil ≥ 1 km del límite (pp)",
                    "puesto con anillo del primer tramo del Hito 1 (sin busway)"],
        "longitud": [c("corr.borde_spearman_tramos_length"),
                     c("corr.borde_solape_top_tramos_length"),
                     c("red.borde_cambio_percentil_cerca_length"),
                     c("red.borde_cambio_percentil_lejos_length"),
                     c("conteo.borde_puesto_del_primero_length")],
        "tiempo de viaje": [c("corr.borde_spearman_tramos_travel_time"),
                            c("corr.borde_solape_top_tramos_travel_time"),
                            c("red.borde_cambio_percentil_cerca_travel_time"),
                            c("red.borde_cambio_percentil_lejos_travel_time"),
                            c("conteo.borde_puesto_del_primero_travel_time")],
    })
    mo.vstack([
        mo.md("## C · El borde del área sí cambiaba qué era crítico"),
        tabla_c,
        mo.md(f"""
    Con solo pares interiores (los dos grafos sin busway), el cambio de percentil cerca del límite
    es {c("red.borde_interior_cambio_percentil_cerca_travel_time")} pp por tiempo y
    {c("red.borde_interior_cambio_percentil_cerca_length")} pp por longitud. El alza de la tabla se
    midió con busway; la diferencia viene sobre todo de pares con al menos un extremo en el anillo.
    """),
        figura("borde"),
        figura("corredores-anillo"),
        mo.md("Los diez nodos del área A de mayor betweenness por longitud, con anillo y sin "
              "busway (cada fila es un nodo de OSM; un cruce grande puede ocupar varias):"),
        pd.read_csv(IMG.parent / "top_intersecciones_anillo.csv").query("peso == 'length'")[
            ["puesto", "calles"]].set_index("puesto"),
    ])
    return


@app.cell
def _(c, figura, mo, pd):
    filas = []
    for est, rotulo in (("adaptativo", "adaptativo"), ("dirigido", "dirigido"),
                        ("arterias", "arterias declaradas, al azar"),
                        ("azar", "cualquier tramo, al azar")):
        filas.append({"estrategia": rotulo,
                      "tiempo, 10 cierres": c(f"vuln.eficiencia_{est}_k10_travel_time"),
                      "tiempo, 50 cierres": c(f"vuln.eficiencia_{est}_k50_travel_time"),
                      "longitud, 50 cierres": c(f"vuln.eficiencia_{est}_k50_length")})
    mo.vstack([
        mo.md(f"""
    ## B · La red resiste; el ataque adaptativo es el que más la degrada

    Eficiencia global (% de la red intacta) sobre la red con anillo, cerrando tramos del área A.
    Desviación por la muestra de orígenes: {c("vuln.sd_origenes_dirigido_k50_travel_time")} pp
    (dirigido) y {c("vuln.sd_origenes_adaptativo_k50_travel_time")} pp (adaptativo). Con otras
    tres semillas de fuentes, el adaptativo por tiempo termina entre
    {c("vuln.adaptativo_k50_min_semillas_travel_time")} % y
    {c("vuln.adaptativo_k50_max_semillas_travel_time")} %.
    """),
        pd.DataFrame(filas),
        figura("vulnerabilidad-curvas"),
    ])
    return


@app.cell
def _(figura):
    figura("vulnerabilidad-retirados")
    return


@app.cell
def _(c, figura, mo):
    mo.vstack([
        mo.md(f"""
    Betweenness de pares del área A (prácticamente los mismos que mide la eficiencia) contra el
    impacto de un solo cierre: ρ dentro del top-200 (elegido con la betweenness de todos los
    pares) = {c("corr.bc_interior_vs_impacto_top_travel_time")}, entre
    tramos al azar = {c("corr.bc_interior_vs_impacto_azar_travel_time")} (por tiempo). Con la
    betweenness de todos los pares: {c("corr.bc_vs_impacto_top_travel_time")} y
    {c("corr.bc_vs_impacto_azar_travel_time")}.
    """),
        figura("vulnerabilidad-impacto"),
    ])
    return


@app.cell
def _(c, figura, mo):
    mo.vstack([
        mo.md(f"""
    Sobre el grafo recortado del Hito 1, un solo cierre en la Av. José Gálvez Barrenechea bajaba la
    componente fuerte gigante del {c("vuln.recorte_scc_dirigido_k0_travel_time")} % al
    {c("vuln.recorte_scc_dirigido_k1_travel_time")} %; con el anillo, el mismo cierre la deja en
    {c("vuln.anillo_mismo_tramo_scc_travel_time")} %.
    """),
        figura("artefacto-borde"),
    ])
    return


@app.cell
def _(c, figura, mo, pd):
    tabla_d = pd.DataFrame({
        "grafo y demanda": ["Hito 1: recortado con busway, uniforme",
                            "recortado sin busway, uniforme",
                            "con anillo, solo pares interiores",
                            "con anillo, todos los pares, uniforme",
                            "con anillo, ponderado por población"],
        "precisión@100 longitud (%)": [c("pct.precision_top100_length"),
                                       c("pct.sin_busway_precision_top_length"),
                                       c("pct.anillo_interior_precision_top_length"),
                                       c("pct.anillo_precision_top_length"),
                                       c("pct.demanda_precision_top_length")],
        "precisión@100 tiempo (%)": [c("pct.precision_top100_travel_time"),
                                     c("pct.sin_busway_precision_top_travel_time"),
                                     c("pct.anillo_interior_precision_top_travel_time"),
                                     c("pct.anillo_precision_top_travel_time"),
                                     c("pct.demanda_precision_top_travel_time")],
    })
    mo.vstack([
        mo.md(f"""
    ## D · Por tiempo, pesar por población cambia poco; el borde cambiaba más

    ρ entre la betweenness uniforme y la ponderada por población:
    {c("corr.demanda_spearman_tramos_travel_time")} por tiempo y
    {c("corr.demanda_spearman_tramos_length")} por longitud. Con solo pares interiores (peso 0 al
    anillo), la precisión por tiempo casi no cambia: el salto frente al Hito 1 viene de los desvíos
    por fuera del área, no del tránsito de paso. Con anillos de 500 y 1000 m, esa precisión por
    tiempo es {c("pct.anillo500_interior_precision_top_travel_time")} % y
    {c("pct.anillo1000_interior_precision_top_travel_time")} % (por longitud,
    {c("pct.anillo500_interior_precision_top_length")} % y
    {c("pct.anillo1000_interior_precision_top_length")} %).
    """),
        tabla_d,
        figura("demanda"),
    ])
    return


@app.cell
def _(meta, mo):
    m = meta("area_a_anillo1500_drive")
    mo.md(f"""
    ## Reproducibilidad

    Grafo con anillo descargado el {m["descargado_en"]}, SHA-256 `{m["sha256"][:16]}…`. Los
    scripts, su orden y los insumos están en el README de `experiments/corredores-criticos/`.
    La animación del ataque está en `entrega/hito2/img/ataque-travel-time.gif` y el explorador
    interactivo en `entrega/hito2/explorador/`.
    """)
    return


if __name__ == "__main__":
    app.run()
