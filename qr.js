// Self-contained QR Code generator (Byte mode, EC Level M, Versions 1-6)
(function (global) {
  var GF_EXP = new Array(512);
  var GF_LOG = new Array(256);
  (function initGF() {
    var x = 1;
    for (var i = 0; i < 255; i++) {
      GF_EXP[i] = x;
      GF_LOG[x] = i;
      x <<= 1;
      if (x & 0x100) x ^= 0x11d;
    }
    for (var j = 255; j < 512; j++) {
      GF_EXP[j] = GF_EXP[j - 255];
    }
  })();

  function gfMul(a, b) {
    if (a === 0 || b === 0) return 0;
    return GF_EXP[GF_LOG[a] + GF_LOG[b]];
  }

  function rsGeneratorPoly(deg) {
    var poly = [1];
    for (var i = 0; i < deg; i++) {
      var next = new Array(poly.length + 1);
      for (var k = 0; k < next.length; k++) next[k] = 0;
      var factor = GF_EXP[i];
      for (var j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], factor);
      }
      poly = next;
    }
    return poly;
  }

  function rsEncode(data, ecLen) {
    var gen = rsGeneratorPoly(ecLen);
    var res = data.slice();
    for (var i = 0; i < ecLen; i++) res.push(0);
    for (var j = 0; j < data.length; j++) {
      var coef = res[j];
      if (coef !== 0) {
        for (var k = 1; k < gen.length; k++) {
          res[j + k] ^= gfMul(gen[k], coef);
        }
      }
    }
    return res.slice(data.length);
  }

  // Version specs for EC Level M: [totalDataBytes, ecBytesPerBlock, numBlocksGroup1, dataBytesGroup1, numBlocksGroup2, dataBytesGroup2, alignCenters]
  var SPECS_M = {
    1: [16, 10, 1, 16, 0, 0, []],
    2: [28, 16, 1, 28, 0, 0, [6, 18]],
    3: [44, 26, 1, 44, 0, 0, [6, 22]],
    4: [64, 18, 2, 32, 0, 0, [6, 26]],
    5: [86, 24, 2, 43, 0, 0, [6, 30]],
    6: [108, 16, 4, 27, 0, 0, [6, 34]]
  };

  function utf8Bytes(str) {
    var out = [];
    for (var i = 0; i < str.length; i++) {
      var c = str.charCodeAt(i);
      if (c < 0x80) {
        out.push(c);
      } else if (c < 0x800) {
        out.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
      } else if (c >= 0xd800 && c <= 0xdbff && i + 1 < str.length) {
        var c2 = str.charCodeAt(++i);
        var cp = 0x10000 + (((c & 0x3ff) << 10) | (c2 & 0x3ff));
        out.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
      } else {
        out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
      }
    }
    return out;
  }

  function encodeData(bytes) {
    var ver = 0;
    for (var v = 1; v <= 6; v++) {
      var cap = SPECS_M[v][0];
      // 4 bits mode + 8 bits len = 12 bits + 4 bits terminator = 2 bytes overhead
      if (bytes.length + 2 <= cap) {
        ver = v;
        break;
      }
    }
    if (!ver) throw new Error("URL too long for QR v1-6");
    var spec = SPECS_M[ver];
    var totalData = spec[0];
    var bits = [];
    function pushBits(val, len) {
      for (var i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
    }
    pushBits(0x4, 4); // Byte mode
    pushBits(bytes.length, 8);
    for (var i = 0; i < bytes.length; i++) pushBits(bytes[i], 8);
    var maxBits = totalData * 8;
    var term = Math.min(4, maxBits - bits.length);
    pushBits(0, term);
    while (bits.length % 8 !== 0) bits.push(0);
    var codewords = [];
    for (var b = 0; b < bits.length; b += 8) {
      var byteVal = 0;
      for (var k = 0; k < 8; k++) byteVal = (byteVal << 1) | bits[b + k];
      codewords.push(byteVal);
    }
    var pad = [0xec, 0x11];
    var pi = 0;
    while (codewords.length < totalData) {
      codewords.push(pad[pi % 2]);
      pi++;
    }

    var ecLen = spec[1];
    var n1 = spec[2], d1 = spec[3];
    var dataBlocks = [];
    var ecBlocks = [];
    var offset = 0;
    for (var g = 0; g < n1; g++) {
      var blk = codewords.slice(offset, offset + d1);
      offset += d1;
      dataBlocks.push(blk);
      ecBlocks.push(rsEncode(blk, ecLen));
    }
    var interleaved = [];
    for (var col = 0; col < d1; col++) {
      for (var r = 0; r < dataBlocks.length; r++) interleaved.push(dataBlocks[r][col]);
    }
    for (var ecol = 0; ecol < ecLen; ecol++) {
      for (var er = 0; er < ecBlocks.length; er++) interleaved.push(ecBlocks[er][ecol]);
    }
    return { version: ver, codewords: interleaved, align: spec[6] };
  }

  function makeMatrix(ver, align) {
    var size = ver * 4 + 17;
    var m = [];
    var isFunc = [];
    for (var r = 0; r < size; r++) {
      m.push(new Array(size));
      isFunc.push(new Array(size));
      for (var c = 0; c < size; c++) {
        m[r][c] = 0;
        isFunc[r][c] = false;
      }
    }
    function setFunc(r, c, val) {
      if (r >= 0 && r < size && c >= 0 && c < size) {
        m[r][c] = val ? 1 : 0;
        isFunc[r][c] = true;
      }
    }
    function drawFinder(r0, c0) {
      for (var dr = -1; dr <= 7; dr++) {
        for (var dc = -1; dc <= 7; dc++) {
          var rr = r0 + dr, cc = c0 + dc;
          if (rr < 0 || rr >= size || cc < 0 || cc >= size) continue;
          var on = (dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6) &&
            (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
          setFunc(rr, cc, on);
        }
      }
    }
    drawFinder(0, 0);
    drawFinder(0, size - 7);
    drawFinder(size - 7, 0);

    for (var i = 8; i < size - 8; i++) {
      setFunc(6, i, i % 2 === 0);
      setFunc(i, 6, i % 2 === 0);
    }
    setFunc(size - 8, 8, true);

    if (align.length >= 2) {
      for (var ai = 0; ai < align.length; ai++) {
        for (var aj = 0; aj < align.length; aj++) {
          var ar = align[ai], ac = align[aj];
          if (isFunc[ar][ac]) continue;
          for (var dr2 = -2; dr2 <= 2; dr2++) {
            for (var dc2 = -2; dc2 <= 2; dc2++) {
              var on2 = Math.max(Math.abs(dr2), Math.abs(dc2)) !== 1;
              setFunc(ar + dr2, ac + dc2, on2);
            }
          }
        }
      }
    }

    // Reserve format info cells
    for (var f = 0; f < 9; f++) {
      if (f !== 6) {
        isFunc[8][f] = true;
        isFunc[f][8] = true;
      }
    }
    for (var f2 = size - 8; f2 < size; f2++) {
      isFunc[8][f2] = true;
      isFunc[f2][8] = true;
    }
    return { size: size, m: m, isFunc: isFunc };
  }

  function placeData(grid, codewords) {
    var size = grid.size;
    var m = grid.m;
    var isFunc = grid.isFunc;
    var bitIdx = 0;
    var totalBits = codewords.length * 8;
    var up = true;
    for (var right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (var vert = 0; vert < size; vert++) {
        var r = up ? size - 1 - vert : vert;
        for (var j = 0; j < 2; j++) {
          var c = right - j;
          if (!isFunc[r][c]) {
            var bit = 0;
            if (bitIdx < totalBits) {
              bit = (codewords[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1;
              bitIdx++;
            }
            m[r][c] = bit;
          }
        }
      }
      up = !up;
    }
  }

  function applyMaskAndFormat(grid, mask) {
    var size = grid.size;
    var out = [];
    for (var r = 0; r < size; r++) {
      out.push(grid.m[r].slice());
      for (var c = 0; c < size; c++) {
        if (!grid.isFunc[r][c]) {
          var inv = false;
          if (mask === 0) inv = (r + c) % 2 === 0;
          else if (mask === 1) inv = r % 2 === 0;
          else if (mask === 2) inv = c % 3 === 0;
          else if (mask === 3) inv = (r + c) % 3 === 0;
          else if (mask === 4) inv = (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
          else if (mask === 5) inv = ((r * c) % 2 + (r * c) % 3) === 0;
          else if (mask === 6) inv = (((r * c) % 2 + (r * c) % 3) % 2) === 0;
          else inv = (((r + c) % 2 + (r * c) % 3) % 2) === 0;
          if (inv) out[r][c] ^= 1;
        }
      }
    }
    // Format info for EC M (00) + mask (3 bits) -> BCH(15,5) + XOR 0x5412
    var data = (0 << 3) | mask;
    var rem = data << 10;
    for (var i = 14; i >= 10; i--) {
      if ((rem >> i) & 1) rem ^= 0x537 << (i - 10);
    }
    var fmt = ((data << 10) | rem) ^ 0x5412;

    for (var k = 0; k < 15; k++) {
      var bit = (fmt >> k) & 1;
      if (k < 6) out[k][8] = bit;
      else if (k < 8) out[k + 1][8] = bit;
      else out[size - 15 + k][8] = bit;

      if (k < 8) out[8][size - 1 - k] = bit;
      else if (k < 9) out[8][7] = bit;
      else out[8][14 - k] = bit;
    }
    return out;
  }

  function penaltyScore(m) {
    var size = m.length;
    var score = 0;
    for (var r = 0; r < size; r++) {
      var run = 1;
      for (var c = 1; c < size; c++) {
        if (m[r][c] === m[r][c - 1]) {
          run++;
          if (run === 5) score += 3;
          else if (run > 5) score += 1;
        } else {
          run = 1;
        }
      }
    }
    for (var c2 = 0; c2 < size; c2++) {
      var run2 = 1;
      for (var r2 = 1; r2 < size; r2++) {
        if (m[r2][c2] === m[r2 - 1][c2]) {
          run2++;
          if (run2 === 5) score += 3;
          else if (run2 > 5) score += 1;
        } else {
          run2 = 1;
        }
      }
    }
    for (var r3 = 0; r3 < size - 1; r3++) {
      for (var c3 = 0; c3 < size - 1; c3++) {
        var v = m[r3][c3];
        if (v === m[r3][c3 + 1] && v === m[r3 + 1][c3] && v === m[r3 + 1][c3 + 1]) score += 3;
      }
    }
    return score;
  }

  function createQRMatrix(text) {
    var bytes = utf8Bytes(String(text || ""));
    var enc = encodeData(bytes);
    var grid = makeMatrix(enc.version, enc.align);
    placeData(grid, enc.codewords);
    var best = null;
    var bestScore = Infinity;
    for (var mask = 0; mask < 8; mask++) {
      var cand = applyMaskAndFormat(grid, mask);
      var sc = penaltyScore(cand);
      if (sc < bestScore) {
        bestScore = sc;
        best = cand;
      }
    }
    return best;
  }

  function drawQRCanvas(canvas, text, pxSize) {
    var mat = createQRMatrix(text);
    var n = mat.length;
    var quiet = 4;
    var total = n + quiet * 2;
    var scale = Math.max(4, Math.floor((pxSize || 240) / total));
    var dim = total * scale;
    canvas.width = dim;
    canvas.height = dim;
    var ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, dim, dim);
    ctx.fillStyle = "#000000";
    for (var r = 0; r < n; r++) {
      for (var c = 0; c < n; c++) {
        if (mat[r][c]) {
          ctx.fillRect((c + quiet) * scale, (r + quiet) * scale, scale, scale);
        }
      }
    }
    return canvas;
  }

  global.PickleQR = {
    createMatrix: createQRMatrix,
    drawCanvas: drawQRCanvas
  };
})(window);
