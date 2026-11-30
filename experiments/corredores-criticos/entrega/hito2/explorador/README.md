# Explorador del Hito 2

Página estática para recorrer el análisis de vulnerabilidad del área A:

- el mapa de corredores por betweenness, con pares uniformes o ponderados por población;
- el ataque dirigido o adaptativo cerrando tramos paso a paso, con un deslizador y un botón de reproducir;
- las curvas de eficiencia global sincronizadas con el mapa, con la referencia al azar, la de arterias declaradas y la del grafo recortado.

No recalcula nada. Lee lo que deja `explorador_datos.py` en `datos/`, que a su vez sale de los artefactos de `vulnerabilidad.py`, `demanda.py` y `borde.py`. Las cifras de las tarjetas vienen del registro canónico (`datos/resumen.json`).

## Abrirlo

Necesita un servidor estático, porque carga los datos con `fetch`:

```bash
python3 -m http.server 8765 --directory experiments/corredores-criticos/entrega/hito2/explorador
```

y luego <http://localhost:8765>. En GitHub Pages funciona tal cual.

## Regenerar los datos

```bash
uv run python experiments/corredores-criticos/explorador_datos.py
```

Usa D3 7.9.0 desde jsDelivr y no carga mapas base externos. © OpenStreetMap contributors (ODbL) · WorldPop 2020 (CC BY 4.0).

La página se generó con asistentes de IA (Antigravity y Codex) a partir de un encargo detallado, y la revisó el equipo.
