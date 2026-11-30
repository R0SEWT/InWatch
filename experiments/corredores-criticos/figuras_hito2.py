"""Figuras y animación del Hito 2: busway, vulnerabilidad y efecto de borde.

Todo sale de los artefactos de ``sensibilidad.py``, ``vulnerabilidad.py``, ``borde.py`` y
``demanda.py`` en ``data/silver/corredores-criticos/``. Las figuras van a
``entrega/hito2/img/`` y se
versionan junto al deck, como en el Hito 1.

Cada figura sale en dos versiones: la del artículo (A4, con título propio) y una
**de proyección** en ``entrega/hito2/img/proyeccion/``. La de proyección no tiene título,
porque lo dice la diapositiva, y se dibuja en un lienzo un 40 % más chico con las mismas
fuentes, así el texto llega legible a 1080p.

El cromo de los mapas (escala de damero, norte de cuadrícula, leyenda, atribución a OSM)
y la paleta son los del notebook del Hito 1. Una sola rampa azul para magnitud y el
naranja reservado al transporte masivo, para que el Hito 2 se lea como continuación.

    uv run --extra geo --extra viz python experiments/corredores-criticos/figuras_hito2.py
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mcolors  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import ScalarFormatter  # noqa: E402

SLUG = "corredores-criticos"
RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "data" / "silver" / SLUG
SALIDA = Path(__file__).resolve().parent / "entrega" / "hito2" / "img"
DPI = 200

# ─── paleta del Hito 1 ────────────────────────────────────────────────────────
SUPERFICIE = "#fcfcfb"
TINTA = "#0b0b0b"
TINTA_2 = "#52514e"
MUTE = "#898781"
REJILLA = "#e1e0d9"
RAMPA = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5",
         "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
CMAP = mcolors.LinearSegmentedColormap.from_list("inwatch_azul", RAMPA)
NARANJA = "#eb6834"  # transporte masivo (busway, estaciones), como en el Hito 1
# Divergente para "subió / bajó": azul de la rampa contra el naranja ya en uso, con el
# centro en la superficie, para que el cero no tenga color.
CMAP_DIV = mcolors.LinearSegmentedColormap.from_list(
    "inwatch_div", [NARANJA, "#f6b89c", SUPERFICIE, "#86b6ef", "#104281"])
COLOR_ESTRATEGIA = {"dirigido": "#104281", "adaptativo": TINTA, "arterias": "#5598e7",
                    "azar": MUTE}
ETIQUETA_ESTRATEGIA = {"dirigido": "dirigido (betweenness de la red intacta)",
                       "adaptativo": "adaptativo (se recalcula tras cada cierre)",
                       "arterias": "arterias declaradas, al azar",
                       "azar": "cualquier tramo, al azar"}
ETIQUETA_PESO = {"length": "longitud", "travel_time": "tiempo de viaje"}

plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": REJILLA,
                     "axes.labelcolor": TINTA_2, "xtick.color": TINTA_2,
                     "ytick.color": TINTA_2, "axes.titlecolor": TINTA})


PROY = {"activo": False}
ESCALA_PROY = 0.6


def tam(ancho: float, alto: float) -> tuple[float, float]:
    """Tamaño de figura: el de A4, o más chico en proyección (las fuentes no cambian)."""
    k = ESCALA_PROY if PROY["activo"] else 1.0
    return (ancho * k, alto * k)


def _titulo(fig, texto: str, **kw):
    """Título de figura, solo en la versión del artículo."""
    if not PROY["activo"]:
        fig.suptitle(texto, **kw)


def _texto_titulo(fig, x: float, y: float, texto: str, **kw):
    """Título o subtítulo puesto con fig.text, solo en la versión del artículo."""
    if not PROY["activo"]:
        fig.text(x, y, texto, **kw)


def _modulo(nombre: str):
    ruta = Path(__file__).with_name(f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(f"corredores_{nombre}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ─── cromo de mapa (el del notebook del Hito 1) ───────────────────────────────
def marco_mapa(figsize=(11.5, 8.5), ax=None):
    if ax is None:
        fig, ax = plt.subplots(figsize=tam(*figsize))
    else:
        fig = ax.figure
    fig.patch.set_facecolor(SUPERFICIE)
    ax.set_facecolor(SUPERFICIE)
    ax.set_aspect("equal")
    ax.set_axis_off()
    return fig, ax


def longitud_barra(extension_m: float, fraccion: float = 0.25) -> float:
    vista = _modulo("vista")
    return vista.longitud_barra(extension_m, fraccion=fraccion)


def escala_y_norte(ax, *, titulo: str | None = None, subtitulo: str | None = None,
                   atribucion: bool = True):
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    ancho, alto = x1 - x0, y1 - y0
    mx, my = 0.04 * ancho, 0.04 * alto
    largo = longitud_barra(ancho)
    bx, by = x0 + mx, y0 + my
    grosor = 0.006 * alto
    for i, color in enumerate((TINTA, SUPERFICIE)):
        ax.add_patch(plt.Rectangle((bx + i * largo / 2, by), largo / 2, grosor,
                                   facecolor=color, edgecolor=TINTA, lw=0.8, zorder=6))
    ax.text(bx, by + grosor * 2.4, "0", color=TINTA_2, fontsize=8, ha="left")
    ax.text(bx + largo, by + grosor * 2.4,
            f"{largo / 1000:g} km" if largo >= 1000 else f"{largo:g} m",
            color=TINTA_2, fontsize=8, ha="center")
    nx_, ny_ = x1 - mx, y1 - my
    ax.annotate("", xy=(nx_, ny_), xytext=(nx_, ny_ - 0.07 * alto), zorder=6,
                arrowprops={"arrowstyle": "-|>", "color": TINTA, "lw": 1.5,
                            "shrinkA": 0, "shrinkB": 0})
    ax.text(nx_, ny_ + 0.008 * alto, "N", color=TINTA, fontsize=10, fontweight="bold",
            ha="center", va="bottom", zorder=6)
    if PROY["activo"]:
        titulo = subtitulo = None
    if titulo:
        ax.set_title(titulo, color=TINTA, fontsize=13, loc="left", pad=24)
    if subtitulo:
        ax.text(0.0, 1.004, subtitulo, transform=ax.transAxes, color=TINTA_2, fontsize=9,
                ha="left", va="bottom")
    if atribucion:
        ax.text(1.0, -0.01, "EPSG:32718 · norte de cuadrícula UTM 18S · "
                            "© OpenStreetMap contributors (ODbL)",
                transform=ax.transAxes, color=MUTE, fontsize=7.5, ha="right", va="top")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)


def leyenda(ax, entradas, *, titulo=None, loc="lower right"):
    leg = ax.legend(handles=entradas, title=titulo, loc=loc, frameon=True,
                    framealpha=0.94, fontsize=8.5, facecolor=SUPERFICIE, edgecolor=MUTE,
                    labelcolor=TINTA_2)
    leg.get_frame().set_linewidth(0.6)
    if titulo:
        leg.get_title().set_color(TINTA)
        leg.get_title().set_fontsize(9)
    return leg


class ComaDecimal(ScalarFormatter):
    """El formato de ejes de matplotlib, con coma decimal como el texto del artículo."""

    def __call__(self, x, pos=None):
        return super().__call__(x, pos).replace(".", ",")


def coma_decimal(*ejes):
    """Coma decimal en los ejes lineales con el formato numérico por defecto.

    Un symlog conserva su formato propio, y un eje con rótulos de texto (barras con
    categorías) conserva sus rótulos.
    """
    for ax in ejes:
        for eje, escala in ((ax.xaxis, ax.get_xscale()), (ax.yaxis, ax.get_yscale())):
            actual = eje.get_major_formatter()
            if escala == "linear" and type(actual) is ScalarFormatter:
                eje.set_major_formatter(ComaDecimal())


def ejes_grafico(ax):
    ax.set_facecolor(SUPERFICIE)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    ax.grid(color=REJILLA, lw=0.6)
    ax.set_axisbelow(True)


def guardar(fig, nombre: str) -> Path:
    carpeta = SALIDA / "proyeccion" if PROY["activo"] else SALIDA
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / nombre
    # Al final, con los formatos ya fijados: así una barra con categorías o un symlog
    # conservan los suyos y solo los ejes numéricos pasan a coma decimal.
    coma_decimal(*fig.axes)
    fig.savefig(ruta, dpi=DPI, bbox_inches="tight", facecolor=SUPERFICIE)
    plt.close(fig)
    print(f"  → {ruta.relative_to(RAIZ)}")
    return ruta


def _base(ax, tramos, *, color=REJILLA, lw=0.35):
    tramos.plot(ax=ax, color=color, linewidth=lw, zorder=1)


def _limite(ax, limite, *, margen=700.0):
    """Dibuja el límite del área A punteado y encuadra el mapa en él (con un margen)."""
    if limite is None:
        return
    import geopandas as gpd

    gpd.GeoSeries([limite.boundary], crs="EPSG:32718").plot(
        ax=ax, color=TINTA, linewidth=1.0, linestyle=(0, (4, 2)), zorder=4)
    x0, y0, x1, y1 = limite.bounds
    ax.set_xlim(x0 - margen, x1 + margen)
    ax.set_ylim(y0 - margen, y1 + margen)


# ─── A: busway ────────────────────────────────────────────────────────────────
def fig_busway(tramos, bc_t, sens_t, sensibilidad):
    """Mapa: cuánta betweenness por tiempo gana cada tramo al cerrar el busway."""
    peso = "travel_time"
    t = tramos[["tramo_id", "name", "highway", "geometry"]].copy()
    t["antes"] = t["tramo_id"].map(bc_t[f"bc_{peso}"])
    t["despues"] = t["tramo_id"].map(sens_t[f"bc_{peso}"])
    t["bus"] = t["highway"].map(sensibilidad.es_busway)
    t["ganancia"] = t["despues"] - t["antes"]
    sube = t[(~t["bus"]) & (t["ganancia"] > 0)].sort_values("ganancia")
    vmax = float(sube["ganancia"].quantile(0.995))

    fig, ax = marco_mapa()
    _base(ax, t)
    sube.plot(ax=ax, column="ganancia", cmap=CMAP, vmin=0, vmax=vmax,
              linewidth=0.6 + 2.6 * np.clip(sube["ganancia"] / vmax, 0, 1), zorder=3)
    t[t["bus"]].plot(ax=ax, color=NARANJA, linewidth=2.2, linestyle=(0, (3, 2)), zorder=4)
    # Rótulos: las dos calles con nombre que más ganan, con desplazamientos distintos para
    # que no se pisen.
    con_nombre = sube[sube["name"].notna() & (sube["name"] != "")]
    mejores = con_nombre.groupby("name")["ganancia"].max().nlargest(2).index
    for nombre, desplaza in zip(mejores, ((-170, -45), (-150, 35)), strict=False):
        fila = con_nombre[con_nombre["name"] == nombre]
        g = fila.loc[fila["ganancia"].idxmax(), "geometry"].centroid
        ax.annotate(nombre.replace("Avenida ", "Av. "), (g.x, g.y), xytext=desplaza,
                    textcoords="offset points", fontsize=9, color=TINTA, zorder=7,
                    arrowprops={"arrowstyle": "-", "color": TINTA_2, "lw": 0.8},
                    bbox={"boxstyle": "round,pad=0.25", "fc": SUPERFICIE, "ec": "none",
                          "alpha": 0.9})
    # Encuadre en la zona del efecto: el busway y los tramos que más ganan, con margen.
    zona = pd.concat([t[t["bus"]], sube.tail(60)])
    x0, y0, x1, y1 = zona.total_bounds
    m = 1500.0
    ax.set_xlim(x0 - m, x1 + m)
    ax.set_ylim(y0 - m, y1 + m)
    sm = plt.cm.ScalarMappable(cmap=CMAP, norm=mcolors.Normalize(0, vmax))
    cb = fig.colorbar(sm, ax=ax, shrink=0.45, pad=0.01)
    cb.set_label("betweenness ganada (tiempo de viaje)", color=TINTA_2, fontsize=8.5)
    cb.outline.set_visible(False)
    leyenda(ax, [Line2D([], [], color=NARANJA, lw=2.2, ls=(0, (3, 2)),
                        label="busway del Metropolitano, cerrado"),
                 Line2D([], [], color=RAMPA[-2], lw=2.5, label="tramo que absorbe flujo")],
            loc="upper left")
    escala_y_norte(ax, titulo="Sin el busway, su flujo potencial pasa a la Av. Paseo de la "
                              "República en superficie y a la Av. Bolivia",
                   subtitulo="Ganancia de betweenness por tiempo de viaje al quitar "
                             "highway=busway del grafo drive (exacta, área A)")
    return guardar(fig, "busway-absorcion.png")


# ─── B: vulnerabilidad ────────────────────────────────────────────────────────
def fig_curvas(curvas, meta):
    fig, ejes = plt.subplots(1, 2, figsize=tam(12.5, 4.8), sharey=True)
    fig.patch.set_facecolor(SUPERFICIE)
    for ax, peso in zip(ejes, ("travel_time", "length"), strict=True):
        ejes_grafico(ax)
        c = curvas[curvas["peso"] == peso]
        for est in ("azar", "arterias"):
            g = c[c["estrategia"] == est].groupby("k")["eficiencia_rel"]
            q = g.quantile([0.05, 0.5, 0.95]).unstack()
            ax.fill_between(q.index, q[0.05], q[0.95], color=COLOR_ESTRATEGIA[est],
                            alpha=0.16, lw=0)
            ax.plot(q.index, q[0.5], color=COLOR_ESTRATEGIA[est], lw=1.6,
                    ls="--" if est == "arterias" else "-", label=ETIQUETA_ESTRATEGIA[est])
        for est in ("dirigido", "adaptativo"):
            s = c[c["estrategia"] == est].sort_values("k")
            ax.plot(s["k"], s["eficiencia_rel"], color=COLOR_ESTRATEGIA[est], lw=2.4,
                    label=ETIQUETA_ESTRATEGIA[est])
        ax.set_title(f"Por {ETIQUETA_PESO[peso]}", fontsize=11, loc="left")
        ax.set_xlabel("tramos cerrados")
        ax.set_xlim(0, c["k"].max())
    ejes[0].set_ylabel("eficiencia global (% de la red intacta)")
    # La leyenda va debajo, a todo el ancho: dentro del panel tapaba las curvas.
    manijas, rotulos = ejes[0].get_legend_handles_labels()
    fig.legend(manijas, rotulos, loc="lower center", ncol=2, fontsize=9, frameon=False,
               labelcolor=TINTA_2, bbox_to_anchor=(0.5, -0.02))
    _titulo(fig, "La red resiste los cierres al azar; el ataque adaptativo es el que más la "
                 "degrada", x=0.01, ha="left", fontsize=13, color=TINTA)
    _texto_titulo(
        fig, 0.01, 0.905,
        f"Eficiencia global sobre {meta['fuentes']} orígenes × todos los destinos del área A · "
        f"bandas: percentiles 5–95 de {meta['repeticiones']} órdenes al azar · red vehicular "
        "sin busway, con anillo de 1,5 km", fontsize=9, color=TINTA_2)
    fig.tight_layout(rect=(0, 0.1, 1, 0.88 if not PROY["activo"] else 1))
    return guardar(fig, "vulnerabilidad-curvas.png")


def fig_impacto(individual, bc_interior, rho_grupos=None):
    """Impacto de cerrar un tramo frente a su betweenness de pares interiores.

    La pérdida de eficiencia solo mide orígenes y destinos del área A, así que el eje x es la
    betweenness de esos mismos pares (``demanda.py``). Los grupos son los de la muestra de B:
    el top-200 por betweenness de todos los pares y 200 tramos al azar.
    """
    fig, ejes = plt.subplots(1, 2, figsize=tam(12.5, 4.6))
    fig.patch.set_facecolor(SUPERFICIE)
    for ax, peso in zip(ejes, ("travel_time", "length"), strict=True):
        ejes_grafico(ax)
        imp = individual[individual["peso"] == peso].copy()
        orden = imp["bc"].rank(ascending=False)
        top = orden <= len(imp) / 2
        imp["x"] = imp["tramo_id"].map(bc_interior[f"bc_interior_{peso}"])
        ax.scatter(imp.loc[~top, "x"], imp.loc[~top, "perdida_eficiencia_pp"], s=12,
                   color=MUTE, alpha=0.6, lw=0, label="tramos al azar")
        ax.scatter(imp.loc[top, "x"], imp.loc[top, "perdida_eficiencia_pp"], s=16,
                   color=RAMPA[-2], alpha=0.8, lw=0,
                   label="top-200 por betweenness de todos los pares")
        ax.set_xscale("symlog", linthresh=1e-4)
        ax.set_yscale("symlog", linthresh=0.01)
        if rho_grupos:
            g = rho_grupos[peso]
            # Tres decimales, como el texto y el registro.
            texto = (f"Por {ETIQUETA_PESO[peso]}\nρ dentro del top-200 = {g['top']:.3f} · "
                     f"al azar = {g['azar']:.3f}")
        else:
            texto = f"Por {ETIQUETA_PESO[peso]}"
        ax.set_title(texto.replace(".", ","), fontsize=10.5, loc="left")
        ax.set_xlabel("betweenness del tramo, solo pares del área A")
    ejes[0].set_ylabel("eficiencia perdida al cerrarlo solo (pp)")
    # Fuera de los ejes, abajo: adentro tapaba los cierres de mayor impacto.
    manijas, rotulos = ejes[0].get_legend_handles_labels()
    fig.legend(manijas, rotulos, loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=2,
               fontsize=9, frameon=False, labelcolor=TINTA_2)
    _titulo(fig, "Betweenness alta no siempre es vulnerabilidad",
                 x=0.01, ha="left", fontsize=13, color=TINTA)
    fig.tight_layout(rect=(0, 0.07, 1, 0.93))
    return guardar(fig, "vulnerabilidad-impacto.png")


def fig_retirados(tramos, orden, limite=None):
    peso = "travel_time"
    fig, ejes = plt.subplots(1, 2, figsize=tam(14, 8.2))
    for ax, est in zip(ejes, ("dirigido", "adaptativo"), strict=True):
        marco_mapa(ax=ax)
        _base(ax, tramos)
        _limite(ax, limite)
        o = orden[(orden["estrategia"] == est) & (orden["peso"] == peso)]
        t = tramos.merge(o[["tramo_id", "paso"]], on="tramo_id")
        t.plot(ax=ax, column="paso", cmap=CMAP.reversed(), vmin=1, vmax=o["paso"].max(),
               linewidth=4.2, zorder=3)
        # Un punto por cierre: los tramos cortos del adaptativo no se ven impresos solo con
        # el trazo.
        c = t.geometry.centroid
        ax.scatter(c.x, c.y, c=t["paso"], cmap=CMAP.reversed(), vmin=1, vmax=o["paso"].max(),
                   s=22, edgecolor=TINTA, linewidth=0.4, zorder=4)
        escala_y_norte(ax, titulo=None, subtitulo=None, atribucion=est == "adaptativo")
        corto = {"dirigido": "Dirigido (ranking inicial)",
                 "adaptativo": "Adaptativo (recalculado tras cada cierre)"}
        ax.set_title(corto[est], fontsize=11, loc="left", color=TINTA)
    sm = plt.cm.ScalarMappable(cmap=CMAP.reversed(), norm=mcolors.Normalize(1, 50))
    cb = fig.colorbar(sm, ax=ejes, shrink=0.4, pad=0.01)
    cb.set_label("orden de cierre", color=TINTA_2, fontsize=8.5)
    cb.outline.set_visible(False)
    fig.patch.set_facecolor(SUPERFICIE)
    _titulo(fig, "Los 50 primeros cierres por tiempo de viaje: el adaptativo se dispersa "
                 "por la red", x=0.01, ha="left", fontsize=13, color=TINTA)
    return guardar(fig, "vulnerabilidad-retirados.png")


def animacion_ataque(tramos, orden, curvas, *, limite=None, peso="travel_time", fps=4):
    """GIF: el mapa pierde los tramos del ataque dirigido mientras la curva cae."""
    o = orden[(orden["estrategia"] == "dirigido") & (orden["peso"] == peso)].sort_values("paso")
    c = curvas[curvas["peso"] == peso]
    dirigido = c[c["estrategia"] == "dirigido"].set_index("k")["eficiencia_rel"]
    azar = c[c["estrategia"] == "azar"].groupby("k")["eficiencia_rel"].median()
    arterias = c[c["estrategia"] == "arterias"].groupby("k")["eficiencia_rel"].median()
    geo = tramos.set_index("tramo_id").geometry
    lineas = [np.asarray(geo[t].coords) for t in o["tramo_id"]]

    fig = plt.figure(figsize=(12, 6.4), dpi=90)
    fig.patch.set_facecolor(SUPERFICIE)
    ax_m = fig.add_axes((0.0, 0.06, 0.56, 0.82))
    ax_c = fig.add_axes((0.62, 0.14, 0.35, 0.68))
    marco_mapa(ax=ax_m)
    _base(ax_m, tramos, lw=0.3)
    _limite(ax_m, limite)
    escala_y_norte(ax_m, atribucion=True)
    ejes_grafico(ax_c)
    k_max = int(dirigido.index.max())
    ax_c.set_xlim(0, k_max)
    ymin = min(dirigido.min(), azar.min(), arterias.min())
    ax_c.set_ylim(max(0, ymin - 5), 101)
    ax_c.set_xlabel("tramos cerrados")
    ax_c.set_ylabel("eficiencia (% de la intacta)")
    ax_c.plot(azar.index, azar.values, color=MUTE, lw=1.4, label="al azar")
    ax_c.plot(arterias.index, arterias.values, color=COLOR_ESTRATEGIA["arterias"], lw=1.4,
              ls="--", label="arterias declaradas")
    (curva,) = ax_c.plot([], [], color=COLOR_ESTRATEGIA["dirigido"], lw=2.6,
                         label="dirigido por betweenness")
    (punto,) = ax_c.plot([], [], "o", color=COLOR_ESTRATEGIA["dirigido"], ms=7)
    ax_c.legend(loc="lower left", fontsize=8.5, frameon=False, labelcolor=TINTA_2)
    titulo = fig.text(0.01, 0.95, "", fontsize=14, color=TINTA, ha="left")
    fig.text(0.01, 0.91, f"Ataque dirigido sobre la red vehicular del área A (con anillo de "
             f"1,5 km) · peso: {ETIQUETA_PESO[peso]}", fontsize=9.5, color=TINTA_2, ha="left")
    trazos = []

    def cuadro(k):
        if k < len(trazos):  # vuelta al inicio tras la vista previa
            for ln in trazos:
                ln.remove()
            trazos.clear()
        while len(trazos) < k:
            xy = lineas[len(trazos)]
            (ln,) = ax_m.plot(xy[:, 0], xy[:, 1], color=NARANJA, lw=3.2, zorder=5,
                              solid_capstyle="round")
            trazos.append(ln)
        for i, ln in enumerate(trazos):
            ln.set_alpha(1.0 if i == k - 1 else 0.55)
        ks = dirigido.index[dirigido.index <= k]
        curva.set_data(ks, dirigido.loc[ks].values)
        punto.set_data([k], [dirigido.loc[k]])
        titulo.set_text(f"{k} tramos cerrados · eficiencia {dirigido.loc[k]:.1f} % "
                        .replace(".", ","))
        return [curva, punto, titulo, *trazos]

    # El primer cuadro es el estado final: es lo que muestra un PDF o una vista previa, que
    # solo toman el primero. En la presentación dura un cuadro y luego corre desde 0.
    cuadros = [k_max] + list(range(0, k_max + 1)) + [k_max] * (fps * 3)
    anim = FuncAnimation(fig, cuadro, frames=cuadros, blit=False)
    SALIDA.mkdir(parents=True, exist_ok=True)
    ruta = SALIDA / f"ataque-{peso.replace('_', '-')}.gif"
    coma_decimal(*fig.axes)
    anim.save(ruta, writer=PillowWriter(fps=fps), savefig_kwargs={"facecolor": SUPERFICIE})
    plt.close(fig)
    print(f"  → {ruta.relative_to(RAIZ)}")
    return ruta


# ─── C: borde ─────────────────────────────────────────────────────────────────
def fig_borde(tramos_amp, poligono_m, borde_t, meta, peso="travel_time"):
    import geopandas as gpd

    # Línea base del Hito 1 con la adjudicación por sentido, la misma que usa borde.py.
    bc_t = pd.read_parquet(DATOS / "hito1_por_sentido_tramos.parquet").set_index("tramo_id")
    borde = _modulo("borde")
    t = borde_t.set_index("tramo_id")
    comunes = t.index.intersection(bc_t.index)
    cambio = (borde.percentil(t.loc[comunes, f"bc_{peso}"])
              - borde.percentil(bc_t.loc[comunes, f"bc_{peso}"]))
    amp = tramos_amp[["tramo_id", "geometry"]]
    tr = gpd.GeoDataFrame({"cambio": cambio.values},
                          geometry=_geom_por_id(comunes), crs="EPSG:32718")

    fig = plt.figure(figsize=tam(14, 7.6))
    fig.patch.set_facecolor(SUPERFICIE)
    ax_m = fig.add_axes((0.0, 0.03, 0.6, 0.85))
    ax_b = fig.add_axes((0.67, 0.16, 0.31, 0.62))
    marco_mapa(ax=ax_m)
    amp.plot(ax=ax_m, color=REJILLA, linewidth=0.3, zorder=1)
    lim = float(np.nanpercentile(np.abs(cambio), 97))
    tr.plot(ax=ax_m, column="cambio", cmap=CMAP_DIV, vmin=-lim, vmax=lim, linewidth=0.9,
            zorder=3)
    gpd.GeoSeries([poligono_m.boundary], crs="EPSG:32718").plot(
        ax=ax_m, color=TINTA, linewidth=1.2, linestyle=(0, (4, 2)), zorder=4)
    escala_y_norte(ax_m)
    sm = plt.cm.ScalarMappable(cmap=CMAP_DIV, norm=mcolors.Normalize(-lim, lim))
    cb = fig.colorbar(sm, ax=ax_m, shrink=0.45, pad=0.0)
    cb.set_label("cambio de percentil con el anillo (pp)", color=TINTA_2, fontsize=8.5)
    cb.outline.set_visible(False)
    leyenda(ax_m, [Line2D([], [], color=TINTA, lw=1.2, ls=(0, (4, 2)),
                          label="límite del área A"),
                   Line2D([], [], color=REJILLA, lw=1.5,
                          label=f"anillo de {meta['anillo_m']} m")])

    ejes_grafico(ax_b)
    b = pd.DataFrame(meta["bandas"][peso]["tramos"])
    etiquetas = [_banda_corta(s) for s in b["banda"]]
    colores = [CMAP_DIV(0.85) if v > 0 else CMAP_DIV(0.15) for v in b["cambio_medio"]]
    ax_b.bar(etiquetas, b["cambio_medio"], color=colores)
    ax_b.tick_params(axis="x", labelsize=8.5, labelrotation=25)
    ax_b.axhline(0, color=TINTA_2, lw=0.8)
    ax_b.set_ylabel("cambio medio de percentil (pp)")
    ax_b.set_xlabel("distancia al límite del área A")
    ax_b.set_title("Positivo: el Hito 1 los subestimaba", fontsize=10, loc="left")
    _texto_titulo(
        fig, 0.01, 0.95, "Con el anillo, los tramos del perímetro suben y el top-100 se "
             "renueva", fontsize=13, color=TINTA)
    _texto_titulo(
        fig, 0.01, 0.915, f"Betweenness por {ETIQUETA_PESO[peso]} recalculada sobre el área "
             f"A más un anillo de {meta['anillo_m']} m (exacta) · solo tramos del Hito 1 "
             "emparejados por id de OSM", fontsize=9, color=TINTA_2)
    return guardar(fig, "borde.png")


_GEOM: dict = {}


def _geom_por_id(ids):
    return [_GEOM[i] for i in ids]


def _banda_corta(s: str) -> str:
    """'[0.0, 250.0)' → '< 250 m'; '[500.0, 1000.0)' → '0,5–1 km'; '[1000.0, inf)' → '≥ 1 km'."""
    a, b = s.strip("[)").split(",")
    a, b = float(a), float(b)

    def km(x: float) -> str:
        return f"{x / 1000:g}".replace(".", ",")

    if np.isinf(b):
        return f"≥ {km(a)} km" if a >= 1000 else f"≥ {a:g} m"
    if a == 0:
        return f"< {b:g} m" if b < 1000 else f"< {km(b)} km"
    return f"{a:g}–{b:g} m" if b < 1000 else f"{km(a)}–{km(b)} km"


# ─── el artefacto del recorte ─────────────────────────────────────────────────
def fig_artefacto(G_rec, tramos_rec, meta_rec, curvas_rec, curvas_an, peso="travel_time"):
    """Un tramo de 6 m partía la red recortada en dos; con el anillo, no."""
    import networkx as nx

    sensibilidad = _modulo("sensibilidad")
    H, _ = sensibilidad.sin_busway(G_rec)
    D = nx.DiGraph(H)
    primero = meta_rec["resumen"][peso]["primero"]
    u, v, _ = primero.split("-")
    u, v = int(u), int(v)
    antes = max(nx.strongly_connected_components(D), key=len)
    D.remove_edges_from([(u, v), (v, u)])
    gigante = max(nx.strongly_connected_components(D), key=len)
    xy = {n: (d["x"], d["y"]) for n, d in H.nodes(data=True)}
    dentro = np.array([xy[n] for n in H.nodes if n in gigante])
    # Los que el cierre separa, aparte de los que ya estaban fuera antes (sentidos únicos).
    cortados = np.array([xy[n] for n in H.nodes if n in antes and n not in gigante])
    ya_fuera = np.array([xy[n] for n in H.nodes if n not in antes])

    fig = plt.figure(figsize=tam(14, 8.0))
    fig.patch.set_facecolor(SUPERFICIE)
    ax_m = fig.add_axes((0.0, 0.13, 0.55, 0.74))
    ax_c = fig.add_axes((0.62, 0.14, 0.35, 0.64))
    marco_mapa(ax=ax_m)
    _base(ax_m, tramos_rec, lw=0.3)
    ax_m.scatter(dentro[:, 0], dentro[:, 1], s=2.2, color=RAMPA[-4], lw=0, zorder=2)
    ax_m.scatter(cortados[:, 0], cortados[:, 1], s=2.2, color=MUTE, lw=0, zorder=2)
    if len(ya_fuera):
        ax_m.scatter(ya_fuera[:, 0], ya_fuera[:, 1], s=5, facecolor="none", edgecolor=MUTE,
                     lw=0.4, zorder=2)
    geo = tramos_rec.set_index("tramo_id").geometry[primero].centroid
    largo = float(tramos_rec.set_index("tramo_id").loc[primero, "largo_m"])
    ax_m.scatter([geo.x], [geo.y], s=520, facecolor="none", edgecolor=NARANJA, lw=2.4,
                 zorder=6)
    ax_m.annotate(meta_rec["resumen"][peso]["primero_nombre"].replace("Avenida ", "Av. ")
                  + f"\n(un tramo de {largo:.0f} m)", (geo.x, geo.y), xytext=(-175, -60),
                  textcoords="offset points", fontsize=9, color=TINTA, zorder=7,
                  arrowprops={"arrowstyle": "-", "color": NARANJA, "lw": 1.2},
                  bbox={"boxstyle": "round,pad=0.25", "fc": SUPERFICIE, "ec": "none"})
    escala_y_norte(ax_m)
    # Debajo del mapa y no encima: los puntos llenan el área y la leyenda los tapaba.
    fig.legend(handles=[Line2D([], [], marker="o", ls="", color=RAMPA[-4], ms=6,
                               label="sigue en la gigante"),
                        Line2D([], [], marker="o", ls="", color=MUTE, ms=6,
                               label="el cierre lo separa"),
                        Line2D([], [], marker="o", ls="", markerfacecolor="none",
                               markeredgecolor=MUTE, ms=6, label="ya estaba fuera")],
               loc="lower center", bbox_to_anchor=(0.275, 0.0), ncol=3, fontsize=9.5,
               frameon=False, labelcolor=TINTA_2, handletextpad=0.3, columnspacing=1.2)

    ejes_grafico(ax_c)
    for curvas, nombre, color, estilo in ((curvas_rec, "grafo recortado al área A", MUTE, "-"),
                                          (curvas_an, "con anillo de 1,5 km", RAMPA[-2], "-")):
        c = curvas[(curvas["peso"] == peso) & (curvas["estrategia"] == "dirigido")]
        c = c.sort_values("k")
        ax_c.plot(c["k"], c["eficiencia_rel"], color=color, lw=2.4, ls=estilo, label=nombre)
    ax_c.set_xlabel("tramos cerrados (ataque dirigido)")
    ax_c.set_ylabel("eficiencia (% de la intacta)")
    ax_c.set_xlim(0, 50)
    # Adentro, en el hueco entre las dos curvas: abajo chocaba con la leyenda del mapa.
    ax_c.legend(loc="center right", fontsize=9.5,
                frameon=False, labelcolor=TINTA_2)
    k0 = meta_rec["resumen"][peso]["scc_k0"]
    k1 = meta_rec["resumen"][peso]["scc_k1"]
    _texto_titulo(
        fig, 0.01, 0.95, f"El recorte fabricó un cuello de botella: un tramo de {largo:.0f} m "
             "partía la red en dos", fontsize=13, color=TINTA)
    _texto_titulo(
        fig, 0.01, 0.915, f"En el grafo recortado, cerrarlo baja la componente fuerte gigante "
             f"de {k0:.1f} % a {k1:.1f} % de los nodos; con el anillo, los desvíos por los "
             "distritos vecinos existen y casi nada cambia".replace(".", ","), fontsize=9,
             color=TINTA_2)
    return guardar(fig, "artefacto-borde.png")


def fig_corredores_anillo(tramos_amp, limite, bc_anillo, meta_d=None, nodos_sin=None):
    """Top-100 de tramos del área A con anillo (uniforme, sin busway), contra las arterias.

    Es el ranking corregido por el borde: el mismo que da la precisión@100 de demanda.py.
    Con ``nodos_sin`` (de ``borde.py``) suma el top-100 de intersecciones del mismo grafo.
    """
    borde = _modulo("borde")
    arterias = _modulo("arterias")
    centro = np.column_stack([tramos_amp.geometry.centroid.x, tramos_amp.geometry.centroid.y])
    interior = tramos_amp.loc[borde.distancia_al_limite(centro, limite) >= 0].copy()
    interior["arterial"] = arterias.clasificar(interior)["arterial"].to_numpy()
    bc = bc_anillo.reindex(interior["tramo_id"])
    # Las vías que nombra el artículo (§4.4 y §5), rotuladas en su panel. El desplazamiento
    # (en puntos) va fijo por vía: con uno automático, los rótulos vecinos se pisaban.
    rotulos = {"length": (("Plaza 2 de Mayo", "Plaza 2 de Mayo", -80, 16),
                          ("Nicolás de Piérola", "Av. N. de Piérola", 22, 22),
                          ("San Pablo", "Av. San Pablo", 16, 10),
                          ("Gálvez Barrenechea", "Av. Gálvez B.", 22, -14),
                          ("Canadá", "Av. Canadá", -62, 8),
                          ("República de Panamá", "Av. Rep. de Panamá", 20, -24)),
               "travel_time": (("Vía Expresa", "Vía Expresa", 22, -4),
                               ("Benavides", "Av. Benavides", -62, -22),
                               ("Garcilaso de la Vega", "Av. Garcilaso", 24, 18))}
    fig, ejes = plt.subplots(1, 2, figsize=tam(14, 8.2))
    for ax, peso in zip(ejes, ("length", "travel_time"), strict=True):
        marco_mapa(ax=ax)
        _base(ax, tramos_amp)
        _limite(ax, limite)
        arterial_ids = set(interior.loc[interior["arterial"], "tramo_id"])
        arterias_todas = interior[interior["arterial"]]
        arterias_todas.plot(ax=ax, color=RAMPA[4], linewidth=1.0, zorder=2)
        if nodos_sin is not None:
            # Debajo de los tramos y huecos: los tramos críticos son cortos y los puntos
            # llenos los tapaban.
            adentro = nodos_sin[nodos_sin["dist_limite_m"] >= 0]
            top_n = adentro.nlargest(100, f"bc_{peso}")
            ax.scatter(top_n["x"], top_n["y"], s=26, facecolor="none", edgecolor=NARANJA,
                       linewidth=0.9, zorder=3)
        top = set(bc[f"bc_{peso}"].nlargest(100).index)
        sel = interior[interior["tramo_id"].isin(top)]
        es_art = sel["tramo_id"].isin(arterial_ids)
        sel[es_art].plot(ax=ax, color=RAMPA[-2], linewidth=4.2, zorder=4)
        sel[~es_art].plot(ax=ax, color=TINTA, linewidth=4.2, zorder=4)
        nombres = sel["name"].astype(str)
        for clave, texto, dx, dy in rotulos[peso]:
            calle = sel[nombres.str.contains(clave, regex=False)]
            if calle.empty:
                continue
            # Ancla en el tramo más cercano al centro de la vía: en una vía curva (la Vía
            # Expresa) la media de los centroides cae fuera de ella.
            cxs = calle.geometry.centroid.x.to_numpy()
            cys = calle.geometry.centroid.y.to_numpy()
            k = int(np.argmin((cxs - cxs.mean()) ** 2 + (cys - cys.mean()) ** 2))
            cx, cy = float(cxs[k]), float(cys[k])
            ax.annotate(texto, (cx, cy), xytext=(dx, dy), textcoords="offset points",
                        fontsize=7.5, color=TINTA, zorder=7,
                        arrowprops={"arrowstyle": "-", "color": TINTA_2, "lw": 0.6},
                        bbox={"boxstyle": "round,pad=0.15", "fc": SUPERFICIE, "ec": "none",
                              "alpha": 0.85})
        n_art = int(es_art.sum())
        base = None
        if meta_d is not None:
            pr = meta_d["precision"][peso]["uniforme_anillo"]
            base = pr.get("tasa_base")
            if abs(n_art - pr["precision"]) > 0.5:
                print(f"  ⚠ {peso}: {n_art} arterias en el mapa frente a {pr['precision']} "
                      "en demanda.py")
        escala_y_norte(ax, titulo=None, subtitulo=None, atribucion=peso == "travel_time")
        titulo = f"{ETIQUETA_PESO[peso].capitalize()}: {n_art} de 100 son arterias"
        if base is not None:
            titulo += f"\n(tasa base {base:.1f} %)".replace(".", ",")
        ax.set_title(titulo, fontsize=11, loc="left", color=TINTA)
    entradas = [Line2D([], [], color=RAMPA[-2], lw=3, label="top-100, arteria declarada"),
                Line2D([], [], color=TINTA, lw=3, label="top-100, sin declarar"),
                Line2D([], [], color=RAMPA[4], lw=1.2, label="otras arterias declaradas")]
    if nodos_sin is not None:
        entradas.append(Line2D([], [], marker="o", ls="", markerfacecolor="none",
                               markeredgecolor=NARANJA, ms=6, label="top-100 de intersecciones"))
    entradas.append(Line2D([], [], color=TINTA, lw=1, ls=(0, (4, 2)), label="límite del área A"))
    fig.legend(handles=entradas, loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=3,
               fontsize=9.5, frameon=False, labelcolor=TINTA_2)
    fig.subplots_adjust(bottom=0.1)
    fig.patch.set_facecolor(SUPERFICIE)
    _titulo(fig, "Con el anillo, los corredores por tiempo son sobre todo arterias; por longitud, "
                 "menos de la mitad", x=0.01, ha="left", fontsize=13, color=TINTA)
    _texto_titulo(fig, 0.01, 0.94, "Top-100 de tramos del área A por betweenness exacta, pares "
                  "uniformes, grafo con anillo de 1,5 km y sin busway", fontsize=9,
                  color=TINTA_2)
    return guardar(fig, "corredores-anillo.png")


def _nombres_calle(valor) -> list[str]:
    """Nombres legibles de una arista de OSMnx (a veces trae una lista de nombres)."""
    valores = valor if isinstance(valor, list) else [valor]
    salida = []
    for v in valores:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            continue
        texto = str(v).strip()
        for largo, corto in (("Avenida ", "Av. "), ("Jirón ", "Jr. "), ("Calle ", "Ca. "),
                             ("Prolongación ", "Prol. ")):
            texto = texto.replace(largo, corto)
        if texto:
            salida.append(texto)
    return salida


def tabla_intersecciones(G_sin, nodos_sin, n: int = 10) -> Path:
    """Los ``n`` nodos del área A de mayor betweenness, con los nombres de sus calles.

    Cada fila es un nodo de OSM, no un cruce físico distinto: un cruce grande (una plaza, dos
    calzadas separadas) puede ocupar varias filas, y por tiempo los nodos son puntos de la Vía
    Expresa donde entran o salen ramales. Grafo con anillo y sin busway, como B y D
    (``borde_bc_anillo_sin_busway_nodos.parquet``). Escribe un CSV que el artículo convierte en
    tabla; no emite cifras al registro.
    """
    adentro = nodos_sin[nodos_sin["dist_limite_m"] >= 0]
    filas = []
    for peso in ("length", "travel_time"):
        top = adentro.nlargest(n, f"bc_{peso}")
        for puesto, node_id in enumerate(top["node_id"], start=1):
            nodo = int(node_id) if str(node_id).isdigit() else node_id
            calles = set()
            for _u, _v, datos in list(G_sin.in_edges(nodo, data=True)) + list(
                    G_sin.out_edges(nodo, data=True)):
                calles.update(_nombres_calle(datos.get("name")))
            filas.append({"peso": peso, "puesto": puesto, "node_id": str(node_id),
                          "calles": " / ".join(sorted(calles)) or "(sin nombre en OSM)"})
    ruta = SALIDA.parent / "top_intersecciones_anillo.csv"
    pd.DataFrame(filas).to_csv(ruta, index=False)
    print(f"  → {ruta.relative_to(RAIZ)}")
    return ruta


# ─── D: demanda ───────────────────────────────────────────────────────────────
def fig_demanda(tramos_amp, limite, demanda_t, bc_u, meta_d, peso="travel_time"):
    import geopandas as gpd

    borde = _modulo("borde")
    d = demanda_t.set_index("tramo_id")[f"bc_{peso}"]
    u = bc_u[f"bc_{peso}"]
    centro = np.column_stack([tramos_amp.geometry.centroid.x, tramos_amp.geometry.centroid.y])
    interior = tramos_amp.loc[borde.distancia_al_limite(centro, limite) >= 0, "tramo_id"]
    comunes = pd.Index(interior).intersection(d.index).intersection(u.index)
    cambio = borde.percentil(d.loc[comunes]) - borde.percentil(u.loc[comunes])
    geo = tramos_amp.set_index("tramo_id").geometry
    tr = gpd.GeoDataFrame({"cambio": cambio.values}, geometry=list(geo.loc[comunes]),
                          crs="EPSG:32718")
    top_d = d.loc[comunes].nlargest(100).index
    top = gpd.GeoDataFrame(geometry=list(geo.loc[top_d]), crs="EPSG:32718")

    fig = plt.figure(figsize=tam(14, 7.6))
    fig.patch.set_facecolor(SUPERFICIE)
    ax_m = fig.add_axes((0.0, 0.03, 0.6, 0.85))
    ax_b = fig.add_axes((0.69, 0.18, 0.28, 0.58))
    marco_mapa(ax=ax_m)
    _base(ax_m, tramos_amp, lw=0.25)
    lim = float(np.nanpercentile(np.abs(cambio), 97))
    tr.plot(ax=ax_m, column="cambio", cmap=CMAP_DIV, vmin=-lim, vmax=lim, linewidth=0.8,
            zorder=3)
    top.plot(ax=ax_m, color=TINTA, linewidth=2.6, zorder=5)
    _limite(ax_m, limite)
    escala_y_norte(ax_m)
    sm = plt.cm.ScalarMappable(cmap=CMAP_DIV, norm=mcolors.Normalize(-lim, lim))
    cb = fig.colorbar(sm, ax=ax_m, shrink=0.45, pad=0.0)
    cb.set_label("cambio de percentil al ponderar por población (pp)", color=TINTA_2,
                 fontsize=8.5)
    cb.outline.set_visible(False)
    leyenda(ax_m, [Line2D([], [], color=TINTA, lw=2.6, label="top-100 con demanda")])

    ejes_grafico(ax_b)
    pr = meta_d["precision"][peso]
    vals = [pr["uniforme_anillo"]["precision"], pr["demanda"]["precision"]]
    base = pr["demanda"]["tasa_base"]
    ax_b.bar(["pares\nuniformes", "ponderado\npor población"], vals,
             color=[RAMPA[5], RAMPA[-2]], width=0.6)
    ax_b.axhline(base, color=TINTA_2, lw=1, ls="--")
    ax_b.text(1.35, base, f"tasa base\n{base:.1f} %".replace(".", ","), fontsize=8.5,
              color=TINTA_2, va="center")
    for i, v in enumerate(vals):
        ax_b.text(i, v + 0.6, f"{v:.0f} %", ha="center", fontsize=10, color=TINTA)
    ax_b.set_ylabel("% del top-100 que es arteria declarada")
    rho = meta_d["comparacion"][peso]["spearman"]
    ax_b.set_title(f"ρ uniforme–demanda = {rho:.2f}".replace(".", ","), fontsize=10,
                   loc="left")
    _texto_titulo(fig, 0.01, 0.95, "Pesar por población casi no mueve los corredores por "
                  "tiempo", fontsize=13, color=TINTA)
    _texto_titulo(
        fig, 0.01, 0.915, f"Betweenness por {ETIQUETA_PESO[peso]} con cada par pesado por "
             "población(s)·población(t), WorldPop 2020, frente a pares uniformes; mismo grafo "
             "con anillo, tramos del área A", fontsize=9, color=TINTA_2)
    return guardar(fig, "demanda.png")


# ─── ejecución ────────────────────────────────────────────────────────────────
def main() -> None:
    """Las figuras del artículo, después sus variantes de proyección (sin la animación)."""
    for proyeccion in (False, True):
        PROY["activo"] = proyeccion
        _todas(animar=not proyeccion)
    PROY["activo"] = False


def _todas(*, animar: bool) -> None:
    from inwatch import fuentes
    from inwatch.unidades import red_vial

    sensibilidad = _modulo("sensibilidad")
    borde = _modulo("borde")
    loader = _modulo("loader")
    G, _ = red_vial.cargar(DATOS / "area_a_drive.graphml")
    tramos = red_vial.tramos(G)
    _GEOM.update(dict(zip(tramos["tramo_id"], tramos.geometry, strict=True)))
    # Línea base del Hito 1 con la adjudicación por sentido, la misma que usa borde.py.
    bc_t = pd.read_parquet(DATOS / "hito1_por_sentido_tramos.parquet").set_index("tramo_id")
    distritos = fuentes.resolver(loader.FUENTE_POLIGONO)
    limite = borde.a_metrico(red_vial.poligono_distritos(distritos.ruta, loader.UBIGEOS))
    sin_bus = tramos[~tramos["highway"].map(sensibilidad.es_busway)]

    if (DATOS / "sensibilidad_busway_tramos.parquet").exists():
        sens_t = pd.read_parquet(DATOS / "sensibilidad_busway_tramos.parquet").set_index(
            "tramo_id")
        fig_busway(tramos, bc_t, sens_t, sensibilidad)

    anillo = (DATOS / borde.GRAPHML_ANILLO).exists()
    if anillo:
        G_amp, _ = red_vial.cargar(DATOS / borde.GRAPHML_ANILLO)
        tramos_amp = red_vial.tramos(G_amp)
        amp_sin_bus = tramos_amp[~tramos_amp["highway"].map(sensibilidad.es_busway)]

    if anillo and (DATOS / "vulnerabilidad_curvas.parquet").exists():
        curvas = pd.read_parquet(DATOS / "vulnerabilidad_curvas.parquet")
        orden = pd.read_parquet(DATOS / "vulnerabilidad_orden.parquet")
        individual = pd.read_parquet(DATOS / "vulnerabilidad_individual.parquet")
        meta = json.loads((DATOS / "vulnerabilidad.meta.json").read_text("utf-8"))
        fig_curvas(curvas, meta)
        ruta_dem, ruta_dem_meta = DATOS / "demanda_tramos.parquet", DATOS / "demanda.meta.json"
        if ruta_dem.exists() and ruta_dem_meta.exists():
            rho_int = json.loads(ruta_dem_meta.read_text("utf-8")).get("impacto_interior")
            fig_impacto(individual, pd.read_parquet(ruta_dem).set_index("tramo_id"), rho_int)
        fig_retirados(amp_sin_bus, orden, limite)
        if animar:
            animacion_ataque(amp_sin_bus, orden, curvas, limite=limite)
        if (DATOS / "vulnerabilidad_recorte_curvas.parquet").exists():
            meta_rec = json.loads((DATOS / "vulnerabilidad_recorte.meta.json").read_text(
                "utf-8"))
            fig_artefacto(G, sin_bus, meta_rec,
                          pd.read_parquet(DATOS / "vulnerabilidad_recorte_curvas.parquet"),
                          curvas)

    if anillo and (DATOS / "borde_tramos.parquet").exists():
        meta_b = json.loads((DATOS / "borde.meta.json").read_text("utf-8"))
        fig_borde(tramos_amp, limite, pd.read_parquet(DATOS / "borde_tramos.parquet"), meta_b)

    if anillo and (DATOS / "vulnerabilidad_bc_anillo.parquet").exists():
        ruta_md = DATOS / "demanda.meta.json"
        ruta_ns = DATOS / "borde_bc_anillo_sin_busway_nodos.parquet"
        if ruta_ns.exists() and not PROY["activo"]:
            tabla_intersecciones(sensibilidad.sin_busway(G_amp)[0], pd.read_parquet(ruta_ns))
        fig_corredores_anillo(
            amp_sin_bus, limite,
            pd.read_parquet(DATOS / "vulnerabilidad_bc_anillo.parquet").set_index("tramo_id"),
            json.loads(ruta_md.read_text("utf-8")) if ruta_md.exists() else None,
            pd.read_parquet(ruta_ns) if ruta_ns.exists() else None)

    if anillo and (DATOS / "demanda_tramos.parquet").exists():
        meta_d = json.loads((DATOS / "demanda.meta.json").read_text("utf-8"))
        bc_u = pd.read_parquet(DATOS / "vulnerabilidad_bc_anillo.parquet").set_index(
            "tramo_id")
        fig_demanda(amp_sin_bus, limite, pd.read_parquet(DATOS / "demanda_tramos.parquet"),
                    bc_u, meta_d)


if __name__ == "__main__":
    main()
