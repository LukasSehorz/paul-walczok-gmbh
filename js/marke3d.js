/* Drehende Bildmarke als echtes 3D-Modell (03.12.2026).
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
 *     im Export dafuer auf 10 mm verdickt),
 *   - blaue Linien (#1F4FD8) an echten Kanten, Silhouetten und Tiefensprüngen,
 *     wie die Ansicht "schattiert mit Kanten" in SOLIDWORKS.
 * Drei Durchgaenge: (1) Gruppennummer + Tiefe in eine Textur, (2) Schattierung
 * in eine Textur, (3) Zusammensetzen: Linie, wo im Umkreis eine andere Gruppe,
 * der Hintergrund oder ein Tiefensprung liegt. Gerechnet wird in doppelter
 * Aufloesung, die Anzeige rechnet herunter (glatte Linien).
 *
 * Kein Fremdcode, keine Bibliothek. Fehlt WebGL2 oder DecompressionStream,
 * gibt init() null zurueck und die flache Marke bleibt stehen.
 */
(function () {
  'use strict';

  var LINIE = [0x1F / 255, 0x4F / 255, 0xD8 / 255];
  var HELL = [0xF3 / 255, 0xF5 / 255, 0xF8 / 255];
  var SCHATTEN = [0xC4 / 255, 0xCE / 255, 0xE2 / 255];
  var BLAU = [0x4A / 255, 0x74 / 255, 0xE6 / 255];    /* weggedrehte Flaechen */
  var WAND = [0x2B / 255, 0x5B / 255, 0xDF / 255];    /* Schmalseiten der Platte */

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
    return { nV: nV, nI: nI, scale: scale, yMitte: 0, pos: new Int16Array(pos), nrm: new Int8Array(nrm), grp: grp, idx: idx, gross: gross };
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

  var VS = [
    '#version 300 es',
    'layout(location=0) in vec3 aPos; layout(location=1) in vec4 aNrm; layout(location=2) in float aGrp;',
    'uniform mat4 uMvp; uniform mat4 uRot;',
    'out vec3 vN; flat out float vG; out float vZ; out float vP; out float vMz;',
    'void main(){ vec4 p = uMvp * vec4(aPos,1.0); gl_Position = p; vN = mat3(uRot) * aNrm.xyz; vG = aGrp; vZ = p.z / p.w; vP = aNrm.w; vMz = aNrm.z; }'
  ].join('\n');

  /* Durchgang 1: Gruppe (r,g) und Tiefe (b,a) */
  var FS_ID = [
    '#version 300 es', 'precision highp float;',
    'flat in float vG; in vec3 vN; in float vZ; out vec4 o;',
    'void main(){ float g = vG + 1.0; float d = clamp(vZ*0.5+0.5,0.0,1.0)*65535.0;',
    ' o = vec4(mod(g,256.0)/255.0, floor(g/256.0)/255.0, mod(d,256.0)/255.0, floor(d/256.0)/255.0); }'
  ].join('\n');

  /* Durchgang 2: helle Schattierung; weggedrehte Flaechen und die
     Schmalseiten der Platte blau */
  var FS_SH = [
    '#version 300 es', 'precision highp float;',
    'in vec3 vN; flat in float vG; in float vZ; in float vP; in float vMz;',
    'uniform vec3 uHell; uniform vec3 uSchatten; uniform vec3 uBlau; uniform vec3 uWand; uniform float uWeg; uniform float uWegO; out vec4 o;',
    'void main(){ vec3 n = normalize(vN); if(!gl_FrontFacing) n = -n;',
    ' vec3 l = normalize(vec3(-0.35, 0.5, 0.8));',
    ' float d = clamp(dot(n,l),0.0,1.0); float f = 0.2*smoothstep(-0.2,1.0,n.z) + 0.8*d;',
    ' vec3 c = mix(uSchatten, uHell, clamp(0.15+0.95*f,0.0,1.0));',
    ' float weg = 1.0 - smoothstep(0.10, uWegO, abs(n.z));',
    ' c = mix(c, uBlau, weg * uWeg);',
    ' if(vP > 0.5 && abs(vMz) < 0.5) c = mix(uWand * 0.80, uWand, d);',
    ' o = vec4(c, 1.0); }'
  ].join('\n');

  var VS_QUAD = '#version 300 es\nlayout(location=0) in vec2 aP; out vec2 vUv; void main(){ vUv = aP*0.5+0.5; gl_Position = vec4(aP,0.0,1.0); }';

  /* Durchgang 3: Linien suchen und zusammensetzen */
  var FS_MIX = [
    '#version 300 es', 'precision highp float;',
    'in vec2 vUv; uniform sampler2D uId; uniform sampler2D uSh; uniform vec2 uPx; uniform float uR; uniform float uRs; uniform float uDz; uniform vec3 uLinie; out vec4 o;',
    'vec3 lies(vec2 uv){ vec4 t = texture(uId, uv); float g = floor(t.r*255.0+0.5) + 256.0*floor(t.g*255.0+0.5);',
    '  float d = (floor(t.b*255.0+0.5) + 256.0*floor(t.a*255.0+0.5))/65535.0; return vec3(g, d, 0.0); }',
    'void main(){',
    ' vec3 c = lies(vUv); float kante = 0.0;',
    ' for(int y=-5;y<=5;y++) for(int x=-5;x<=5;x++){',
    '   vec2 d = vec2(float(x),float(y)); float r = length(d); if(r > max(uR,uRs)) continue;',
    '   vec3 n = lies(vUv + d*uPx);',
    '   if(n.x != c.x){',
    '     if(c.x == 0.0 || n.x == 0.0){ if(r <= uRs) kante = 1.0; }',  /* Silhouette: kraeftiger, wie die Aussenlinie des Patches */
    '     else if(r > uR) {}',
    '     else if(n.y <= c.y + 1e-6) kante = 1.0;',     /* innere Kante: nur die hintere Seite zeichnet */
    '     else if(r <= uR*0.5) kante = 1.0;',
    '   } else if(c.x > 0.0 && r <= uR && abs(n.y - c.y) > uDz) kante = 1.0;',
    ' }',
    ' if(kante > 0.5){ o = vec4(uLinie, 1.0); return; }',
    ' if(c.x == 0.0){ o = vec4(0.0); return; }',
    ' o = vec4(texture(uSh, vUv).rgb, 1.0);',
    '}'
  ].join('\n');

  function init(el, url) {
    if (!window.DecompressionStream || !window.WebGL2RenderingContext) return Promise.resolve(null);
    var canvas = document.createElement('canvas');
    canvas.className = 'mark__3d';
    var gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: false, antialias: false, preserveDrawingBuffer: false });
    if (!gl) return Promise.resolve(null);

    return laden(url).then(function (buf) {
      var m = lesen(buf);
      var pId = programm(gl, VS, FS_ID), pSh = programm(gl, VS, FS_SH), pMix = programm(gl, VS_QUAD, FS_MIX);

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

      var W = 0, H = 0, ziele = null, winkel = 0, cssW = 0, cssH = 0;
      function ziel() {
        var t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, W, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        var fb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
        var rb = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, rb);
        gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, W, H);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb);
        return { t: t, fb: fb, rb: rb };
      }
      /* Lage: Die Marke (Patch) ist 139,02 x 89,82 Einheiten gross, die
         Drehachse (Mittelachse des Bolzens) liegt bei 41,19 % der Breite.
         Georgs Modell hat dieselben Masse in mm (links 56, rechts 79 von der
         Achse). Beim Drehen schwenkt der lange Arm bis 79 mm auf die andere
         Seite, deshalb ist die Zeichenflaeche breiter als der Logo-Kasten
         und reicht links ueber ihn hinaus (wie vorher die CSS-Drehung). */
      var NEIGUNG = 8, ZOOM = 1.12, HOEHE = 0, LINIE_INNEN = 0.4, LINIE_AUSSEN = 0.85;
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
        var dpr = Math.min(window.devicePixelRatio || 1, 2) * 2;
        var w = Math.round(cw * dpr), h = Math.round(ch * dpr);
        if (w === W && h === H) return true;
        if (ziele) ziele.forEach(function (z) { gl.deleteTexture(z.t); gl.deleteFramebuffer(z.fb); gl.deleteRenderbuffer(z.rb); });
        W = w; H = h; cssW = cw; cssH = ch;
        canvas.width = W; canvas.height = H;
        ziele = [ziel(), ziel()];
        return true;
      }

      /* Kamera: lange Brennweite, damit die Frontansicht fast wie die
         flache Marke aussieht. Rechnen in mm: Modell-Einheit * m.scale. */
      function zeichnen() {
        if (!groesse()) return;
        var asp = W / H, fov = 0.16;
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
          gl.bindFramebuffer(gl.FRAMEBUFFER, ziele[pz[1]].fb); gl.viewport(0, 0, W, H);
          gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
          gl.useProgram(p);
          gl.uniformMatrix4fv(gl.getUniformLocation(p, 'uMvp'), false, mvp);
          gl.uniformMatrix4fv(gl.getUniformLocation(p, 'uRot'), false, rot);
          if (p === pSh) {
            gl.uniform3fv(gl.getUniformLocation(p, 'uHell'), HELL);
            gl.uniform3fv(gl.getUniformLocation(p, 'uSchatten'), SCHATTEN);
            gl.uniform3fv(gl.getUniformLocation(p, 'uBlau'), BLAU);
            gl.uniform3fv(gl.getUniformLocation(p, 'uWand'), WAND);
            gl.uniform1f(gl.getUniformLocation(p, 'uWeg'), T.weg != null ? T.weg : 0.95);
            gl.uniform1f(gl.getUniformLocation(p, 'uWegO'), T.wego != null ? T.wego : 0.95);
          }
          gl.drawElements(gl.TRIANGLES, m.nI, idxTyp, 0);
        });

        gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, W, H);
        gl.disable(gl.DEPTH_TEST);
        gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
        gl.useProgram(pMix);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, ziele[0].t);
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, ziele[1].t);
        gl.uniform1i(gl.getUniformLocation(pMix, 'uId'), 0);
        gl.uniform1i(gl.getUniformLocation(pMix, 'uSh'), 1);
        gl.uniform2f(gl.getUniformLocation(pMix, 'uPx'), 1 / W, 1 / H);
        /* Linienbreiten in CSS-Pixeln, bezogen auf eine 72 px hohe Marke:
           innere Kanten duenn, Aussenlinie kraeftig (wie auf dem Patch).
           Umrechnung in Pixel der doppelt aufgeloesten Zeichenflaeche. */
        var ss = W / cssW, gr = Math.max(0.7, Math.min(1.6, cssH / 72));
        var rI = (window.__markeR || LINIE_INNEN) * gr * ss, rS = (window.__markeRs || LINIE_AUSSEN) * gr * ss;
        gl.uniform1f(gl.getUniformLocation(pMix, 'uR'), Math.min(5, Math.max(0.8, rI)));
        gl.uniform1f(gl.getUniformLocation(pMix, 'uRs'), Math.min(5, Math.max(1, rS)));
        gl.uniform1f(gl.getUniformLocation(pMix, 'uDz'), 0.004);
        gl.uniform3fv(gl.getUniformLocation(pMix, 'uLinie'), LINIE);
        gl.bindVertexArray(qvao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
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
