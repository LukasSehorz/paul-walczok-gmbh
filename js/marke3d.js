/* Drehende Bildmarke als echtes 3D-Modell (03.12.2026, ueberarbeitet 15.12.2026).
 *
 * Kundenwunsch (Georg Fleischmann, 03.12.): Die Messschraube soll beim Drehen
 * wie eine Messschraube aussehen, "so abstrahiert wie im Logo, aber die Formen
 * wie echt". Vorher war nur der Umriss in die Tiefe gezogen (Bildschichten,
 * pixelig). Jetzt zeichnet WebGL Georgs SOLIDWORKS-Modell (3d-logo.STEP,
 * umgewandelt mit tools/logo-3d/export.py nach assets/3d/marke.bin.gz):
 *   - Koerper hell wie auf dem Patch (#F3F5F8), leicht schattiert;
 *     Flaechen, die sich vom Betrachter wegdrehen, werden blau, und die
 *     Schmalseiten der Buegelplatte sind immer blau (Lukas, 03.12.: von der
 *     Seite war die Marke "viel zu weiss" und "so duenn"; die Platte ist
 *     im Export dafuer verdickt, bis 21.12.2026 auf 10 mm; 21.12.2026,
 *     Kundenwunsch (Word-Dokument vom 16.12.2026): "nur halb so stark wie
 *     jetzt", also 5 mm; Georg zeigt die Marke von der Seite; die Platte
 *     wird dafuer verschoben statt gestreckt, die Kantenrundung bleibt rund),
 *   - blaue Linien (#1F4FD8) an echten Kanten, Silhouetten und Tiefenspruengen,
 *     wie die Ansicht "schattiert mit Kanten" in SOLIDWORKS.
 *
 * 15.12.2026, Kundenwunsch (Word-Dokument vom 10.12.2026): "Die Schraube soll
 * blau umrandet sein, so wie es vorher war, aber bitte 3-dimensional." Vorher
 * = das flache Vektorlogo (assets/img/logo-mark-vektor.svg). Dafuer:
 *   - Linien jetzt mit fester Breite in CSS-Pixeln (bei 72 px hoher Marke:
 *     Aussenlinie 1,0 px, Kanten zwischen Flaechen 0,85 px, Tiefenspruenge
 *     in einer Flaeche wie am Gewinde 0,4 px; mit der Marke skaliert). Vorher
 *     waren die inneren Linien bei Pixeldichte 1 gar nicht da und bei
 *     Pixeldichte 2 nur Haarlinien.
 *   - Linien ueber ein Abstandsfeld statt einer Ja/Nein-Suche im Umkreis:
 *     Rand der Linie weich (keine Treppchen), Linie mittig auf der Kante.
 *   - Am Bolzen werden die Schattenseiten blau gefuellt wie im Vektorlogo
 *     (rechte Seiten der Zylinder, Unterseiten, Gewinde), mit weichem Rand.
 *
 * Durchgaenge: (1) Gruppennummer + Tiefe in eine Textur, (2) Schattierung in
 * eine Textur, (3) Kantenpunkte (Silhouette / innere Kante) aus (1),
 * (4) waagerechter, (5) senkrechter Abstand zum naechsten Kantenpunkt
 * (getrennt, zusammen ein exakter euklidischer Abstand im Umkreis) und dabei
 * Zusammensetzen, (6) nur bei Pixeldichte unter 1,5: Mitteln auf die
 * Zeichenflaeche. Gerechnet wird immer mit 4 Pixeln je CSS-Pixel (bis
 * 15.12.2026: doppelte Pixeldichte, also bei Pixeldichte 1 nur 2), die
 * Anzeige rechnet herunter.
 *
 * Kein Fremdcode, keine Bibliothek. Fehlt WebGL2 oder DecompressionStream,
 * gibt init() null zurueck und die flache Marke bleibt stehen.
 *
 * Test-Schalter (nur fuer Bildschirmfotos): window.__markeR / __markeRs =
 * Breite innere Linie / Aussenlinie in CSS-px bei 72 px Markenhoehe;
 * window.__marke = { pitch, s, y, weg, wego, bolzen, toon, rt } (siehe unten).
 */
(function () {
  'use strict';

  var LINIE = [0x1F / 255, 0x4F / 255, 0xD8 / 255];
  var HELL = [0xF3 / 255, 0xF5 / 255, 0xF8 / 255];
  var SCHATTEN = [0xC4 / 255, 0xCE / 255, 0xE2 / 255];
  var BLAU = [0x4A / 255, 0x74 / 255, 0xE6 / 255];    /* weggedrehte Flaechen */
  var WAND = [0x2B / 255, 0x5B / 255, 0xDF / 255];    /* Schmalseiten der Platte */
  var FUELL = [0x1F / 255, 0x4F / 255, 0xD8 / 255];   /* Schattenflaechen am Bolzen (wie Vektorlogo) */

  /* Die Datei liegt gzip-gepackt. Liefert ein Server sie schon entpackt aus
     (Content-Encoding), fehlt die gzip-Kennung 1f 8b, dann direkt lesen. */
  function laden(url) {
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error('marke3d: ' + r.status);
      return r.arrayBuffer();
    }).then(function (buf) {
      var k = new Uint8Array(buf, 0, 2);
      if (k[0] !== 0x1f || k[1] !== 0x8b) return buf;
      return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    });
  }

  function lesen(buf) {
    var dv = new DataView(buf);
    var nV = dv.getUint32(0, true), nI = dv.getUint32(4, true), scale = dv.getFloat32(8, true);
    var o = 24;
    var pos = new Int16Array(buf, o, nV * 3); o += nV * 6;
    var nrm = new Int8Array(buf, o, nV * 4); o += nV * 4;
    var grp = new Uint16Array(buf.slice(o, o + nV * 2)); o += nV * 2;
    var gross = nV >= 65536;
    var idx = gross ? new Uint32Array(buf.slice(o, o + nI * 4)) : new Uint16Array(buf.slice(o, o + nI * 2));
    var m = { nV: nV, nI: nI, scale: scale, yMitte: 0, pos: new Int16Array(pos), nrm: new Int8Array(nrm), grp: grp, idx: idx, gross: gross };
    bolzenMarkieren(m);
    return m;
  }

  /* Den Bolzen finden (15.12.2026): Das Modell besteht aus zusammenhaengenden
     Teilen (Bolzen, Platte, zwei Spindelseiten, Kleinteile). Der Bolzen ist
     das Teil, das mehr als 10 mm vor/hinter der Mittelebene liegt (er ist
     44 mm dick, alles andere hoechstens 11 mm: die Spindeln; die Platte ist
     seit 21.12.2026 nur noch 5 mm dick, Kundenwunsch (Word-Dokument vom
     16.12.2026)). Seine Knoten bekommen im
     4. Normalenwert -127 (Platte = 127, sonst 0); der Schattierer fuellt
     dort die Schattenseiten blau. Zusammenhang ueber gleiche Lage der Knoten
     (Flaechen teilen im Export keine Knoten). */
  function bolzenMarkieren(m) {
    var n = m.nV, p = m.pos, par = new Int32Array(n), i, k;
    for (i = 0; i < n; i++) par[i] = i;
    function f(x) { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; }
    function u(a, b) { a = f(a); b = f(b); if (a !== b) par[b] = a; }
    var gleich = new Map();
    for (i = 0; i < n; i++) {
      k = (p[i * 3] + 32768) + 65536 * (p[i * 3 + 1] + 32768) + 4294967296 * (p[i * 3 + 2] + 32768);
      var j = gleich.get(k);
      if (j === undefined) gleich.set(k, i); else u(j, i);
    }
    for (i = 0; i < m.nI; i += 3) { u(m.idx[i], m.idx[i + 1]); u(m.idx[i], m.idx[i + 2]); }
    var zMax = new Float32Array(n);
    for (i = 0; i < n; i++) { var r = f(i), z = Math.abs(p[i * 3 + 2]) / 32767 * m.scale; if (z > zMax[r]) zMax[r] = z; }
    for (i = 0; i < n; i++) if (zMax[f(i)] > 10 && m.nrm[i * 4 + 3] === 0) m.nrm[i * 4 + 3] = -127;
  }

  function shader(gl, typ, src) {
    var s = gl.createShader(typ);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  }
  function programm(gl, vs, fs) {
    var p = gl.createProgram();
    gl.attachShader(p, shader(gl, gl.VERTEX_SHADER, vs));
    gl.attachShader(p, shader(gl, gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    return p;
  }

  /* 4x4-Matrizen, spaltenweise wie WebGL */
  function mul(a, b) {
    var r = new Float32Array(16);
    for (var i = 0; i < 4; i++) for (var j = 0; j < 4; j++) {
      var s = 0; for (var k = 0; k < 4; k++) s += a[k * 4 + j] * b[i * 4 + k];
      r[i * 4 + j] = s;
    }
    return r;
  }
  function perspektive(fovy, asp, n, f) {
    var t = 1 / Math.tan(fovy / 2), r = new Float32Array(16);
    r[0] = t / asp; r[5] = t; r[10] = (f + n) / (n - f); r[11] = -1; r[14] = 2 * f * n / (n - f);
    return r;
  }
  function drehY(w) {
    var c = Math.cos(w), s = Math.sin(w), r = new Float32Array(16);
    r[0] = c; r[2] = -s; r[5] = 1; r[8] = s; r[10] = c; r[15] = 1;
    return r;
  }
  function drehX(w) {
    var c = Math.cos(w), s = Math.sin(w), r = new Float32Array(16);
    r[0] = 1; r[5] = c; r[6] = s; r[9] = -s; r[10] = c; r[15] = 1;
    return r;
  }
  function verschieb(x, y, z) {
    var r = new Float32Array(16); r[0] = r[5] = r[10] = r[15] = 1; r[12] = x; r[13] = y; r[14] = z;
    return r;
  }

  /* vZ: lineare Tiefe 0..1 zwischen uNah und uNah+240 mm (Kamera-Abstand) */
  var VS = [
    '#version 300 es',
    'layout(location=0) in vec3 aPos; layout(location=1) in vec4 aNrm; layout(location=2) in float aGrp;',
    'uniform mat4 uMvp; uniform mat4 uMv; uniform mat4 uRot; uniform float uNah;',
    'out vec3 vN; flat out float vG; out float vZ; out float vP; out float vMz;',
    'void main(){ vec4 p = uMvp * vec4(aPos,1.0); gl_Position = p; vN = mat3(uRot) * aNrm.xyz; vG = aGrp;',
    ' vZ = (-(uMv * vec4(aPos,1.0)).z - uNah) / 240.0; vP = aNrm.w; vMz = aNrm.z; }'
  ].join('\n');

  /* Durchgang 1: Gruppe (r,g) und Tiefe (b,a) */
  var FS_ID = [
    '#version 300 es', 'precision highp float;',
    'flat in float vG; in vec3 vN; in float vZ; out vec4 o;',
    'void main(){ float g = vG + 1.0; float d = floor(clamp(vZ,0.0,1.0)*65535.0);',
    ' o = vec4(mod(g,256.0)/255.0, floor(g/256.0)/255.0, mod(d,256.0)/255.0, floor(d/256.0)/255.0); }'
  ].join('\n');

  /* Durchgang 2: helle Schattierung; weggedrehte Flaechen und die
     Schmalseiten der Platte blau. Am Bolzen (vP < -0.5) werden die
     Schattenseiten blau gefuellt wie im Vektorlogo: Licht von links oben,
     unter der Schwelle uToon blau, weicher Uebergang ueber gut einen Pixel
     (fwidth), damit der Rand nicht treppt. */
  var FS_SH = [
    '#version 300 es', 'precision highp float;',
    'in vec3 vN; flat in float vG; in float vZ; in float vP; in float vMz;',
    'uniform vec3 uHell; uniform vec3 uSchatten; uniform vec3 uBlau; uniform vec3 uWand; uniform vec3 uFuell;',
    'uniform float uWeg; uniform float uWegO; uniform float uBolzen; uniform float uToon; out vec4 o;',
    'void main(){ vec3 n = normalize(vN); if(!gl_FrontFacing) n = -n;',
    ' vec3 l = normalize(vec3(-0.35, 0.5, 0.8));',
    ' float d = clamp(dot(n,l),0.0,1.0); float f = 0.2*smoothstep(-0.2,1.0,n.z) + 0.8*d;',
    ' vec3 c = mix(uSchatten, uHell, clamp(0.15+0.95*f,0.0,1.0));',
    ' float weg = 1.0 - smoothstep(0.10, uWegO, abs(n.z));',
    ' if(vP < -0.5){',
    '   float dl = dot(n,l); float w = max(fwidth(dl), 1e-4) * 0.75;',
    '   float s = 1.0 - smoothstep(uToon - w, uToon + w, dl);',
    '   c = mix(c, uFuell, s * uBolzen);',
    ' } else c = mix(c, uBlau, weg * uWeg);',
    ' if(vP > 0.5 && abs(vMz) < 0.5) c = mix(uWand * 0.80, uWand, d);',
    ' o = vec4(c, 1.0); }'
  ].join('\n');

  var VS_QUAD = '#version 300 es\nlayout(location=0) in vec2 aP; out vec2 vUv; void main(){ vUv = aP*0.5+0.5; gl_Position = vec4(aP,0.0,1.0); }';

  var LIES = [
    'vec2 lies(ivec2 q){ vec4 t = texelFetch(uId, q, 0); float g = floor(t.r*255.0+0.5) + 256.0*floor(t.g*255.0+0.5);',
    '  float d = (floor(t.b*255.0+0.5) + 256.0*floor(t.a*255.0+0.5))/65535.0; return vec2(g, d); }'
  ].join('\n');

  /* Durchgang 3: Kantenpunkte. r = Silhouette (Objekt neben Hintergrund),
     g = innere Kante (andere Flaechengruppe), b = Tiefensprung > uDz in
     derselben Gruppe (Gewinde, Raendel): duenner, sonst laeuft das Gewinde zu.
     Beide Seiten einer Kante werden markiert, die Linie liegt mittig. */
  var FS_SAAT = [
    '#version 300 es', 'precision highp float;',
    'uniform sampler2D uId; uniform float uDz; out vec4 o;', LIES,
    'void main(){',
    ' ivec2 q = ivec2(gl_FragCoord.xy); ivec2 gr = textureSize(uId, 0) - 1; vec2 c = lies(q); float s = 0.0, k = 0.0, t = 0.0;',
    ' ivec2 N[4] = ivec2[4](ivec2(1,0), ivec2(-1,0), ivec2(0,1), ivec2(0,-1));',
    ' for(int i=0;i<4;i++){ vec2 n = lies(clamp(q + N[i], ivec2(0), gr));',
    '   if((c.x == 0.0) != (n.x == 0.0)) s = 1.0;',
    '   else if(c.x > 0.0 && n.x != c.x) k = 1.0;',
    '   else if(c.x > 0.0 && abs(n.y - c.y) > uDz) t = 1.0; }',
    ' o = vec4(s, k, t, 1.0); }'
  ].join('\n');

  /* Durchgang 4: waagerechter Abstand (in Pixeln) zum naechsten Kantenpunkt
     je Art, bis uRad; 255 = keiner. */
  var FS_H = [
    '#version 300 es', 'precision highp float;',
    'uniform sampler2D uSaat; uniform int uRad; out vec4 o;',
    'void main(){ ivec2 q = ivec2(gl_FragCoord.xy); int wmax = textureSize(uSaat, 0).x - 1; float ds = 255.0, dk = 255.0, dt = 255.0;',
    ' for(int x=-16;x<=16;x++){ if(abs(x) > uRad) continue; int xx = q.x + x; if(xx < 0 || xx > wmax) continue;',
    '   vec4 t = texelFetch(uSaat, ivec2(xx, q.y), 0); float a = float(abs(x));',
    '   if(t.r > 0.5) ds = min(ds, a); if(t.g > 0.5) dk = min(dk, a); if(t.b > 0.5) dt = min(dt, a); }',
    ' o = vec4(ds/255.0, dk/255.0, dt/255.0, 1.0); }'
  ].join('\n');

  /* Durchgang 5: senkrecht dazu (ergibt den echten Abstand im Umkreis),
     Linie mit weichem Rand, Zusammensetzen. uHs/uHk = halbe Linienbreite
     minus ein halber Pixel (die Kantenpunkte liegen je einen halben Pixel
     neben der Kante). */
  var FS_V = [
    '#version 300 es', 'precision highp float;',
    'uniform sampler2D uHor; uniform sampler2D uSh; uniform sampler2D uId; uniform int uRad;',
    'uniform float uHs; uniform float uHk; uniform float uHt; uniform vec3 uLinie; uniform int uVormult; out vec4 o;',
    'void main(){ ivec2 q = ivec2(gl_FragCoord.xy); int hmax = textureSize(uHor, 0).y - 1; float ds = 1e6, dk = 1e6, dt = 1e6;',
    ' for(int y=-16;y<=16;y++){ if(abs(y) > uRad) continue; int yy = q.y + y; if(yy < 0 || yy > hmax) continue;',
    '   vec4 t = texelFetch(uHor, ivec2(q.x, yy), 0); float b = float(y*y);',
    '   float hs = t.r*255.0, hk = t.g*255.0, ht = t.b*255.0;',
    '   if(hs < 254.5) ds = min(ds, hs*hs + b); if(hk < 254.5) dk = min(dk, hk*hk + b); if(ht < 254.5) dt = min(dt, ht*ht + b); }',
    ' ds = sqrt(ds); dk = sqrt(dk); dt = sqrt(dt);',
    ' float as = clamp(uHs + 0.5 - ds, 0.0, 1.0);',
    ' float ak = max(clamp(uHk + 0.5 - dk, 0.0, 1.0), clamp(uHt + 0.5 - dt, 0.0, 1.0));',
    ' vec4 id = texelFetch(uId, q, 0); bool obj = (id.r + id.g) > 0.0;',
    ' vec4 c = obj ? vec4(texelFetch(uSh, q, 0).rgb, 1.0) : vec4(0.0);',
    ' if(obj) c.rgb = mix(c.rgb, uLinie, ak);',
    ' c = mix(c, vec4(uLinie, 1.0), as);',     /* Aussenlinie, auch ueber den Hintergrund */
    ' if(uVormult == 1){ o = c; return; }',      /* Zwischenstand fuer Durchgang 6 */
    ' o = c.a > 0.0 ? vec4(c.rgb / c.a, c.a) : vec4(0.0); }'   /* Zeichenflaeche ohne vormultipliertes Alpha */
  ].join('\n');

  /* Durchgang 6 (nur bei Pixeldichte unter 1,5): je 2 x 2 Pixel mitteln.
     Gerechnet wird immer mit 4 Pixeln je CSS-Pixel; bei Pixeldichte 1 hat
     die Zeichenflaeche 2 je CSS-Pixel, den Rest rechnet der Browser
     herunter. Sonst flimmert das feine Gewinde (Moire). */
  var FS_BOX = [
    '#version 300 es', 'precision highp float;',
    'uniform sampler2D uBild; out vec4 o;',
    'void main(){ ivec2 q = ivec2(gl_FragCoord.xy) * 2; vec4 c = vec4(0.0);',
    ' for(int y=0;y<2;y++) for(int x=0;x<2;x++) c += texelFetch(uBild, q + ivec2(x,y), 0);',
    ' c *= 0.25; o = c.a > 0.0 ? vec4(c.rgb / c.a, c.a) : vec4(0.0); }'
  ].join('\n');

  function init(el, url) {
    if (!window.DecompressionStream || !window.WebGL2RenderingContext) return Promise.resolve(null);
    var canvas = document.createElement('canvas');
    canvas.className = 'mark__3d';
    var gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: false, antialias: false, preserveDrawingBuffer: false });
    if (!gl) return Promise.resolve(null);

    return laden(url).then(function (buf) {
      var m = lesen(buf);
      var pId = programm(gl, VS, FS_ID), pSh = programm(gl, VS, FS_SH);
      var pSaat = programm(gl, VS_QUAD, FS_SAAT), pH = programm(gl, VS_QUAD, FS_H), pV = programm(gl, VS_QUAD, FS_V);
      var pBox = programm(gl, VS_QUAD, FS_BOX);

      var vao = gl.createVertexArray(); gl.bindVertexArray(vao);
      function puffer(daten, loc, n, typ, norm) {
        var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, daten, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, typ, norm, 0, 0);
      }
      puffer(m.pos, 0, 3, gl.SHORT, true);
      var nb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, nb); gl.bufferData(gl.ARRAY_BUFFER, m.nrm, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.BYTE, true, 4, 0);
      puffer(new Float32Array(m.grp), 2, 1, gl.FLOAT, false);
      var ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, m.idx, gl.STATIC_DRAW);
      var idxTyp = m.gross ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT;

      var qvao = gl.createVertexArray(); gl.bindVertexArray(qvao);
      var qb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, qb);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.bindVertexArray(null);

      /* W x H = Zeichenflaeche, Wi x Hi = Rechenaufloesung (4 je CSS-Pixel),
         F = Wi / W (1 oder 2) */
      var W = 0, H = 0, Wi = 0, Hi = 0, F = 1, ziele = null, winkel = 0, cssW = 0, cssH = 0;
      function ziel(tiefe) {
        var t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, Wi, Hi, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        var fb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
        var rb = null;
        if (tiefe) {
          rb = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, rb);
          gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, Wi, Hi);
          gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb);
        }
        return { t: t, fb: fb, rb: rb };
      }
      /* Lage: Die Marke (Patch) ist 139,02 x 89,82 Einheiten gross, die
         Drehachse (Mittelachse des Bolzens) liegt bei 41,19 % der Breite.
         Georgs Modell hat dieselben Masse in mm (links 56, rechts 79 von der
         Achse). Beim Drehen schwenkt der lange Arm bis 79 mm auf die andere
         Seite, deshalb ist die Zeichenflaeche breiter als der Logo-Kasten
         und reicht links ueber ihn hinaus (wie vorher die CSS-Drehung).
         Linienbreiten (15.12.2026) in CSS-Pixeln bei 72 px hoher Marke; sie
         wachsen und schrumpfen mit der Marke (Faktor 0,75 bis 1,5), sind aber
         bei jeder Pixeldichte gleich breit. Zum Vergleich: im Vektorlogo ist
         die Aussenlinie 0,8 Einheiten = 0,65 px bei 72 px Hoehe. */
      var NEIGUNG = 8, ZOOM = 1.12, HOEHE = 0, LINIE_INNEN = 0.85, LINIE_AUSSEN = 1.0, LINIE_TIEFE = 0.4;
      var BOLZEN = 1, TOON = 0.25;   /* Deckkraft und Lichtschwelle der blauen Schattenflaechen am Bolzen */
      var MARKE_B = 139.02, MARKE_H = 89.82, ACHSE = 0.4119, RAND = 86;
      var mmPx = 1, achsePx = 0;
      function groesse() {
        var r = el.getBoundingClientRect();
        if (!r.width || !r.height) return false;
        mmPx = r.width / MARKE_B;
        achsePx = r.width * ACHSE;
        var cw = 2 * RAND * mmPx, ch = r.height;
        canvas.style.position = 'absolute';
        canvas.style.left = (achsePx - RAND * mmPx) + 'px';
        canvas.style.top = '0px';
        canvas.style.width = cw + 'px';
        canvas.style.height = ch + 'px';
        var f = (window.devicePixelRatio || 1) < 1.5 ? 2 : 1;
        var w = Math.round(cw * 4 / f), h = Math.round(ch * 4 / f);
        if (w === W && h === H && f === F) return true;
        if (ziele) ziele.forEach(function (z) { gl.deleteTexture(z.t); gl.deleteFramebuffer(z.fb); if (z.rb) gl.deleteRenderbuffer(z.rb); });
        W = w; H = h; F = f; Wi = W * F; Hi = H * F; cssW = cw; cssH = ch;
        canvas.width = W; canvas.height = H;
        /* Gruppe/Tiefe, Schattierung, Kantenpunkte, waagerecht, Zwischenbild */
        ziele = [ziel(true), ziel(true), ziel(false), ziel(false)];
        if (F > 1) ziele.push(ziel(false));
        return true;
      }

      function flaeche(p, z) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, z ? z.fb : null);
        if (z) gl.viewport(0, 0, Wi, Hi); else gl.viewport(0, 0, W, H);
        gl.useProgram(p);
        gl.bindVertexArray(qvao);
        return p;
      }
      function tex(p, name, einheit, z) {
        gl.activeTexture(gl.TEXTURE0 + einheit); gl.bindTexture(gl.TEXTURE_2D, z.t);
        gl.uniform1i(gl.getUniformLocation(p, name), einheit);
      }

      /* Kamera: lange Brennweite, damit die Frontansicht fast wie die
         flache Marke aussieht. Rechnen in mm: Modell-Einheit * m.scale. */
      function zeichnen() {
        if (!groesse()) return;
        var asp = Wi / Hi, fov = 0.16;
        var halbH = (cssH / 2) / mmPx;                 /* halbe Hoehe in mm */
        var dist = halbH / Math.tan(fov / 2);
        var proj = perspektive(fov, asp, dist - 120, dist + 120);
        var rot = drehY(winkel * Math.PI / 180);
        var skal = new Float32Array(16); skal[0] = skal[5] = skal[10] = m.scale; skal[15] = 1;
        /* Modell senkrecht in die Mitte des Kastens (Hoehe 75,7 mm in 89,82) */
        var T = window.__marke || {};
        var neig = drehX((T.pitch != null ? T.pitch : NEIGUNG) * Math.PI / 180);
        var zus = (T.s != null ? T.s : ZOOM), dy = (T.y != null ? T.y : HOEHE);
        skal[0] = skal[5] = skal[10] = m.scale * zus;
        var mv = mul(verschieb(0, dy, -dist), mul(neig, mul(rot, skal)));
        rot = mul(neig, rot);
        var mvp = mul(proj, mv);

        gl.bindVertexArray(vao);
        gl.enable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE);
        [[pId, 0], [pSh, 1]].forEach(function (pz) {
          var p = pz[0];
          gl.bindFramebuffer(gl.FRAMEBUFFER, ziele[pz[1]].fb); gl.viewport(0, 0, Wi, Hi);
          gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
          gl.useProgram(p);
          gl.uniformMatrix4fv(gl.getUniformLocation(p, 'uMvp'), false, mvp);
          gl.uniformMatrix4fv(gl.getUniformLocation(p, 'uMv'), false, mv);
          gl.uniformMatrix4fv(gl.getUniformLocation(p, 'uRot'), false, rot);
          gl.uniform1f(gl.getUniformLocation(p, 'uNah'), dist - 120);
          if (p === pSh) {
            gl.uniform3fv(gl.getUniformLocation(p, 'uHell'), HELL);
            gl.uniform3fv(gl.getUniformLocation(p, 'uSchatten'), SCHATTEN);
            gl.uniform3fv(gl.getUniformLocation(p, 'uBlau'), BLAU);
            gl.uniform3fv(gl.getUniformLocation(p, 'uWand'), WAND);
            gl.uniform3fv(gl.getUniformLocation(p, 'uFuell'), FUELL);
            gl.uniform1f(gl.getUniformLocation(p, 'uWeg'), T.weg != null ? T.weg : 0.95);
            gl.uniform1f(gl.getUniformLocation(p, 'uWegO'), T.wego != null ? T.wego : 0.95);
            gl.uniform1f(gl.getUniformLocation(p, 'uBolzen'), T.bolzen != null ? T.bolzen : BOLZEN);
            gl.uniform1f(gl.getUniformLocation(p, 'uToon'), T.toon != null ? T.toon : TOON);
          }
          gl.drawElements(gl.TRIANGLES, m.nI, idxTyp, 0);
        });
        gl.disable(gl.DEPTH_TEST);

        /* Linienbreiten in Pixel der Rechenaufloesung */
        var ss = Wi / cssW, gr = Math.max(0.75, Math.min(1.5, cssH / 72));
        var wI = (window.__markeR || LINIE_INNEN) * gr * ss, wS = (window.__markeRs || LINIE_AUSSEN) * gr * ss;
        var wT = (T.rt != null ? T.rt : LINIE_TIEFE) * gr * ss;
        var hI = Math.max(0, wI / 2 - 0.5), hS = Math.max(0, wS / 2 - 0.5), hT = Math.max(0, wT / 2 - 0.5);
        var rad = Math.min(16, Math.ceil(Math.max(hI, hS) + 1));
        /* Tiefensprung: 1 mm, aber mindestens drei Pixelbreiten (sonst
           zoegen steil weggedrehte Zylinderflaechen bei grober Aufloesung
           Linien, bei feiner nicht). Tiefe ist auf 240 mm normiert. */
        var dz = Math.max(1.0, 3 / (ss * mmPx)) / 240;

        var p = flaeche(pSaat, ziele[2]);
        tex(p, 'uId', 0, ziele[0]);
        gl.uniform1f(gl.getUniformLocation(p, 'uDz'), dz);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

        p = flaeche(pH, ziele[3]);
        tex(p, 'uSaat', 0, ziele[2]);
        gl.uniform1i(gl.getUniformLocation(p, 'uRad'), rad);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

        p = flaeche(pV, F > 1 ? ziele[4] : null);
        gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
        gl.uniform1i(gl.getUniformLocation(p, 'uVormult'), F > 1 ? 1 : 0);
        tex(p, 'uHor', 0, ziele[3]);
        tex(p, 'uSh', 1, ziele[1]);
        tex(p, 'uId', 2, ziele[0]);
        gl.uniform1i(gl.getUniformLocation(p, 'uRad'), rad);
        gl.uniform1f(gl.getUniformLocation(p, 'uHs'), hS);
        gl.uniform1f(gl.getUniformLocation(p, 'uHk'), hI);
        gl.uniform1f(gl.getUniformLocation(p, 'uHt'), hT);
        gl.uniform3fv(gl.getUniformLocation(p, 'uLinie'), LINIE);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        if (F > 1) {
          p = flaeche(pBox, null);
          gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
          tex(p, 'uBild', 0, ziele[4]);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        }
        gl.bindVertexArray(null);
      }

      el.appendChild(canvas);
      zeichnen();
      window.addEventListener('resize', zeichnen, { passive: true });
      return {
        canvas: canvas,
        setAngle: function (g) { if (g !== winkel) { winkel = g; zeichnen(); } },
        draw: zeichnen
      };
    });
  }

  window.Marke3D = { init: init };
})();
