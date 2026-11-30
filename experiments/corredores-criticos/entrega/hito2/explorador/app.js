(() => {
  'use strict';

  const RAMPA_AZUL = [
    '#cde2fb',
    '#b7d3f6',
    '#9ec5f4',
    '#86b6ef',
    '#6da7ec',
    '#5598e7',
    '#3987e5',
    '#2a78d6',
    '#256abf',
    '#1c5cab',
    '#184f95',
    '#104281',
    '#0d366b'
  ];

  const PALETA = {
    fondo: '#fcfcfb',
    tinta: '#0b0b0b',
    tintaSec: '#52514e',
    gris: '#898781',
    rejilla: '#e1e0d9',
    anillo: '#dfded7',
    naranja: '#eb6834',
    azulOscuro: '#0d366b',
    azulMedio: '#2a78d6',
    azulClaro: '#b7d3f6'
  };

  const TIPOS_VIA = {
    motorway: 'Autopista (motorway)',
    motorway_link: 'Enlace de autopista (motorway_link)',
    trunk: 'Vía troncal / expresa (trunk)',
    trunk_link: 'Enlace troncal (trunk_link)',
    primary: 'Vía primaria (primary)',
    primary_link: 'Enlace primario (primary_link)',
    secondary: 'Vía secundaria (secondary)',
    secondary_link: 'Enlace secundario (secondary_link)',
    tertiary: 'Vía terciaria (tertiary)',
    tertiary_link: 'Enlace terciario (tertiary_link)',
    residential: 'Calle residencial (residential)',
    living_street: 'Calle de convivencia (living_street)',
    unclassified: 'Vía local (unclassified)',
    busway: 'Corredor exclusivo de bus (busway)',
    service: 'Vía de servicio (service)'
  };

  const FPS_ANIMACION = 6;
  const INTERVALO_MS = 1000 / FPS_ANIMACION;

  const estado = {
    peso: 'travel_time',
    capa: 'uni',
    estrategia: 'dirigido',
    k: 0,
    mostrarRecorte: false,
    reproduciendo: false,
    tramoHover: null,
    punteroX: 20,
    punteroY: 20,
    reducirMovimiento: false
  };

  const datos = {
    resumen: null,
    curvas: null,
    limite: null,
    tramosAnillo: [],
    tramosInterior: [],
    cierresPorClave: {}
  };

  // Caché de geometría proyectada y rejilla espacial para respuesta fluida
  const vistaMapa = {
    ancho: 0,
    alto: 0,
    dpr: 1,
    proyeccion: null,
    celdaPx: 28,
    columnas: 0,
    filas: 0,
    rejilla: []
  };

  let temporizadorReproduccion = null;
  let rafPulso = null;
  let inicioPulso = 0;

  // Referencias al DOM
  const dom = {};

  function capturarDom() {
    dom.estadoCarga = document.getElementById('estado-carga');
    dom.resumenContexto = document.getElementById('resumen-contexto');
    dom.etiquetaCapaMapa = document.getElementById('etiqueta-capa-mapa');
    dom.etiquetaPesoCifras = document.getElementById('etiqueta-peso-cifras');

    dom.contenedorMapa = document.getElementById('contenedor-mapa');
    dom.canvasBase = document.getElementById('mapa-base');
    dom.canvasActivo = document.getElementById('mapa-activo');
    dom.insigniaPasoMapa = document.getElementById('insignia-paso-mapa');
    dom.escalaTexto = document.getElementById('escala-texto');
    dom.escalaLinea = document.getElementById('escala-linea');
    dom.tooltip = document.getElementById('tooltip-tramo');
    dom.barraRampaAzul = document.getElementById('barra-rampa-azul');

    dom.btnReproducir = document.getElementById('btn-reproducir');
    dom.iconoReproducir = document.getElementById('icono-reproducir');
    dom.textoReproducir = document.getElementById('texto-reproducir');
    dom.sliderK = document.getElementById('slider-k');
    dom.valorK = document.getElementById('valor-k');
    dom.eficienciaActual = document.getElementById('eficiencia-actual');
    dom.detalleUltimoCierre = document.getElementById('detalle-ultimo-cierre');

    dom.cifraAzar = document.getElementById('cifra-azar');
    dom.cifraArterias = document.getElementById('cifra-arterias');
    dom.cifraDirigido = document.getElementById('cifra-dirigido');
    dom.cifraAdaptativo = document.getElementById('cifra-adaptativo');
    dom.cifraRhoTop = document.getElementById('cifra-rho-top');
    dom.cifraRhoAzar = document.getElementById('cifra-rho-azar');
    dom.tarjetaDirigido = document.getElementById('tarjeta-dirigido');
    dom.tarjetaAdaptativo = document.getElementById('tarjeta-adaptativo');

    dom.toggleRecorte = document.getElementById('toggle-recorte');
    dom.notaRecorte = document.getElementById('nota-recorte');
    dom.notaRecorteExtra = document.getElementById('nota-recorte-extra');
    dom.leyendaRecorte = document.getElementById('leyenda-recorte');
    dom.contenedorCurvas = document.getElementById('contenedor-curvas');
    dom.svgCurvas = document.getElementById('grafico-curvas');
  }

  // Formateo numérico en español (coma decimal, espacio fino de miles)
  function aComaDecimal(textoONumero, decimales = null) {
    if (textoONumero === null || textoONumero === undefined) return '—';
    if (typeof textoONumero === 'number') {
      const texto = decimales !== null ? textoONumero.toFixed(decimales) : String(textoONumero);
      return texto.replace('.', ',');
    }
    return String(textoONumero).replace('.', ',');
  }

  function formatearEnteroMiles(valorTexto) {
    const num = Number(valorTexto);
    if (!Number.isFinite(num)) return String(valorTexto);
    return Math.round(num)
      .toString()
      .replace(/\B(?=(\d{3})+(?!\d))/g, '\u202f');
  }

  function construirLeyendaRampa() {
    const frag = document.createDocumentFragment();
    for (const color of RAMPA_AZUL) {
      const celda = document.createElement('span');
      celda.style.backgroundColor = color;
      frag.appendChild(celda);
    }
    for (const percentil of [50, 90, 99]) {
      const marca = document.createElement('span');
      marca.className = 'marca-rampa';
      marca.style.left = `${posicionRampa(percentil) * 100}%`;
      marca.textContent = `p${aComaDecimal(percentil)}`;
      frag.appendChild(marca);
    }
    dom.barraRampaAzul.replaceChildren(frag);
  }

  function normalizarLineasWgs84(geometria) {
    if (!geometria) return [];
    if (geometria.type === 'LineString') {
      return [geometria.coordinates];
    }
    if (geometria.type === 'MultiLineString') {
      return geometria.coordinates;
    }
    return [];
  }

  function posicionRampa(percentil) {
    const p = Math.max(0, Math.min(100, Number(percentil) || 0));
    // Concentrar el contraste y el grosor en la cola alta del percentil.
    return Math.pow(p / 100, 6);
  }

  function indiceRampa(percentil) {
    return Math.min(RAMPA_AZUL.length - 1, Math.floor(posicionRampa(percentil) * RAMPA_AZUL.length));
  }

  function grosorPorIndice(idx) {
    const t = idx / (RAMPA_AZUL.length - 1);
    return 0.65 + Math.pow(t, 1.55) * 2.25;
  }

  function prepararTramos(geojson) {
    const clavesAtaque = [
      'dirigido_travel_time',
      'adaptativo_travel_time',
      'dirigido_length',
      'adaptativo_length'
    ];
    for (const c of clavesAtaque) {
      datos.cierresPorClave[c] = [];
    }

    for (const feature of geojson.features) {
      const props = feature.properties || {};
      const partesWgs = normalizarLineasWgs84(feature.geometry);
      if (partesWgs.length === 0) continue;

      if (!props.interior) {
        datos.tramosAnillo.push({
          partesWgs,
          partesPx: null
        });
        continue;
      }

      const tramo = {
        nombre: typeof props.name === 'string' && props.name.trim() !== '' ? props.name.trim() : 'sin nombre',
        highway: props.highway || '',
        uni_travel_time: Number(props.uni_travel_time) || 0,
        dem_travel_time: Number(props.dem_travel_time) || 0,
        uni_length: Number(props.uni_length) || 0,
        dem_length: Number(props.dem_length) || 0,
        dirigido_travel_time: props.dirigido_travel_time !== null && props.dirigido_travel_time !== undefined ? Math.round(Number(props.dirigido_travel_time)) : null,
        adaptativo_travel_time: props.adaptativo_travel_time !== null && props.adaptativo_travel_time !== undefined ? Math.round(Number(props.adaptativo_travel_time)) : null,
        dirigido_length: props.dirigido_length !== null && props.dirigido_length !== undefined ? Math.round(Number(props.dirigido_length)) : null,
        adaptativo_length: props.adaptativo_length !== null && props.adaptativo_length !== undefined ? Math.round(Number(props.adaptativo_length)) : null,
        partesWgs,
        partesPx: null,
        bbox: [0, 0, 0, 0]
      };

      datos.tramosInterior.push(tramo);

      for (const clave of clavesAtaque) {
        if (tramo[clave] !== null) {
          datos.cierresPorClave[clave].push(tramo);
        }
      }
    }

    for (const clave of clavesAtaque) {
      datos.cierresPorClave[clave].sort((a, b) => a[clave] - b[clave]);
    }
  }

  function actualizarResumenCabecera() {
    const r = datos.resumen;
    if (!r) return;
    const anilloKm = aComaDecimal(Number(r['conteo.anillo_m']) / 1000, 1);
    dom.resumenContexto.textContent =
      `Área A: ${aComaDecimal(r['area.km2'])} km² · ` +
      `${formatearEnteroMiles(datos.tramosInterior.length)} tramos interiores en el mapa ` +
      `(${formatearEnteroMiles(r['conteo.nodos_anillo'])} nodos con el anillo de ${anilloKm} km · ` +
      `${formatearEnteroMiles(r['conteo.fuentes_od'])} fuentes origen-destino).`;
  }

  // Proyección Mercator ajustada al polígono de Área A con margen para el anillo
  function recalcularProyeccionYCoordenadas() {
    if (!datos.limite) return;
    const rect = dom.contenedorMapa.getBoundingClientRect();
    const ancho = Math.max(200, Math.round(rect.width));
    const alto = Math.max(200, Math.round(rect.height));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    vistaMapa.ancho = ancho;
    vistaMapa.alto = alto;
    vistaMapa.dpr = dpr;

    for (const canvas of [dom.canvasBase, dom.canvasActivo]) {
      canvas.width = Math.round(ancho * dpr);
      canvas.height = Math.round(alto * dpr);
    }

    const margenX = Math.round(ancho * 0.105);
    const margenY = Math.round(alto * 0.105);
    const proyeccion = d3.geoMercator().fitExtent(
      [
        [margenX, margenY],
        [ancho - margenX, alto - margenY]
      ],
      datos.limite
    );
    vistaMapa.proyeccion = proyeccion;

    // Pre-proyectar anillo
    for (const tramo of datos.tramosAnillo) {
      tramo.partesPx = tramo.partesWgs.map((linea) => {
        const coords = new Float32Array(linea.length * 2);
        for (let i = 0; i < linea.length; i++) {
          const p = proyeccion(linea[i]);
          coords[i * 2] = p[0];
          coords[i * 2 + 1] = p[1];
        }
        return coords;
      });
    }

    // Pre-proyectar interior + armar rejilla espacial para tooltip inmediato
    const celda = vistaMapa.celdaPx;
    const cols = Math.max(1, Math.ceil(ancho / celda));
    const filas = Math.max(1, Math.ceil(alto / celda));
    vistaMapa.columnas = cols;
    vistaMapa.filas = filas;
    const rejilla = Array.from({ length: cols * filas }, () => []);

    for (const tramo of datos.tramosInterior) {
      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;

      tramo.partesPx = tramo.partesWgs.map((linea) => {
        const coords = new Float32Array(linea.length * 2);
        for (let i = 0; i < linea.length; i++) {
          const p = proyeccion(linea[i]);
          const x = p[0];
          const y = p[1];
          coords[i * 2] = x;
          coords[i * 2 + 1] = y;
          if (x < minX) minX = x;
          if (y < minY) minY = y;
          if (x > maxX) maxX = x;
          if (y > maxY) maxY = y;
        }
        return coords;
      });

      tramo.bbox[0] = minX;
      tramo.bbox[1] = minY;
      tramo.bbox[2] = maxX;
      tramo.bbox[3] = maxY;

      const pad = 8;
      const c0 = Math.max(0, Math.floor((minX - pad) / celda));
      const c1 = Math.min(cols - 1, Math.floor((maxX + pad) / celda));
      const f0 = Math.max(0, Math.floor((minY - pad) / celda));
      const f1 = Math.min(filas - 1, Math.floor((maxY + pad) / celda));

      for (let f = f0; f <= f1; f++) {
        const offset = f * cols;
        for (let c = c0; c <= c1; c++) {
          rejilla[offset + c].push(tramo);
        }
      }
    }

    vistaMapa.rejilla = rejilla;
    actualizarBarraEscala();
  }

  function actualizarBarraEscala() {
    const { proyeccion, ancho, alto } = vistaMapa;
    if (!proyeccion) return;

    const cx = ancho / 2;
    const cy = alto / 2;
    const p1 = proyeccion.invert([cx - 50, cy]);
    const p2 = proyeccion.invert([cx + 50, cy]);
    if (!p1 || !p2) return;

    const rad = d3.geoDistance(p1, p2);
    const kmPor100Px = rad * 6371.0088;
    if (!(kmPor100Px > 0)) return;

    const pxPorKm = 100 / kmPor100Px;
    const candidatosKm = [0.5, 1, 2, 3, 5];
    let elegidoKm = 2;
    for (const km of candidatosKm) {
      const px = km * pxPorKm;
      elegidoKm = km;
      if (px >= 52 && px <= 110) break;
    }

    const anchoBarra = Math.round(elegidoKm * pxPorKm);
    dom.escalaLinea.style.width = `${anchoBarra}px`;
    dom.escalaTexto.textContent = `${aComaDecimal(elegidoKm)} km`;
  }

  function trazarPartesEnContexto(ctx, partesPx) {
    for (let p = 0; p < partesPx.length; p++) {
      const coords = partesPx[p];
      if (coords.length < 4) continue;
      ctx.moveTo(coords[0], coords[1]);
      for (let i = 2; i < coords.length; i += 2) {
        ctx.lineTo(coords[i], coords[i + 1]);
      }
    }
  }

  // Dibuja el mapa base (anillo + betweenness interior + límite Área A).
  // Solo se ejecuta al cambiar peso/capa o redimensionar, NO al mover k.
  function dibujarMapaBase() {
    if (!vistaMapa.proyeccion) return;
    const { ancho, alto, dpr, proyeccion } = vistaMapa;
    const ctx = dom.canvasBase.getContext('2d');

    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = PALETA.fondo;
    ctx.fillRect(0, 0, ancho, alto);

    // 1. Anillo exterior en gris muy claro
    ctx.beginPath();
    for (let i = 0; i < datos.tramosAnillo.length; i++) {
      trazarPartesEnContexto(ctx, datos.tramosAnillo[i].partesPx);
    }
    ctx.strokeStyle = PALETA.anillo;
    ctx.lineWidth = 0.75;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.stroke();

    // 2. Tramos interiores agrupados por los 13 escalones de percentil (bajo -> alto encima)
    const claveCapa = `${estado.capa}_${estado.peso}`;
    const cubetas = Array.from({ length: RAMPA_AZUL.length }, () => []);

    for (let i = 0; i < datos.tramosInterior.length; i++) {
      const tramo = datos.tramosInterior[i];
      const idx = indiceRampa(tramo[claveCapa]);
      cubetas[idx].push(tramo);
    }

    for (let b = 0; b < cubetas.length; b++) {
      const lista = cubetas[b];
      if (lista.length === 0) continue;
      ctx.beginPath();
      for (let i = 0; i < lista.length; i++) {
        trazarPartesEnContexto(ctx, lista[i].partesPx);
      }
      ctx.strokeStyle = RAMPA_AZUL[b];
      ctx.lineWidth = grosorPorIndice(b);
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.stroke();
    }

    // 3. Límite del Área A como línea punteada oscura
    const geoPath = d3.geoPath(proyeccion, ctx);
    ctx.beginPath();
    geoPath(datos.limite);
    ctx.strokeStyle = PALETA.tinta;
    ctx.lineWidth = 1.35;
    ctx.setLineDash([5, 4]);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.restore();
  }

  // Dibuja únicamente los tramos cerrados (<= k), el pulso del último cerrado y el hover.
  function dibujarCapaActiva(fasePulso = 0) {
    if (!vistaMapa.proyeccion) return;
    const { ancho, alto, dpr } = vistaMapa;
    const ctx = dom.canvasActivo.getContext('2d');

    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, ancho, alto);

    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    // Resaltado del tramo bajo el cursor (si existe)
    if (estado.tramoHover && estado.tramoHover.partesPx) {
      ctx.beginPath();
      trazarPartesEnContexto(ctx, estado.tramoHover.partesPx);
      ctx.strokeStyle = PALETA.fondo;
      ctx.lineWidth = 5.5;
      ctx.stroke();

      ctx.beginPath();
      trazarPartesEnContexto(ctx, estado.tramoHover.partesPx);
      ctx.strokeStyle = PALETA.tinta;
      ctx.lineWidth = 3.1;
      ctx.stroke();
    }

    // Tramos cerrados hasta el paso k en naranja #eb6834 encima de todo
    if (estado.k > 0) {
      const claveAtaque = `${estado.estrategia}_${estado.peso}`;
      const listaCierres = datos.cierresPorClave[claveAtaque] || [];
      const previos = [];
      const ultimos = [];

      for (let i = 0; i < listaCierres.length; i++) {
        const t = listaCierres[i];
        const paso = t[claveAtaque];
        if (paso > estado.k) break;
        if (paso === estado.k) {
          ultimos.push(t);
        } else {
          previos.push(t);
        }
      }

      if (previos.length > 0) {
        ctx.beginPath();
        for (const t of previos) trazarPartesEnContexto(ctx, t.partesPx);
        ctx.strokeStyle = PALETA.fondo;
        ctx.lineWidth = 5.2;
        ctx.stroke();

        ctx.beginPath();
        for (const t of previos) trazarPartesEnContexto(ctx, t.partesPx);
        ctx.strokeStyle = PALETA.naranja;
        ctx.lineWidth = 3.3;
        ctx.stroke();
      }

      if (ultimos.length > 0) {
        // Pulso suave (o mayor grosor fijo si prefers-reduced-motion está activo)
        const onda = estado.reducirMovimiento ? 0.5 : 0.5 - 0.5 * Math.cos(fasePulso * Math.PI * 2);

        ctx.save();
        ctx.beginPath();
        for (const t of ultimos) trazarPartesEnContexto(ctx, t.partesPx);
        ctx.strokeStyle = PALETA.naranja;
        ctx.globalAlpha = estado.reducirMovimiento ? 0.28 : 0.42 - onda * 0.24;
        ctx.lineWidth = estado.reducirMovimiento ? 9.5 : 7.5 + onda * 6.5;
        ctx.stroke();
        ctx.restore();

        ctx.beginPath();
        for (const t of ultimos) trazarPartesEnContexto(ctx, t.partesPx);
        ctx.strokeStyle = PALETA.fondo;
        ctx.lineWidth = 6.8;
        ctx.stroke();

        ctx.beginPath();
        for (const t of ultimos) trazarPartesEnContexto(ctx, t.partesPx);
        ctx.strokeStyle = PALETA.naranja;
        ctx.lineWidth = 4.8;
        ctx.stroke();
      }
    }

    ctx.restore();
  }

  function gestionarPulsoContinuo() {
    if (rafPulso !== null) {
      cancelAnimationFrame(rafPulso);
      rafPulso = null;
    }

    if (estado.k === 0 || estado.reducirMovimiento) {
      dibujarCapaActiva(0);
      return;
    }

    inicioPulso = performance.now();
    const animar = (ahora) => {
      if (estado.k === 0 || estado.reducirMovimiento) {
        rafPulso = null;
        dibujarCapaActiva(0);
        return;
      }
      const ciclo = ((ahora - inicioPulso) % 1600) / 1600;
      dibujarCapaActiva(ciclo);
      rafPulso = requestAnimationFrame(animar);
    };
    rafPulso = requestAnimationFrame(animar);
  }

  // Búsqueda espacial de tramo interior más cercano al puntero
  function distanciaCuadradaPuntoSegmento(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    if (dx === 0 && dy === 0) {
      const ex = px - x1;
      const ey = py - y1;
      return ex * ex + ey * ey;
    }
    const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)));
    const projX = x1 + t * dx;
    const projY = y1 + t * dy;
    const ex = px - projX;
    const ey = py - projY;
    return ex * ex + ey * ey;
  }

  function buscarTramoInteriorEnPunto(x, y, toleranciaPx = 9) {
    const { celdaPx, columnas, filas, rejilla } = vistaMapa;
    if (!rejilla.length) return null;

    const col = Math.floor(x / celdaPx);
    const fila = Math.floor(y / celdaPx);
    if (col < 0 || col >= columnas || fila < 0 || fila >= filas) return null;

    const candidatos = rejilla[fila * columnas + col];
    const maxDist2 = toleranciaPx * toleranciaPx;
    let mejorTramo = null;
    let mejorDist2 = maxDist2;

    for (let i = 0; i < candidatos.length; i++) {
      const t = candidatos[i];
      const [minX, minY, maxX, maxY] = t.bbox;
      if (x < minX - toleranciaPx || x > maxX + toleranciaPx || y < minY - toleranciaPx || y > maxY + toleranciaPx) {
        continue;
      }

      for (let p = 0; p < t.partesPx.length; p++) {
        const coords = t.partesPx[p];
        for (let j = 0; j < coords.length - 2; j += 2) {
          const d2 = distanciaCuadradaPuntoSegmento(
            x,
            y,
            coords[j],
            coords[j + 1],
            coords[j + 2],
            coords[j + 3]
          );
          if (d2 <= mejorDist2) {
            mejorDist2 = d2;
            mejorTramo = t;
          }
        }
      }
    }

    return mejorTramo;
  }

  function mostrarTooltip(tramo, x, y) {
    if (!tramo) {
      dom.tooltip.hidden = true;
      return;
    }

    const claveCapa = `${estado.capa}_${estado.peso}`;
    const claveAtaque = `${estado.estrategia}_${estado.peso}`;
    const percentil = aComaDecimal(tramo[claveCapa], 1);
    const pasoAtaque = tramo[claveAtaque];
    const tipoVia = TIPOS_VIA[tramo.highway] || tramo.highway || 'sin clasificar';

    const contenedor = document.createDocumentFragment();

    const elNombre = document.createElement('p');
    elNombre.className = 'tooltip-nombre';
    elNombre.textContent = tramo.nombre;
    contenedor.appendChild(elNombre);

    const elTipo = document.createElement('p');
    elTipo.className = 'tooltip-meta';
    elTipo.textContent = `Tipo de vía: ${tipoVia}`;
    contenedor.appendChild(elTipo);

    const elPct = document.createElement('p');
    elPct.className = 'tooltip-meta';
    elPct.textContent = `Percentil actual: ${percentil}`;
    contenedor.appendChild(elPct);

    if (pasoAtaque !== null) {
      const elAtaque = document.createElement('p');
      elAtaque.className = 'tooltip-ataque';
      if (pasoAtaque <= estado.k) {
        const punto = document.createElement('span');
        punto.className = 'tooltip-punto-naranja';
        punto.setAttribute('aria-hidden', 'true');
        elAtaque.appendChild(punto);
      }
      elAtaque.appendChild(document.createTextNode(`Se cierra en el paso ${pasoAtaque}`));
      contenedor.appendChild(elAtaque);
    }

    dom.tooltip.replaceChildren(contenedor);
    dom.tooltip.hidden = false;

    const anchoMapa = vistaMapa.ancho;
    const altoMapa = vistaMapa.alto;
    const rectTooltip = dom.tooltip.getBoundingClientRect();
    const w = rectTooltip.width || 220;
    const h = rectTooltip.height || 84;

    let posX = x + 14;
    let posY = y + 14;
    if (posX + w + 8 > anchoMapa) posX = x - w - 12;
    if (posY + h + 8 > altoMapa) posY = y - h - 12;
    posX = Math.max(8, Math.min(posX, anchoMapa - w - 8));
    posY = Math.max(8, Math.min(posY, altoMapa - h - 8));

    dom.tooltip.style.left = `${Math.round(posX)}px`;
    dom.tooltip.style.top = `${Math.round(posY)}px`;
  }

  // Tarjetas y etiquetas sincronizadas con resumen.json y el paso k
  function actualizarTarjetasYTextos() {
    const r = datos.resumen;
    if (!r || !datos.curvas) return;

    const p = estado.peso;
    const nombrePeso = p === 'travel_time' ? 'Tiempo de viaje' : 'Longitud';
    const nombreCapa = estado.capa === 'uni' ? 'Pares uniformes' : 'Ponderado por población';
    const nombreEstrategia = estado.estrategia === 'dirigido' ? 'Dirigido' : 'Adaptativo';

    dom.etiquetaCapaMapa.textContent = `${nombreCapa} · ${nombrePeso}`;
    dom.etiquetaPesoCifras.textContent = nombrePeso;

    dom.cifraAzar.textContent = `${aComaDecimal(r[`vuln.eficiencia_azar_k50_${p}`])} %`;
    dom.cifraArterias.textContent = `${aComaDecimal(r[`vuln.eficiencia_arterias_k50_${p}`])} %`;
    dom.cifraDirigido.textContent = `${aComaDecimal(r[`vuln.eficiencia_dirigido_k50_${p}`])} %`;
    dom.cifraAdaptativo.textContent = `${aComaDecimal(r[`vuln.eficiencia_adaptativo_k50_${p}`])} %`;
    dom.cifraRhoTop.textContent = aComaDecimal(r[`corr.bc_interior_vs_impacto_top_${p}`]);
    dom.cifraRhoAzar.textContent = aComaDecimal(r[`corr.bc_interior_vs_impacto_azar_${p}`]);

    dom.tarjetaDirigido.classList.toggle('tarjeta-activa', estado.estrategia === 'dirigido');
    dom.tarjetaAdaptativo.classList.toggle('tarjeta-activa', estado.estrategia === 'adaptativo');

    // Nota de grafo recortado con cifra oficial de solape en el borde
    const solapeBorde = r[`corr.borde_solape_top_tramos_${p}`];
    dom.notaRecorte.hidden = !estado.mostrarRecorte;
    dom.leyendaRecorte.hidden = !estado.mostrarRecorte;
    dom.notaRecorteExtra.textContent = solapeBorde
      ? ` (el solape de los tramos top con y sin anillo cae a ${aComaDecimal(solapeBorde)})`
      : '';

    actualizarLecturasPasoK(nombreEstrategia);
  }

  function actualizarLecturasPasoK(nombreEstrategia = null) {
    if (!datos.curvas) return;
    const etiquetaEst = nombreEstrategia || (estado.estrategia === 'dirigido' ? 'Dirigido' : 'Adaptativo');
    const serieActiva = datos.curvas[estado.peso][estado.estrategia];
    const efActual = serieActiva[estado.k];

    dom.valorK.textContent = String(estado.k);
    dom.sliderK.value = String(estado.k);
    dom.eficienciaActual.textContent = `${aComaDecimal(efActual, 1)} %`;

    if (estado.k === 0) {
      dom.insigniaPasoMapa.textContent = 'Red intacta (k = 0)';
      dom.detalleUltimoCierre.textContent =
        'Paso k = 0: ningún tramo cerrado (eficiencia al 100,0 % de la red intacta).';
    } else {
      const claveAtaque = `${estado.estrategia}_${estado.peso}`;
      const lista = datos.cierresPorClave[claveAtaque] || [];
      const recienCerrados = lista.filter((t) => t[claveAtaque] === estado.k);
      const nombreTramo = recienCerrados.length > 0 ? recienCerrados[0].nombre : 'sin nombre';

      dom.insigniaPasoMapa.textContent = `k = ${estado.k} · ${etiquetaEst}: ${nombreTramo}`;
      dom.detalleUltimoCierre.textContent =
        `Paso ${estado.k} (${etiquetaEst.toLowerCase()}): se cierra «${nombreTramo}» · eficiencia en ${aComaDecimal(efActual, 2)} %.`;
    }
  }

  // Gráfico D3 de curvas de eficiencia global
  const grafico = {
    inicializado: false,
    escalaX: null,
    escalaY: null,
    lineaK: null,
    puntoK: null,
    haloPuntoK: null,
    etiquetaPuntoK: null,
    anchoInterior: 0
  };

  function dibujarGraficoCurvas() {
    if (!datos.curvas) return;

    const rect = dom.contenedorCurvas.getBoundingClientRect();
    const ancho = Math.max(260, Math.round(rect.width));
    const alto = Math.max(220, Math.round(rect.height));

    const margen = { arriba: 16, derecha: 18, abajo: 36, izquierda: 44 };
    const w = Math.max(120, ancho - margen.izquierda - margen.derecha);
    const h = Math.max(120, alto - margen.arriba - margen.abajo);
    grafico.anchoInterior = w;

    const svg = d3.select(dom.svgCurvas);
    svg.attr('viewBox', `0 0 ${ancho} ${alto}`);
    svg.selectAll('*').remove();

    const seriePeso = datos.curvas[estado.peso];
    const indices = d3.range(0, 51);

    const x = d3.scaleLinear().domain([0, 50]).range([0, w]);
    const y = d3.scaleLinear().domain([55, 101]).range([h, 0]);
    grafico.escalaX = x;
    grafico.escalaY = y;

    const g = svg.append('g').attr('transform', `translate(${margen.izquierda},${margen.arriba})`);

    // Rejilla horizontal y vertical ligera
    const ticksY = [60, 70, 80, 90, 100];
    g.append('g')
      .attr('aria-hidden', 'true')
      .selectAll('line')
      .data(ticksY)
      .join('line')
      .attr('x1', 0)
      .attr('x2', w)
      .attr('y1', (d) => y(d))
      .attr('y2', (d) => y(d))
      .attr('stroke', PALETA.rejilla)
      .attr('stroke-width', 1);

    const generadorArea = (objBanda) =>
      d3
        .area()
        .x((i) => x(i))
        .y0((i) => y(objBanda.p05[i]))
        .y1((i) => y(objBanda.p95[i]))(indices);

    const generadorLinea = (arreglo) =>
      d3
        .line()
        .x((i) => x(i))
        .y((i) => y(arreglo[i]))(indices);

    // 1. Banda gris (p05-p95) + mediana para "al azar"
    g.append('path')
      .attr('d', generadorArea(seriePeso.azar))
      .attr('fill', PALETA.gris)
      .attr('fill-opacity', 0.2);

    g.append('path')
      .attr('d', generadorLinea(seriePeso.azar.p50))
      .attr('fill', 'none')
      .attr('stroke', PALETA.gris)
      .attr('stroke-width', 1.6);

    // 2. Banda azul clara (p05-p95) + línea discontinua para "arterias declaradas"
    g.append('path')
      .attr('d', generadorArea(seriePeso.arterias))
      .attr('fill', PALETA.azulClaro)
      .attr('fill-opacity', 0.5);

    g.append('path')
      .attr('d', generadorLinea(seriePeso.arterias.p50))
      .attr('fill', 'none')
      .attr('stroke', PALETA.azulMedio)
      .attr('stroke-width', 1.8)
      .attr('stroke-dasharray', '5,3');

    // 3. Línea gruesa azul oscuro para "dirigido"
    g.append('path')
      .attr('d', generadorLinea(seriePeso.dirigido))
      .attr('fill', 'none')
      .attr('stroke', PALETA.azulOscuro)
      .attr('stroke-width', 2.7)
      .attr('stroke-linejoin', 'round')
      .attr('stroke-linecap', 'round');

    // 4. Línea gruesa negra para "adaptativo"
    g.append('path')
      .attr('d', generadorLinea(seriePeso.adaptativo))
      .attr('fill', 'none')
      .attr('stroke', PALETA.tinta)
      .attr('stroke-width', 2.7)
      .attr('stroke-linejoin', 'round')
      .attr('stroke-linecap', 'round');

    // 5. Curva opcional recorte_dirigido en gris punteado (con halo claro para ser visible sobre dirigido)
    if (estado.mostrarRecorte && Array.isArray(seriePeso.recorte_dirigido)) {
      const rutaRecorte = generadorLinea(seriePeso.recorte_dirigido);
      g.append('path')
        .attr('d', rutaRecorte)
        .attr('fill', 'none')
        .attr('stroke', PALETA.fondo)
        .attr('stroke-width', 3.4)
        .attr('stroke-dasharray', '1.5,5.5')
        .attr('stroke-linecap', 'round');

      g.append('path')
        .attr('d', rutaRecorte)
        .attr('fill', 'none')
        .attr('stroke', PALETA.gris)
        .attr('stroke-width', 2.4)
        .attr('stroke-dasharray', '1.5,5.5')
        .attr('stroke-linecap', 'round');
    }

    // Ejes
    const ejeX = d3.axisBottom(x).ticks(5).tickSizeOuter(0);
    const ejeY = d3
      .axisLeft(y)
      .tickValues(ticksY)
      .tickFormat((d) => `${d} %`)
      .tickSizeOuter(0);

    const gx = g
      .append('g')
      .attr('transform', `translate(0,${h})`)
      .call(ejeX);
    gx.select('.domain').attr('stroke', PALETA.rejilla);
    gx.selectAll('line').attr('stroke', PALETA.rejilla);
    gx.selectAll('text')
      .attr('fill', PALETA.tintaSec)
      .style('font-size', '11px')
      .style('font-family', 'inherit');

    const gy = g.append('g').call(ejeY);
    gy.select('.domain').remove();
    gy.selectAll('line').remove();
    gy.selectAll('text')
      .attr('fill', PALETA.tintaSec)
      .style('font-size', '11px')
      .style('font-family', 'inherit');

    g.append('text')
      .attr('x', w / 2)
      .attr('y', h + 31)
      .attr('text-anchor', 'middle')
      .attr('fill', PALETA.tintaSec)
      .style('font-size', '11.5px')
      .text('Tramos cerrados (k)');

    // Marcador sincronizado del paso k sobre la estrategia elegida
    grafico.lineaK = g
      .append('line')
      .attr('y1', 0)
      .attr('y2', h)
      .attr('stroke', PALETA.gris)
      .attr('stroke-width', 1.2)
      .attr('stroke-dasharray', '3,3');

    grafico.haloPuntoK = g
      .append('circle')
      .attr('r', 7)
      .attr('fill', PALETA.naranja)
      .attr('fill-opacity', 0.22);

    grafico.puntoK = g
      .append('circle')
      .attr('r', 4.6)
      .attr('stroke', PALETA.fondo)
      .attr('stroke-width', 1.6);

    grafico.etiquetaPuntoK = g
      .append('text')
      .attr('dy', -10)
      .style('font-size', '11px')
      .style('font-weight', '600')
      .style('font-variant-numeric', 'tabular-nums')
      .attr('fill', PALETA.tinta);

    // Superficie interactiva para seleccionar k directamente desde el gráfico
    const actualizarDesdePuntero = (evento) => {
      const [mx] = d3.pointer(evento, g.node());
      const nuevoK = Math.max(0, Math.min(50, Math.round(x.invert(mx))));
      if (nuevoK !== estado.k) {
        detenerReproduccion();
        fijarPasoK(nuevoK);
      }
    };

    let arrastrandoGrafico = false;
    g.append('rect')
      .attr('width', w)
      .attr('height', h)
      .attr('fill', 'transparent')
      .on('pointerdown', (evento) => {
        arrastrandoGrafico = true;
        evento.currentTarget.setPointerCapture(evento.pointerId);
        actualizarDesdePuntero(evento);
      })
      .on('pointermove', (evento) => {
        if (arrastrandoGrafico) actualizarDesdePuntero(evento);
      })
      .on('pointerup pointercancel', () => {
        arrastrandoGrafico = false;
      });

    grafico.inicializado = true;
    actualizarMarcadorCurvaK();
  }

  function actualizarMarcadorCurvaK() {
    if (!grafico.inicializado || !datos.curvas) return;
    const { escalaX, escalaY, anchoInterior } = grafico;
    const serie = datos.curvas[estado.peso][estado.estrategia];
    const valorY = serie[estado.k];
    const cx = escalaX(estado.k);
    const cy = escalaY(valorY);

    const colorPunto = estado.k > 0 ? PALETA.naranja : (estado.estrategia === 'dirigido' ? PALETA.azulOscuro : PALETA.tinta);

    grafico.lineaK.attr('x1', cx).attr('x2', cx);
    grafico.haloPuntoK
      .attr('cx', cx)
      .attr('cy', cy)
      .attr('display', estado.k > 0 ? null : 'none');
    grafico.puntoK
      .attr('cx', cx)
      .attr('cy', cy)
      .attr('fill', colorPunto);

    const ancla = cx > anchoInterior - 58 ? 'end' : cx < 42 ? 'start' : 'middle';
    grafico.etiquetaPuntoK
      .attr('x', cx)
      .attr('y', Math.max(12, cy))
      .attr('text-anchor', ancla)
      .text(`k=${estado.k}: ${aComaDecimal(valorY, 1)} %`);
  }

  // Cambio rápido de k: solo actualiza marcador SVG, lecturas y capa activa del canvas
  function fijarPasoK(nuevoK) {
    estado.k = Math.max(0, Math.min(50, Number(nuevoK) || 0));
    actualizarLecturasPasoK();
    actualizarMarcadorCurvaK();
    if (estado.tramoHover && !dom.tooltip.hidden) {
      mostrarTooltip(estado.tramoHover, estado.punteroX, estado.punteroY);
    }
    gestionarPulsoContinuo();
  }

  // Reproducción a ~6 cuadros por segundo
  function iniciarReproduccion() {
    if (estado.reproduciendo) return;
    if (estado.k >= 50) {
      fijarPasoK(0);
    }
    estado.reproduciendo = true;
    dom.btnReproducir.setAttribute('aria-pressed', 'true');
    dom.iconoReproducir.textContent = '❚❚';
    dom.textoReproducir.textContent = 'Pausa';

    temporizadorReproduccion = window.setInterval(() => {
      if (estado.k >= 50) {
        detenerReproduccion();
        return;
      }
      fijarPasoK(estado.k + 1);
      if (estado.k >= 50) {
        detenerReproduccion();
      }
    }, INTERVALO_MS);
  }

  function detenerReproduccion() {
    if (temporizadorReproduccion !== null) {
      clearInterval(temporizadorReproduccion);
      temporizadorReproduccion = null;
    }
    estado.reproduciendo = false;
    dom.btnReproducir.setAttribute('aria-pressed', 'false');
    dom.iconoReproducir.textContent = '▶';
    dom.textoReproducir.textContent = 'Reproducir';
  }

  function enlazarEventos() {
    // Preferencia de movimiento reducido
    const mediaMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    estado.reducirMovimiento = mediaMotion.matches;
    mediaMotion.addEventListener('change', (e) => {
      estado.reducirMovimiento = e.matches;
      if (estado.reducirMovimiento && estado.reproduciendo) {
        detenerReproduccion();
      }
      gestionarPulsoContinuo();
    });

    // Selector de peso
    document.querySelectorAll('input[name="peso"]').forEach((radio) => {
      radio.addEventListener('change', (e) => {
        if (!e.target.checked) return;
        estado.peso = e.target.value;
        actualizarTarjetasYTextos();
        dibujarMapaBase();
        dibujarGraficoCurvas();
        gestionarPulsoContinuo();
      });
    });

    // Selector de capa de betweenness
    document.querySelectorAll('input[name="capa"]').forEach((radio) => {
      radio.addEventListener('change', (e) => {
        if (!e.target.checked) return;
        estado.capa = e.target.value;
        actualizarTarjetasYTextos();
        dibujarMapaBase();
        dibujarCapaActiva(0);
      });
    });

    // Selector de estrategia de ataque
    document.querySelectorAll('input[name="estrategia"]').forEach((radio) => {
      radio.addEventListener('change', (e) => {
        if (!e.target.checked) return;
        estado.estrategia = e.target.value;
        actualizarTarjetasYTextos();
        actualizarMarcadorCurvaK();
        gestionarPulsoContinuo();
      });
    });

    // Deslizador k
    dom.sliderK.addEventListener('input', (e) => {
      detenerReproduccion();
      fijarPasoK(Number(e.target.value));
    });

    // Botón reproducir / pausa
    dom.btnReproducir.addEventListener('click', () => {
      if (estado.reproduciendo) {
        detenerReproduccion();
      } else {
        iniciarReproduccion();
      }
    });

    // Interruptor mostrar grafo recortado
    dom.toggleRecorte.addEventListener('change', (e) => {
      estado.mostrarRecorte = e.target.checked;
      actualizarTarjetasYTextos();
      dibujarGraficoCurvas();
    });

    // Hover y toque sobre tramos interiores en el mapa
    const inspeccionarEnMapa = (e) => {
      const rect = dom.canvasActivo.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      estado.punteroX = x;
      estado.punteroY = y;
      const tolerancia = e.pointerType === 'touch' ? 16 : 9;
      const tramo = buscarTramoInteriorEnPunto(x, y, tolerancia);

      if (tramo !== estado.tramoHover) {
        estado.tramoHover = tramo;
        if (estado.k === 0 || estado.reducirMovimiento) {
          dibujarCapaActiva(0);
        }
      }

      if (tramo) {
        dom.canvasActivo.style.cursor = 'pointer';
        mostrarTooltip(tramo, x, y);
      } else {
        dom.canvasActivo.style.cursor = 'crosshair';
        dom.tooltip.hidden = true;
      }
    };

    dom.canvasActivo.addEventListener('pointermove', inspeccionarEnMapa);
    dom.canvasActivo.addEventListener('pointerdown', inspeccionarEnMapa);

    dom.canvasActivo.addEventListener('pointerleave', () => {
      if (estado.tramoHover !== null) {
        estado.tramoHover = null;
        if (estado.k === 0 || estado.reducirMovimiento) {
          dibujarCapaActiva(0);
        }
      }
      dom.tooltip.hidden = true;
    });

    // Redimensionamiento fluido mediante ResizeObserver
    let rafResize = null;
    const observador = new ResizeObserver(() => {
      if (rafResize !== null) cancelAnimationFrame(rafResize);
      rafResize = requestAnimationFrame(() => {
        rafResize = null;
        if (!datos.limite) return;
        recalcularProyeccionYCoordenadas();
        dibujarMapaBase();
        dibujarCapaActiva(0);
        dibujarGraficoCurvas();
      });
    });

    observador.observe(dom.contenedorMapa);
    observador.observe(dom.contenedorCurvas);
  }

  async function inicializar() {
    capturarDom();
    construirLeyendaRampa();
    enlazarEventos();

    try {
      const [resumen, curvas, limite, tramos] = await Promise.all([
        d3.json('datos/resumen.json', {cache: "no-cache"}),
        d3.json('datos/curvas.json', {cache: "no-cache"}),
        d3.json('datos/limite.geojson', {cache: "no-cache"}),
        d3.json('datos/tramos.geojson', {cache: "no-cache"})
      ]);

      datos.resumen = resumen;
      datos.curvas = curvas;
      datos.limite = limite;
      prepararTramos(tramos);

      dom.estadoCarga.hidden = true;

      actualizarResumenCabecera();
      actualizarTarjetasYTextos();
      recalcularProyeccionYCoordenadas();
      dibujarMapaBase();
      dibujarCapaActiva(0);
      dibujarGraficoCurvas();
    } catch (err) {
      console.error('Error al cargar los datos locales:', err);
      dom.estadoCarga.hidden = false;
      dom.estadoCarga.classList.add('error');
      dom.estadoCarga.textContent =
        'No se pudieron cargar los archivos de datos/. Abre esta carpeta con un servidor estático (por ejemplo: python3 -m http.server).';
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', inicializar);
  } else {
    inicializar();
  }
})();
