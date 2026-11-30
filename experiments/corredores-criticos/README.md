# corredores-criticos — dónde se concentra el flujo potencial del eje Metropolitano

> Vigilado por `canon check`: cada cifra portante de este archivo lleva su ancla.
> TP de Complex Networks (UPC 2026-2), tema 2. Bead `inwatch-92d`.

## La pregunta

¿Qué tramos e intersecciones de la red vial concentran el flujo **potencial** del eje
Metropolitano centro-sur, y coincide eso con lo que OSM declara arterial?

**Flujo potencial, no observado.** No hay datos de aforo, así que nada de lo que sigue
habla del tránsito real: la betweenness cuenta caminos mínimos entre pares de
intersecciones, suponiendo demanda uniforme. Es una propiedad de la forma de la red.

## Qué se manipula

- **El peso**: longitud o tiempo de viaje. Es el control principal, y mover ese
  deslizador **reordena el mapa**: las dos betweenness correlacionan
  0.764 en intersecciones
  <!-- CANON: corredores.corr.length_travel_time_nodos = 0.764 -->
  y solo 0.715 en tramos.
  <!-- CANON: corredores.corr.length_travel_time_tramos = 0.715 -->
  No son la misma pregunta: una mide rodeo, la otra mide demora.
- **El tamaño del top**: cuántos tramos cuentan como críticos, y cómo cambia su
  coincidencia con las arterias declaradas.

## Unidad espacial

`tramo` e `interseccion` (ver `design/contrato-unidades.md`). La betweenness se calcula
sobre el grafo **dirigido**, para que una vía de un solo sentido no cargue caminos que
ningún vehículo puede recorrer, y se proyecta a tramos para dibujar.

## Área de estudio

Área A: Cercado de Lima, La Victoria, San Isidro, Miraflores y Surquillo, por UBIGEO,
desde la fuente `distritos_limites_area_a`, que viaja en el repo.

| | |
|---|---|
| Intersecciones | 7559 <!-- CANON: corredores.conteo.nodos = 7559 --> |
| Aristas dirigidas | 15813 <!-- CANON: corredores.conteo.aristas = 15813 --> |
| Tramos no dirigidos | 12025 <!-- CANON: corredores.conteo.tramos = 12025 --> |
| Estaciones del Metropolitano y la Línea 1 | 20 <!-- CANON: corredores.conteo.estaciones_area_a = 20 --> |
| Estadios | 2 <!-- CANON: corredores.conteo.estadios_area_a = 2 --> |

`simplify=True` elimina el 76.7 % de los nodos
<!-- CANON: corredores.pct.reduccion_simplificacion = 76.7 -->
del grafo crudo: son vértices de geometría, no intersecciones.

### Por qué esta área

- **Hay un corredor declarado contra el cual leer la betweenness.** Es el tramo
  centro-sur del Metropolitano, que cruza los cinco distritos de norte a sur y, junto con
  la Línea 1, tiene 20 estaciones dentro del polígono. El tema pregunta por corredores
  críticos; un área sin un corredor de transporte reconocido dejaría el resultado sin
  nada con qué contrastarse.
- **Tiene dos generadores de viajes puntuales**, los estadios Nacional y Alejandro
  Villanueva (Matute), que entran como capa complementaria.
- **El tamaño permite el cálculo exacto.** El grafo cumple con holgura el mínimo del
  enunciado (3 000 nodos y 6 000 aristas) y queda muy por debajo del máximo recomendado
  (60 000 nodos). La betweenness exacta cuesta minutos, así que el resultado principal no
  depende de muestreo; la aproximación con `k` solo se corre para medir su error.
- **`drive`, porque el tema es tránsito vehicular.** El enunciado lo exige para los temas
  de tránsito y reserva `walk` para accesibilidad peatonal.
- **Mide lo mismo en cualquier máquina.** El área se define por UBIGEO sobre un
  polígono versionado en el repo, y su superficie, 54.2 km²,
  <!-- CANON: corredores.area.km2 = 54.2 -->
  se calcula en EPSG:32718 a partir de ese polígono, no se copia de otra fuente.

## Forma de la red

Las métricas globales que el Hito 1 pide, normalizadas por área donde dependen de la
escala (`metricas.py`).

| Métrica | Valor |
|---|---|
| Intersecciones por km² | 131.1 <!-- CANON: corredores.area.intersecciones_por_km2 = 131.1 --> |
| km de calle por km² | 19.1 <!-- CANON: corredores.area.km_calle_por_km2 = 19.1 --> |
| Densidad dirigida, m/n(n−1), ×10⁴ | 2.768 <!-- CANON: corredores.red.densidad_x1e4 = 2.768 --> |
| Arcos salientes por intersección | 2.092 <!-- CANON: corredores.red.grado_medio_salida = 2.092 --> |
| Calles por intersección (`street_count`) | 3.233 <!-- CANON: corredores.red.calles_por_nodo = 3.233 --> |
| Intersecciones de 3 calles | 59.4 % <!-- CANON: corredores.pct.nodos_3_calles = 59.4 --> |
| Intersecciones de 4 calles o más | 34.4 % <!-- CANON: corredores.pct.nodos_4_o_mas = 34.4 --> |
| Callejones sin salida | 5.9 % <!-- CANON: corredores.pct.nodos_callejon = 5.9 --> |
| Componentes fuertemente conexas | 144 <!-- CANON: corredores.conteo.scc = 144 --> |
| Nodos en la componente fuerte gigante | 97.2 % <!-- CANON: corredores.pct.nodos_scc_gigante = 97.2 --> |
| Componentes débilmente conexas | 1 <!-- CANON: corredores.conteo.wcc = 1 --> |
| Circuidad (Σ largo / Σ recta) | 1.018 <!-- CANON: corredores.red.circuidad = 1.018 --> |
| Entropía de orientación (nats) | 3.341 <!-- CANON: corredores.red.orientacion_entropia = 3.341 --> |
| Orden de orientación φ (0 = aleatoria, 1 = grilla) | 0.208 <!-- CANON: corredores.red.orientacion_orden = 0.208 --> |
| Clustering medio (grafo simple no dirigido) | 0.040 <!-- CANON: corredores.red.clustering_medio = 0.040 --> |

Cómo leerlas:

- **La densidad casi nula no es un defecto, es la naturaleza de una red plana.** Cada
  intersección toca unas tres calles sin importar cuántas haya en total, así que la
  densidad cae con n. Por eso la comparación útil es por km², no por pares de nodos.
- **Casi toda la red es mutuamente alcanzable.** Las otras 143 componentes fuertes son
  nodos que los sentidos únicos dejan sin retorno. Son pocos, pero la betweenness los
  trata como destinos inalcanzables, y por eso aparecen en Limitaciones.
- **Las calles son casi rectas y no forman una sola grilla.** La circuidad está muy cerca
  de 1. φ está mucho más cerca de 0 que de 1: conviven trazas con orientaciones
  distintas, que es justo lo que hace que el camino mínimo tenga que elegir corredor.
- **Pocos triángulos.** Las manzanas cierran ciclos de cuatro calles, no de tres, así que
  el clustering de una red vial es bajo por construcción.

Como métrica local, junto a la betweenness, se calcula la **closeness de llegada** por
longitud dentro de la componente fuerte gigante. Las dos casi no se ordenan igual
(ρ de Spearman = 0.241):
<!-- CANON: corredores.corr.closeness_betweenness_nodos = 0.241 -->
la closeness premia estar en el centro geográfico, y la betweenness, estar en el paso
obligado entre zonas. Un corredor crítico se define por lo segundo.

## Qué tan bueno es el dato

El enunciado pide declararlo, y conviene mirarlo antes que cualquier resultado.

| Atributo | Tramos sin dato |
|---|---|
| `maxspeed` | 23.0 % <!-- CANON: corredores.pct.sin_maxspeed = 23.0 --> |
| `lanes` | 35.4 % <!-- CANON: corredores.pct.sin_lanes = 35.4 --> |
| `name` | 6.0 % <!-- CANON: corredores.pct.sin_name = 6.0 --> |

Donde falta `maxspeed`, osmnx imputa con la media del tipo de vía. Eso alcanza al
30.1 % de las aristas dirigidas
<!-- CANON: corredores.pct.maxspeed_imputado_aristas = 30.1 -->
y al 25.1 % de la longitud.
<!-- CANON: corredores.pct.maxspeed_imputado_largo = 25.1 -->
**El tiempo de viaje de esas aristas es un supuesto, no un dato**, y toda la betweenness
por tiempo lo hereda. La imputación se concentra en calles locales: en `secondary`,
`primary` y `motorway` el `maxspeed` es observado en el 97-100 % de los casos.

## Resultados

### El peso decide qué es un corredor

Ya está arriba: 0.715 de correlación entre los dos rankings de tramos. Un corredor por
distancia no es un corredor por tiempo, y presentar solo uno esconde la mitad del mapa.

### La jerarquía de OSM reconoce parte de los corredores, no todos

Las arterias declaradas (`motorway`, `trunk`, `primary` y sus `_link`) son el
12.5 % de los tramos
<!-- CANON: corredores.pct.arterial_declarada_tramos = 12.5 -->
y el 16.3 % de la longitud.
<!-- CANON: corredores.pct.arterial_declarada_largo = 16.3 -->
Esa es la tasa base contra la que hay que leer todo lo demás.

| Peso | Precisión@100 | Exceso sobre la tasa base |
|---|---|---|
| longitud | 20.0 % <!-- CANON: corredores.pct.precision_top100_length = 20.0 --> | +7.5 pp <!-- CANON: corredores.pct.exceso_sobre_base_top100_length = 7.5 --> |
| tiempo de viaje | 28.0 % <!-- CANON: corredores.pct.precision_top100_travel_time = 28.0 --> | +15.5 pp <!-- CANON: corredores.pct.exceso_sobre_base_top100_travel_time = 15.5 --> |

Hay concentración real —el top está enriquecido en arterias respecto de la red—, pero
cuatro de cada cinco tramos críticos por longitud **no** están declarados arteriales.
Son corredores de hecho que la clasificación no reconoce, y son el hallazgo.

En el otro sentido, el 31.0 % de las arterias declaradas
<!-- CANON: corredores.pct.arterias_bajo_mediana_length = 31.0 -->
queda bajo la mediana de betweenness por longitud, y el 19.0 % por tiempo.
<!-- CANON: corredores.pct.arterias_bajo_mediana_travel_time = 19.0 -->

### Los corredores forman una columna vertebral, no puentes sueltos

El 91.0 % de los tramos del top-100 por longitud
<!-- CANON: corredores.pct.top_tramos_entre_hubs_length = 91.0 -->
tiene sus **dos** extremos en el top-100 de intersecciones, y el 85.0 % por tiempo.
<!-- CANON: corredores.pct.top_tramos_entre_hubs_travel_time = 85.0 -->
Es decir: lo crítico es un subgrafo conectado, no un conjunto disperso.

> **Precisión del Hito 2.** Que un tramo crítico tenga sus dos extremos críticos es casi
> automático, así que esa cifra no mide continuidad. Medido directamente, el top-100 por longitud
> forma 6 <!-- CANON: corredores.conteo.piezas_top100_length = 6 -->
> piezas conexas, y la mayor reúne el 56.0 % <!-- CANON: corredores.pct.mayor_pieza_top100_length = 56.0 -->
> de sus tramos: pocos ejes continuos, no una sola columna.

### Las capas de transporte tocan los corredores, pero no sus nodos

El 26.0 % de los tramos del top por longitud
<!-- CANON: corredores.pct.top_tramos_con_capa_length = 26.0 -->
cae dentro del buffer de una estación o un estadio, y el 33.0 % por tiempo.
<!-- CANON: corredores.pct.top_tramos_con_capa_travel_time = 33.0 -->
En cambio, **casi ninguna** de las 22 intersecciones asociadas a una capa entra al
top-100 de nodos: 0.0 % por longitud
<!-- CANON: corredores.pct.top_nodos_con_capa_length = 0.0 -->
y 1.0 % por tiempo.
<!-- CANON: corredores.pct.top_nodos_con_capa_travel_time = 1.0 -->
Ojo con sobreinterpretar el contraste: solo 22 nodos pueden coincidir con el top-100
de 7 559, así que lo esperable por azar ya era menos de un nodo. La cifra de tramos es
la informativa; la de nodos apenas dice que no hay coincidencia sistemática.

## Cuánto error admite la aproximación

La betweenness exacta cuesta entre 5 y 15 minutos por peso, según la máquina. La
aproximación con `k`=500
<!-- CANON: corredores.conteo.k_aprox = 500 -->
fuentes muestreadas tarda menos de un minuto y se midió contra la exacta sobre el mismo grafo,
por unidad y por peso:

| Unidad | Spearman (longitud) | Solape top-100 | Spearman (tiempo) | Solape top-100 |
|---|---|---|---|---|
| intersecciones | 0.966 <!-- CANON: corredores.error.spearman_nodos_length = 0.966 --> | 0.940 <!-- CANON: corredores.error.solape_top_nodos_length = 0.940 --> | 0.954 <!-- CANON: corredores.error.spearman_nodos_travel_time = 0.954 --> | 0.890 <!-- CANON: corredores.error.solape_top_nodos_travel_time = 0.890 --> |
| tramos | 0.935 <!-- CANON: corredores.error.spearman_tramos_length = 0.935 --> | 0.900 <!-- CANON: corredores.error.solape_top_tramos_length = 0.900 --> | 0.918 <!-- CANON: corredores.error.spearman_tramos_travel_time = 0.918 --> | 0.870 <!-- CANON: corredores.error.solape_top_tramos_travel_time = 0.870 --> |

En el área A se usa la **exacta**; la aproximación se reporta solo para saber cuánto
costaría escalar a un área mayor, donde 9 de cada 10 tramos del top se recuperan.

## Limitaciones

Las del Hito 1. El Hito 2 trabaja las tres primeras, y además mide la vulnerabilidad, que el
Hito 1 no medía: ver la sección siguiente.

1. **El busway del Metropolitano está dentro del grafo.** El filtro `drive` de osmnx
   excluye `bus_guideway` pero no `highway=busway`, aunque OSM marque esas vías
   `access=no` (84 de 86 en el área A). Son el 0.4 % de los tramos
   <!-- CANON: corredores.pct.busway_tramos = 0.4 -->
   y el 0.7 % de la longitud,
   <!-- CANON: corredores.pct.busway_largo = 0.7 -->
   y acumulan el 0.1 % de la betweenness por longitud
   <!-- CANON: corredores.pct.busway_bc_length = 0.1 -->
   pero el 1.2 % por tiempo de viaje.
   <!-- CANON: corredores.pct.busway_bc_travel_time = 1.2 -->
   Hay 0 en el top-100 por longitud
   <!-- CANON: corredores.conteo.busway_en_top100_length = 0 -->
   y 1 por tiempo,
   <!-- CANON: corredores.conteo.busway_en_top100_travel_time = 1 -->
   y ese tramo **encabeza** el ranking. Un camino mínimo que lo use no está disponible
   para un vehículo particular. Se decidió mantenerlo y declararlo (bead
   `inwatch-92d.8`); excluirlo es el análisis de sensibilidad natural.
2. **Efecto de borde.** Los caminos que en la realidad saldrían del área y volverían a
   entrar quedan forzados adentro, lo que infla la betweenness de los tramos perimetrales.
   *Nota del Hito 2:* al medirlo con un anillo de amortiguamiento salió lo contrario: el
   recorte subestimaba los tramos pegados al límite, también contando solo los viajes
   interiores, y fabricaba cuellos de botella más adentro (ver la sección C del Hito 2).
3. **Demanda uniforme.** La betweenness pesa todos los pares de intersecciones igual,
   sin población ni empleo. No es un modelo de tránsito.
4. **El grafo tiene 144 componentes fuertemente conexas**, con una gigante de 7 346
   nodos. La normalización de networkx supone todos los pares conectados, así que los
   valores absolutos quedan subestimados hasta un ~6 % **por el mismo factor en toda
   unidad**: los rankings y los solapes no se ven afectados, pero un valor suelto no se
   lee como "fracción de todos los pares".

## Hito 2: robustez, borde, vulnerabilidad y demanda

El Hito 1 dejó cuatro deudas declaradas: el busway dentro del grafo, el efecto de borde, la
demanda uniforme y la vulnerabilidad sin medir. El Hito 2 las trabaja con cuatro análisis, cada
uno en su script, que emiten sus cifras a este registro.

| Script | Análisis |
|---|---|
| `brandes.py` | betweenness de nodos y arcos en una pasada, en paralelo, uniforme o ponderada por demanda; reproduce la de `centralidad.py` con diferencias menores a 10⁻¹². `a_tramos` adjudica cada arco al tramo que recorre (ver abajo) |
| `sensibilidad.py` | A · betweenness exacta sin `highway=busway`; deja la línea base del Hito 1 adjudicada por sentido (`hito1_por_sentido_tramos.parquet`), que usa `borde.py` |
| `borde.py` | C · el área A dentro de un anillo de amortiguamiento; deja también el ranking de intersecciones con anillo y sin busway |
| `vulnerabilidad.py` | B · cierre de tramos: ataque dirigido, adaptativo, al azar y a arterias declaradas |
| `demanda.py` | D · betweenness con cada par pesado por población (WorldPop 2020) |
| `resumen_hito2.py` | cifras de control: ρ por grupo, error de la aproximación del adaptativo, error de muestreo de la eficiencia, diámetro |
| `notebook_hito2.py` | notebook de entrega: muestra cada resultado sin recalcular; se exporta a `entrega/hito2.ipynb` |
| `figuras_hito2.py` | figuras, animación del ataque y variantes de proyección (`entrega/hito2/img/`); la tabla de las diez intersecciones críticas con anillo (`entrega/hito2/top_intersecciones_anillo.csv`) |
| `explorador_datos.py` | datos del explorador web (`entrega/hito2/explorador/`) |

**Adjudicación por sentido.** `centralidad.a_tramos` (Hito 1) suma los dos sentidos de un par
de intersecciones y se los da a la paralela de menor peso. Falla cuando dos paralelas llevan
sentidos distintos: el flujo de un sentido queda en un tramo que no lo admite. El Hito 2 usa
`brandes.a_tramos`, que le da cada arco a la paralela cuyo peso es el del arco. En el grafo del
Hito 1 cambian 24 <!-- CANON: corredores.conteo.readjudicados_hito1_travel_time = 24 --> tramos y ninguno está en el
top-200 (0 <!-- CANON: corredores.conteo.readjudicados_hito1_top200_travel_time = 0 --> por tiempo,
0 <!-- CANON: corredores.conteo.readjudicados_hito1_top200_length = 0 --> por longitud), así que los rankings
críticos del Hito 1 no cambian. Las comparaciones del Hito 2 contra el Hito 1 usan su betweenness recalculada con
este criterio.

### A · Los corredores no dependían del busway

Sin las 59 <!-- CANON: corredores.conteo.aristas_busway = 59 --> aristas busway, la betweenness exacta de tramos
correlaciona 0.989 <!-- CANON: corredores.corr.sin_busway_spearman_tramos_travel_time = 0.989 --> con la del Hito 1 por
tiempo y conserva el 0.930 <!-- CANON: corredores.corr.sin_busway_solape_top_tramos_travel_time = 0.930 --> del top-100. La
precisión@100 contra arterias declaradas queda en 22.0 <!-- CANON: corredores.pct.sin_busway_precision_top_length = 22.0 --> %
por longitud. Por tiempo, su flujo lo absorben la Av. Paseo de la República en superficie (al norte de donde empieza la Vía Expresa) y la Av. Bolivia; por longitud, la Av. Arequipa.

### C · El borde sí cambiaba qué era crítico

Con un anillo de 1500 <!-- CANON: corredores.conteo.anillo_m = 1500 --> m (19084 <!-- CANON: corredores.conteo.nodos_anillo = 19084 -->
intersecciones), el orden general se mantiene (ρ de tramos
0.871 <!-- CANON: corredores.corr.borde_spearman_tramos_travel_time = 0.871 --> por tiempo), pero el top-100 comparte solo el
0.320 <!-- CANON: corredores.corr.borde_solape_top_tramos_travel_time = 0.320 --> con el del Hito 1. Los tramos a menos de
250 m del límite suben 9.2 <!-- CANON: corredores.red.borde_cambio_percentil_cerca_length = 9.2 --> puntos de percentil
por longitud: el recorte los subestimaba. Ese alza mezcla dos efectos: con solo pares interiores
(los dos grafos sin busway) es de 3.3 <!-- CANON: corredores.red.borde_interior_cambio_percentil_cerca_length = 3.3 -->
puntos, así que más de la mitad viene de pares con al menos un extremo en el anillo. El n.º 1 del Hito 1, en la Av. José Gálvez Barrenechea,
cae al puesto 52 <!-- CANON: corredores.conteo.borde_puesto_del_primero_length = 52 --> por longitud: el recorte lo había
vuelto el único paso entre dos partes del área.

La fecha de descarga, la imputación de velocidades y el recorte del subgrafo casi no cuentan: la descarga de noviembre
recortada al área A, frente al Hito 1, correlaciona
0.997 <!-- CANON: corredores.corr.borde_control_descarga_spearman_tramos_travel_time = 0.997 --> por tiempo con un solape
del top-100 de 1.000 <!-- CANON: corredores.corr.borde_control_descarga_solape_top_tramos_travel_time = 1.000 -->.

### B · La red resiste; el ataque adaptativo es el que más la degrada

Sobre la red con anillo, cerrando tramos del área A, la eficiencia global que queda tras 50
cierres por tiempo es:

| Estrategia | Eficiencia (% de la intacta) |
|---|---|
| adaptativa | 90.4 <!-- CANON: corredores.vuln.eficiencia_adaptativo_k50_travel_time = 90.4 --> |
| dirigida | 96.1 <!-- CANON: corredores.vuln.eficiencia_dirigido_k50_travel_time = 96.1 --> |
| arterias declaradas, al azar | 97.3 <!-- CANON: corredores.vuln.eficiencia_arterias_k50_travel_time = 97.3 --> |
| cualquier tramo, al azar | 98.9 <!-- CANON: corredores.vuln.eficiencia_azar_k50_travel_time = 98.9 --> |

Ningún ataque parte el área: el daño es que los viajes se alargan. El dirigido gasta sus cierres
en pocos ejes (los diez primeros son de la Vía Expresa); el adaptativo pasa de corredor en
corredor. La pérdida de eficiencia de un solo cierre solo mide viajes dentro del área A, así que
se compara con la betweenness de prácticamente esos mismos pares (la variante interior de
`demanda.py`, que deja fuera unos pocos destinos interiores ajenos a la componente gigante). La
betweenness distingue una calle crítica de una común (entre tramos al azar, ρ =
0.780 <!-- CANON: corredores.corr.bc_interior_vs_impacto_azar_travel_time = 0.780 -->), pero ordena débilmente a las 200 más
críticas entre sí (dentro del top-200, elegido con la betweenness de todos los pares, ρ =
0.445 <!-- CANON: corredores.corr.bc_interior_vs_impacto_top_travel_time = 0.445 -->; intervalo de 95 % por bootstrap de
0.302 <!-- CANON: corredores.corr.bc_interior_vs_impacto_top_ic95_inf_travel_time = 0.302 --> a
0.580 <!-- CANON: corredores.corr.bc_interior_vs_impacto_top_ic95_sup_travel_time = 0.580 -->, frente a
0.708 <!-- CANON: corredores.corr.bc_interior_vs_impacto_azar_ic95_inf_travel_time = 0.708 -->–0.834 <!-- CANON: corredores.corr.bc_interior_vs_impacto_azar_ic95_sup_travel_time = 0.834 --> al azar).
Con la betweenness de todos los pares, que también cuenta el tránsito entre intersecciones del
anillo, esas ρ son 0.750 <!-- CANON: corredores.corr.bc_vs_impacto_azar_travel_time = 0.750 --> y
0.292 <!-- CANON: corredores.corr.bc_vs_impacto_top_travel_time = 0.292 -->. La correlación de las 400 juntas
(0.791 <!-- CANON: corredores.corr.bc_vs_impacto_individual_travel_time = 0.791 -->) está inflada por mezclar los dos grupos. Sobre el grafo recortado del Hito 1, un solo cierre de
6 <!-- CANON: corredores.conteo.recorte_largo_primero_dirigido_travel_time = 6 --> m bajaba la componente fuerte
gigante del 97.0 <!-- CANON: corredores.vuln.recorte_scc_dirigido_k0_travel_time = 97.0 --> % al
50.7 <!-- CANON: corredores.vuln.recorte_scc_dirigido_k1_travel_time = 50.7 --> %: era el borde, no la red. Por eso
`vulnerabilidad.py` corre por defecto con anillo, y `vulnerabilidad.py recorte` queda solo para
medir ese sesgo.

### D · Demanda

Con cada par pesado por la población residente (WorldPop 2020, 1758278 <!-- CANON: corredores.conteo.poblacion_anillo = 1758278 -->
personas asignadas a intersecciones del grafo con anillo), la betweenness por tiempo casi no cambia:
correlaciona 0.952 <!-- CANON: corredores.corr.demanda_spearman_tramos_travel_time = 0.952 --> con la uniforme y conserva el
0.910 <!-- CANON: corredores.corr.demanda_solape_top_tramos_travel_time = 0.910 --> del top-100.

Lo importante salió al compararla con el Hito 1. Con el anillo, el
79.0 <!-- CANON: corredores.pct.anillo_precision_top_travel_time = 79.0 --> % del top-100 por tiempo **sí** es arteria
declarada, frente al 28.0 <!-- CANON: corredores.pct.precision_top100_travel_time = 28.0 --> % del grafo recortado. Por
longitud, el 43.0 <!-- CANON: corredores.pct.anillo_precision_top_length = 43.0 --> %. El hallazgo del Hito 1 de que "cuatro
de cada cinco tramos críticos no están declarados" era en buena parte un efecto del borde. No es
tránsito de paso entre distritos vecinos: contando solo los pares con los dos extremos dentro del
área A (peso 0 al anillo), la proporción por tiempo es casi la misma,
78.0 <!-- CANON: corredores.pct.anillo_interior_precision_top_travel_time = 78.0 --> % (43.0 <!-- CANON: corredores.pct.anillo_interior_precision_top_length = 43.0 --> % por longitud). Lo que
cambia es que los viajes interiores pueden desviarse por fuera del polígono. Por longitud, con
pares uniformes y anillos de 1 a 1,5 km, más de la mitad del top sigue sin estar declarada.

**Lectura territorial.** Por tiempo, al ponderar por población suben en promedio los tramos de La
Victoria (4.1 <!-- CANON: corredores.red.demanda_cambio_percentil_la_victoria_travel_time = 4.1 --> puntos de percentil;
16243 <!-- CANON: corredores.conteo.densidad_la_victoria = 16243 --> hab/km²), el Cercado
(2.3 <!-- CANON: corredores.red.demanda_cambio_percentil_lima_travel_time = 2.3 -->; 11078 <!-- CANON: corredores.conteo.densidad_lima = 11078 --> hab/km²)
y Surquillo (1.5 <!-- CANON: corredores.red.demanda_cambio_percentil_surquillo_travel_time = 1.5 -->;
17387 <!-- CANON: corredores.conteo.densidad_surquillo = 17387 --> hab/km²), y bajan los de San Isidro
(-5.9 <!-- CANON: corredores.red.demanda_cambio_percentil_san_isidro_travel_time = -5.9 -->; 6494 <!-- CANON: corredores.conteo.densidad_san_isidro = 6494 --> hab/km²)
y Miraflores (-3.3 <!-- CANON: corredores.red.demanda_cambio_percentil_miraflores_travel_time = -3.3 -->;
8236 <!-- CANON: corredores.conteo.densidad_miraflores = 8236 --> hab/km²). El signo sigue la densidad: suben los tres
distritos más densos y bajan los dos menos densos, aunque entre los que suben el orden no es el de
su densidad.

**Ancho del anillo.** La variante de pares interiores, repetida en subgrafos a 500 y 1000 m del
límite: por tiempo, la precisión@100 es 76.0 <!-- CANON: corredores.pct.anillo500_interior_precision_top_travel_time = 76.0 --> % y
78.0 <!-- CANON: corredores.pct.anillo1000_interior_precision_top_travel_time = 78.0 --> %, y el top-100 de 1000 m comparte el
0.990 <!-- CANON: corredores.corr.anillo1000_interior_solape_top_tramos_travel_time = 0.990 --> con el de 1500 m: ya no cambia. Por
longitud es más sensible (56.0 <!-- CANON: corredores.pct.anillo500_interior_precision_top_length = 56.0 --> % y
40.0 <!-- CANON: corredores.pct.anillo1000_interior_precision_top_length = 40.0 --> %; solape de
0.880 <!-- CANON: corredores.corr.anillo1000_interior_solape_top_tramos_length = 0.880 --> entre 1000 y 1500 m).

### Cómo correr el Hito 2

Después de la cadena del Hito 1:

```bash
uv run python experiments/corredores-criticos/sensibilidad.py
uv run python experiments/corredores-criticos/borde.py               # descarga el anillo la primera vez
uv run python experiments/corredores-criticos/vulnerabilidad.py      # anillo (principal)
uv run python experiments/corredores-criticos/vulnerabilidad.py recorte
uv run python experiments/corredores-criticos/demanda.py             # necesita la fuente worldpop_peru_2020
uv run python experiments/corredores-criticos/resumen_hito2.py
uv run python experiments/corredores-criticos/figuras_hito2.py
uv run python experiments/corredores-criticos/explorador_datos.py
uv run --extra geo --extra viz --with nbformat python -m marimo export ipynb \
  experiments/corredores-criticos/notebook_hito2.py --include-outputs \
  -o experiments/corredores-criticos/entrega/hito2.ipynb
```

Las cachés de betweenness con anillo (`borde_bc_anillo_nodos.parquet`, `borde_bc_anillo_tramos.parquet`
y `vulnerabilidad_bc_anillo.parquet`)
se atan al hash del grafo y al criterio de adjudicación (`brandes.ADJUDICACION`), no al código
de `brandes.py` ni de `centralidad.py`: si se cambia ese código, hay que borrarlas a mano. De
la misma manera, `canon` marca como STALE las cifras cuando cambia el script que las emite o sus
insumos, pero no cuando cambia un módulo que el script importa.
`borde_bc_anillo_sin_busway_nodos.parquet` no es caché: `borde.py` lo recalcula en cada corrida.

`borde.py` descarga el anillo de OSM solo si no está en disco. Para reproducir las cifras exactas
hay que partir del mismo GraphML (`area_a_anillo1500_drive.graphml`, con su fecha y hash en el
`.meta.json`). Los datos de `data/silver/corredores-criticos/` y los dos insumos externos vienen en el
anexo de datos del Hito 2 (`anexo-datos-hito2.zip`). La betweenness reparte las fuentes entre núcleos: `INWATCH_PROCESOS=4` limita
cuántos usa.

## Datos

| Fuente (`inwatch.fuentes`) | Qué aporta | Titularidad |
|---|---|---|
| `distritos_limites_area_a` | polígono del área, versionado en el repo | INEI (dato público) |
| red `drive` de OSM | grafo, descargado con osmnx vía Overpass | © OpenStreetMap contributors (ODbL) |
| `transit_stations` | estaciones del Metropolitano y la Línea 1 | infelix — **no viaja en el repo**: viene en el anexo de datos del Hito 2, o apúntala con `INWATCH_FUENTE_TRANSIT_STATIONS` |
| `worldpop_peru_2020` | población residente 2020 por píxel de ~90 m (Hito 2, `demanda.py`) | WorldPop (CC BY 4.0) — **no viaja en el repo**: viene en el anexo de datos del Hito 2 |

## Cómo correrlo

Las cinco etapas, en orden. Cada una deja sus artefactos en
`data/silver/corredores-criticos/` y emite sus cifras al registro.

```bash
uv sync --extra geo --extra viz
uv run fuentes estado        # distritos_limites_area_a sale como `curado`

uv run python experiments/corredores-criticos/loader.py       # grafo, velocidades  (~1 min)
uv run python experiments/corredores-criticos/centralidad.py  # betweenness exacta  (10–30 min)
uv run python experiments/corredores-criticos/capas.py        # estaciones, ranking (~1 min)
uv run python experiments/corredores-criticos/arterias.py     # contraste OSM       (~1 min)
uv run python experiments/corredores-criticos/metricas.py     # métricas globales   (~2 min)

uv run marimo edit experiments/corredores-criticos/notebook.py
```

Para la entrega, el notebook se exporta a `.ipynb` con sus salidas. El resultado está
versionado en [`entrega/hito1.ipynb`](entrega/hito1.ipynb), que se abre en GitHub sin
correr nada:

```bash
uv run --extra geo --extra viz --with nbformat python -m marimo export ipynb \
  experiments/corredores-criticos/notebook.py --include-outputs \
  -o experiments/corredores-criticos/entrega/hito1.ipynb
```

**Sin uv.** El entorno también está en `requirements.txt`, en la raíz, generado desde
`uv.lock` (la CI falla si se desincroniza):

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt nbformat
```

Pide un `python3.12` en el PATH, y no todas las distribuciones lo traen: Fedora 43 viene
con 3.14. Instálalo con `sudo dnf install python3.12`, o con `uv python install 3.12` y
luego `$(uv python find 3.12) -m venv .venv`. La cadena se validó en 3.12.

**En otra máquina** faltan dos insumos que no viajan en el repo: `transit_stations.csv` (para
`capas.py`) y el raster de WorldPop (para `demanda.py`, Hito 2). Los dos vienen en el anexo de
datos del Hito 2 (`anexo-datos-hito2.zip`, que también trae los grafos descargados y los
artefactos intermedios); al descomprimirlo en la raíz del repo quedan en `data/`. Sin el anexo,
se pueden apuntar a mano con `INWATCH_FUENTE_TRANSIT_STATIONS` e
`INWATCH_FUENTE_WORLDPOP_PERU_2020`:

```bash
export INWATCH_FUENTE_TRANSIT_STATIONS=/ruta/a/transit_stations.csv
```

La cadena completa se reprodujo el 2026-09-24 desde un clon limpio en otra máquina (11
núcleos, Ubuntu): el grafo salió con los mismos nodos y aristas, las cifras del registro
coincidieron y el export no dio errores. Solo cambió el conteo del grafo **sin
simplificar**, en 4 nodos, porque OSM se editó en esos 9 días. Por eso el grafo
descargado se guarda en disco con su fecha. **No commitees
`registry/canonical_numbers.json` después de correr en tu máquina**: el GraphML nuevo
tiene otro hash y re-sellaría la procedencia de las cifras sin que haya cambiado
ningún valor.
