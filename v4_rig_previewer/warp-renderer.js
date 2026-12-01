/* Continuous, globally sampled PNG deformation for the Canvas2D previewer. */
(function (global) {
  "use strict";

  const clamp01 = value => Math.max(0, Math.min(1, value));
  const number = (value, fallback) => Number.isFinite(value) ? value : fallback;

  function verticalField(options = {}) {
    const rootY = number(options.rootY, 0);
    const endY = number(options.endY, rootY + 1);
    const span = Math.max(1e-6, endY - rootY);
    const rootDx = number(options.rootDx, 0);
    const rootDy = number(options.rootDy, 0);
    const sway1 = number(options.sway1, 0);
    const sway2 = number(options.sway2, 0);
    const tipDx = number(options.tipDx, 0);
    const tipDy = number(options.tipDy, 0);
    const squeeze = number(options.headSqueezeX, 1);
    const center = number(options.squeezeCenterX, 768);
    let cachedY = NaN, cachedBx = 0, cachedBy = 0;
    function mapInto(x, y, point) {
      if (y !== cachedY) {
        const u = clamp01((y - rootY) / span);
        const u1 = Math.pow(u, 1.65);
        cachedBx = u1 * sway1 + (Math.pow(u, 2.55) - 0.35 * u1) * sway2 +
          Math.pow(u, 1.35) * tipDx;
        cachedBy = -Math.abs(cachedBx) * 0.12 + u1 * tipDy;
        cachedY = y;
      }
      point.x = center + (x - center) * squeeze + rootDx + cachedBx;
      point.y = y + rootDy + cachedBy;
      return point;
    }
    return {
      identity: rootDx === 0 && rootDy === 0 && sway1 === 0 && sway2 === 0 &&
        tipDx === 0 && tipDy === 0 && squeeze === 1,
      // The x coefficient is CONSTANT across rows, so two columns produce
      // exactly the same piecewise-linear surface as the full regular grid.
      // A neck blend whose x coefficient changes with y must not set this.
      affineX: true,
      mapInto,
      map(x, y) {
        return mapInto(x, y, { x: 0, y: 0 });
      },
    };
  }

  function tuftField(options = {}) {
    const base = options.base || verticalField();
    const rootX = number(options.rootX, 0);
    const tipX = number(options.tipX, rootX - 1);
    const span = Math.max(1e-6, rootX - tipX);
    const bounce1 = number(options.bounce1, 0);
    const bounce2 = number(options.bounce2, 0);
    const stretch = number(options.stretchX, 1);
    const squeeze = number(options.headSqueezeX, 1);
    return {
      identity: base.identity === true && bounce1 === 0 && bounce2 === 0 && stretch === 1,
      map(x, y) {
        const point = base.map(x, y);
        const u = clamp01((rootX - x) / span);
        const s = clamp01((u - 0.16) / 0.84);
        const s1 = Math.pow(s, 1.7);
        const by = s1 * bounce1 + (Math.pow(s, 2.5) - 0.3 * s1) * bounce2;
        const bx = -Math.abs(by) * 0.14 - (rootX - x) * squeeze * (stretch - 1);
        return { x: point.x + bx, y: point.y + by };
      },
    };
  }

  // Every image uses the same world-space grid, rather than a grid normalised
  // to its individual crop. Coincident source points therefore share a vertex.
  function axis(start, length, step) {
    const end = start + length;
    const values = [start];
    for (let k = Math.floor(start / step) + 1; k * step < end - 1e-7; k++) {
      values.push(k * step);
    }
    values.push(end);
    return values;
  }

  function rigidDraw(ctx, layer, field) {
    let dx = 0, dy = 0;
    if (field && field.identity !== true && typeof field.map === "function") {
      const x = layer.x + layer.w * 0.5, y = layer.y + layer.h * 0.5;
      const point = field.map(x, y);
      if (point && Number.isFinite(point.x) && Number.isFinite(point.y)) {
        dx = point.x - x;
        dy = point.y - y;
      }
    }
    ctx.drawImage(layer.img, layer.x + dx, layer.y + dy, layer.w, layer.h);
  }

  function createRenderer() {
    let surface, gl;
    try {
      surface = document.createElement("canvas");
      gl = surface.getContext("webgl", { alpha: true, antialias: false,
        premultipliedAlpha: true, preserveDrawingBuffer: true });
    } catch (_) { gl = null; }
    if (!gl) return { backend: "rigid-fallback", draw: rigidDraw };

    function shader(type, source) {
      const result = gl.createShader(type);
      gl.shaderSource(result, source);
      gl.compileShader(result);
      if (!gl.getShaderParameter(result, gl.COMPILE_STATUS)) {
        const error = gl.getShaderInfoLog(result);
        gl.deleteShader(result);
        throw new Error(error || "Warp shader compilation failed");
      }
      return result;
    }

    let program;
    try {
      const vertex = shader(gl.VERTEX_SHADER, `
        attribute vec2 a_position;
        attribute vec2 a_uv;
        uniform vec2 u_origin;
        uniform vec2 u_size;
        varying vec2 v_uv;
        void main() {
          vec2 clip = (a_position - u_origin) / u_size * 2.0 - 1.0;
          gl_Position = vec4(clip.x, -clip.y, 0.0, 1.0);
          v_uv = a_uv;
        }
      `);
      const fragment = shader(gl.FRAGMENT_SHADER, `
        #ifdef GL_FRAGMENT_PRECISION_HIGH
        precision highp float;
        #else
        precision mediump float;
        #endif
        uniform sampler2D u_texture;
        varying vec2 v_uv;
        void main() { gl_FragColor = texture2D(u_texture, v_uv); }
      `);
      program = gl.createProgram();
      gl.attachShader(program, vertex);
      gl.attachShader(program, fragment);
      gl.linkProgram(program);
      gl.deleteShader(vertex);
      gl.deleteShader(fragment);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        throw new Error(gl.getProgramInfoLog(program) || "Warp shader linking failed");
      }
    } catch (_) {
      return { backend: "rigid-fallback", draw: rigidDraw };
    }

    const positionLocation = gl.getAttribLocation(program, "a_position");
    const uvLocation = gl.getAttribLocation(program, "a_uv");
    const originLocation = gl.getUniformLocation(program, "u_origin");
    const sizeLocation = gl.getUniformLocation(program, "u_size");
    const textureLocation = gl.getUniformLocation(program, "u_texture");
    const vertexBuffer = gl.createBuffer();
    const textures = new WeakMap();
    const meshes = new WeakMap();
    const maxTextureSize = gl.getParameter(gl.MAX_TEXTURE_SIZE);
    const viewportLimits = gl.getParameter(gl.MAX_VIEWPORT_DIMS);
    const maxRenderSize = gl.getParameter(gl.MAX_RENDERBUFFER_SIZE);
    const maxWidth = Math.min(maxTextureSize, maxRenderSize, viewportLimits[0]);
    const maxHeight = Math.min(maxTextureSize, maxRenderSize, viewportLimits[1]);
    const renderer = { backend: "webgl", draw };
    let lost = false;
    surface.addEventListener("webglcontextlost", event => {
      event.preventDefault();
      lost = true;
      renderer.backend = "rigid-fallback";
    });

    function textureFor(image) {
      const width = image.naturalWidth || image.width;
      const height = image.naturalHeight || image.height;
      if (!width || !height || width > maxTextureSize || height > maxTextureSize) return null;
      let stored = textures.get(image);
      if (!stored || stored.width !== width || stored.height !== height) {
        if (stored) gl.deleteTexture(stored.texture);
        const texture = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
        gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        // Upload the source's full natural pixel resolution. Its separate
        // logical layer width/height must not resample this texture first.
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
        stored = { texture, width, height };
        textures.set(image, stored);
      }
      return stored.texture;
    }

    function meshFor(layer, step, affineX) {
      const geometry = [layer.x, layer.y, layer.w, layer.h, step, affineX].join(":");
      let mesh = meshes.get(layer.img);
      if (mesh && mesh.geometry === geometry) return mesh;
      const xs = affineX ? [layer.x, layer.x + layer.w] : axis(layer.x, layer.w, step);
      const ys = axis(layer.y, layer.h, step);
      const columns = xs.length, rows = ys.length;
      if (!mesh || mesh.columns !== columns || mesh.rows !== rows) {
        if (mesh) for (const batch of mesh.batches) gl.deleteBuffer(batch.buffer);
        mesh = { columns, rows, vertices: new Float32Array(columns * rows * 4), batches: [] };
        const batchRows = Math.max(1, Math.floor(65535 / columns) - 1);
        for (let firstRow = 0; firstRow < rows - 1; firstRow += batchRows) {
          const cellRows = Math.min(batchRows, rows - 1 - firstRow);
          const indices = new Uint16Array(cellRows * (columns - 1) * 6);
          let next = 0;
          for (let y = 0; y < cellRows; y++) {
            for (let x = 0; x < columns - 1; x++) {
              const a = y * columns + x, b = a + 1, c = a + columns, d = c + 1;
              indices[next++] = a; indices[next++] = c; indices[next++] = b;
              indices[next++] = b; indices[next++] = c; indices[next++] = d;
            }
          }
          const buffer = gl.createBuffer();
          gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffer);
          gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
          mesh.batches.push({ firstRow, cellRows, buffer, count: indices.length });
        }
        meshes.set(layer.img, mesh);
      }
      mesh.geometry = geometry;
      mesh.xs = xs; mesh.ys = ys;
      for (let row = 0; row < rows; row++) {
        for (let column = 0; column < columns; column++) {
          const index = (row * columns + column) * 4;
          mesh.vertices[index + 2] = (xs[column] - layer.x) / layer.w;
          mesh.vertices[index + 3] = (ys[row] - layer.y) / layer.h;
        }
      }
      return mesh;
    }

    function draw(ctx, layer, field) {
      if (!layer || !layer.img || !(layer.w > 0) || !(layer.h > 0)) return;
      // This exact fast path deliberately avoids any texture round-trip.
      if (!field || field.identity === true) {
        ctx.drawImage(layer.img, layer.x, layer.y, layer.w, layer.h);
        return;
      }
      if (lost || typeof field.map !== "function") {
        rigidDraw(ctx, layer, field);
        return;
      }
      try {
        drawMesh(ctx, layer, field);
      } catch (_) {
        // A security-limited texture or unavailable GPU still leaves one
        // intact visible image. Never return to independently shifted strips.
        rigidDraw(ctx, layer, field);
      }
    }

    function drawMesh(ctx, layer, field) {
      const transform = typeof ctx.getTransform === "function" ? ctx.getTransform() :
        { a: 1, b: 0, c: 0, d: 1 };
      const requestedScale = Math.min(4, Math.max(0.125,
        Math.hypot(transform.a, transform.b), Math.hypot(transform.c, transform.d)));
      const step = 8 / requestedScale;
      const mesh = meshFor(layer, step, field.affineX === true);
      const { xs, ys, columns, rows, vertices } = mesh;
      const reusablePoint = { x: 0, y: 0 };
      let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
      for (let row = 0; row < rows; row++) {
        for (let column = 0; column < columns; column++) {
          const x = xs[column], y = ys[row];
          const point = field.mapInto ? field.mapInto(x, y, reusablePoint) : field.map(x, y);
          if (!point || !Number.isFinite(point.x) || !Number.isFinite(point.y)) {
            throw new Error("Warp field returned a nonfinite point");
          }
          const index = (row * columns + column) * 4;
          vertices[index] = point.x;
          vertices[index + 1] = point.y;
          left = Math.min(left, point.x); right = Math.max(right, point.x);
          top = Math.min(top, point.y); bottom = Math.max(bottom, point.y);
        }
      }
      const padding = 2 / requestedScale;
      left = Math.floor(left * requestedScale) / requestedScale - padding;
      top = Math.floor(top * requestedScale) / requestedScale - padding;
      right = Math.ceil(right * requestedScale) / requestedScale + padding;
      bottom = Math.ceil(bottom * requestedScale) / requestedScale + padding;
      const width = right - left, height = bottom - top;
      const scale = Math.min(requestedScale, maxWidth / width, maxHeight / height);
      const pixelWidth = Math.max(1, Math.min(maxWidth, Math.ceil(width * scale)));
      const pixelHeight = Math.max(1, Math.min(maxHeight, Math.ceil(height * scale)));
      if (surface.width !== pixelWidth) surface.width = pixelWidth;
      if (surface.height !== pixelHeight) surface.height = pixelHeight;
      gl.viewport(0, 0, pixelWidth, pixelHeight);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.disable(gl.BLEND);
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.SCISSOR_TEST);
      gl.useProgram(program);
      gl.uniform2f(originLocation, left, top);
      gl.uniform2f(sizeLocation, width, height);
      gl.activeTexture(gl.TEXTURE0);
      const texture = textureFor(layer.img);
      if (!texture) {
        rigidDraw(ctx, layer, field);
        return;
      }
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.uniform1i(textureLocation, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, vertexBuffer);
      gl.enableVertexAttribArray(positionLocation);
      gl.enableVertexAttribArray(uvLocation);
      gl.vertexAttribPointer(positionLocation, 2, gl.FLOAT, false, 16, 0);
      gl.vertexAttribPointer(uvLocation, 2, gl.FLOAT, false, 16, 8);
      // Row batches also support WebGL1 without uint32 element indices.
      // Batch boundaries reuse exactly the same precomputed world vertices.
      for (const batch of mesh.batches) {
        const { firstRow, cellRows } = batch;
        const firstValue = firstRow * columns * 4;
        const lastValue = (firstRow + cellRows + 1) * columns * 4;
        gl.bufferData(gl.ARRAY_BUFFER, vertices.subarray(firstValue, lastValue), gl.DYNAMIC_DRAW);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, batch.buffer);
        gl.drawElements(gl.TRIANGLES, batch.count, gl.UNSIGNED_SHORT, 0);
      }
      // One premultiplied-alpha image per part; shared triangle edges are
      // rasterised only once and no source alpha is repeatedly accumulated.
      ctx.drawImage(surface, left, top, width, height);
    }

    return renderer;
  }

  global.SakiWarp = { createRenderer, verticalField, tuftField };
})(window);
