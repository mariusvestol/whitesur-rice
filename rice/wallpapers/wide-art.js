/* Render the 32:9 Nordbuer and Kobberspor editions from native paths. */
(() => {
  const palettes = {
    Nordbuer: {
      light: {
        background: ['#fff3e8', '#faefe4', '#f4e2d5'],
        lower: ['#b3b491', '#a6aa86', '#949d79'],
        arc: ['#ead0bc', '#e2c7b3', '#d4ae91'],
        copper: ['#e5ab87', '#c99172', '#ad6f51'],
      },
      dark: {
        background: ['#0b3340', '#0a2e3a', '#06232d'],
        lower: ['#1b5c64', '#144a53', '#0b313d'],
        arc: ['#24525e', '#1e444e', '#143943'],
        copper: ['#c08868', '#a96847', '#84482f'],
      },
    },
    Kobberspor: {
      light: {
        background: ['#fff3e9', '#faefe4', '#f4e5d7'],
        shadow: '#694b3480',
        tracks: [
          ['#d8b6a0', '#e8bc9e', '#be8161'],
          ['#9da17c', '#b7b897', '#929976'],
          ['#e8d6c3', '#f4e8d9', '#d8c1a9'],
        ],
      },
      dark: {
        background: ['#0b3540', '#082c37', '#041c24'],
        shadow: '#03151cdd',
        tracks: [
          ['#713c25', '#c68450', '#703a25'],
          ['#103b45', '#286671', '#0b3843'],
          ['#0e414c', '#1b5060', '#09323e'],
        ],
      },
    },
  };

  function gradient(ctx, fromX, fromY, toX, toY, colors) {
    const paint = ctx.createLinearGradient(fromX, fromY, toX, toY);
    colors.forEach((color, index) => paint.addColorStop(index / (colors.length - 1), color));
    return paint;
  }

  function paintPath(ctx, path, paint) {
    ctx.fillStyle = paint;
    ctx.fill(new Path2D(path));
  }

  function drawNordbuer(ctx, width, height, palette) {
    ctx.save();
    ctx.scale(width, height);

    paintPath(ctx, 'M -.01 .392 C .16 .467 .34 .61 .53 .666 C .70 .733 .86 .748 1.01 .765 L 1.01 1.01 H -.01 Z',
      gradient(ctx, 0, .39, .86, 1, palette.lower));

    // Myk kile: move each control point above the arc by a linear amount.
    // The full width and its center crop both average 1.9% copper coverage.
    const copperEdge = (x, y) => [x, y - .019 * (.1 + 1.8 * x)];
    const copper = new Path2D();
    copper.moveTo(...copperEdge(-.01, .27));
    copper.bezierCurveTo(...copperEdge(.16, .34), ...copperEdge(.33, .48), ...copperEdge(.53, .535));
    copper.bezierCurveTo(...copperEdge(.71, .585), ...copperEdge(.83, .614), ...copperEdge(1.01, .64));
    // Continue just below the arc to keep the join closed along its entire length.
    copper.lineTo(1.01, .644);
    copper.bezierCurveTo(.83, .618, .71, .589, .53, .539);
    copper.bezierCurveTo(.33, .484, .16, .344, -.01, .274);
    copper.closePath();
    ctx.fillStyle = gradient(ctx, .05, .28, 1, .7, palette.copper);
    ctx.fill(copper);

    paintPath(ctx, 'M -.01 .27 C .16 .34 .33 .48 .53 .535 C .71 .585 .83 .614 1.01 .64 V .765 C .86 .748 .70 .733 .53 .666 C .34 .61 .16 .467 -.01 .392 Z',
      gradient(ctx, .1, .28, .91, .83, palette.arc));

    ctx.restore();
  }

  function sampleCurve(points, initial, control1, control2, end) {
    for (let step = 1; step <= 28; step += 1) {
      const t = step / 28;
      const u = 1 - t;
      points.push(initial.map((coordinate, axis) =>
        u ** 3 * coordinate + 3 * u * u * t * control1[axis] +
        3 * u * t * t * control2[axis] + t ** 3 * end[axis]));
    }
  }

  function trackGeometry(width, height, row, bend) {
    const drop = .195;
    const points = [[-.02, row], [bend, row]];
    const center = [bend + .10, row + drop / 2];
    sampleCurve(points, points.at(-1), [bend + .05, row], [bend + .07, row + .025], center);
    const end = [bend + .23, row + drop];
    sampleCurve(points, center, [bend + .135, row + drop - .016], [bend + .175, row + drop], end);
    points.push([1.02, row + drop]);
    return points.map(([x, y], index) => {
      const previous = points[Math.max(0, index - 1)];
      const next = points[Math.min(points.length - 1, index + 1)];
      const dx = (next[0] - previous[0]) * width;
      const dy = (next[1] - previous[1]) * height;
      const length = Math.hypot(dx, dy);
      return { x: x * width, y: y * height, nx: -dy / length, ny: dx / length };
    });
  }

  function ribbon(ctx, points, top, bottom) {
    ctx.beginPath();
    for (const { x, y, nx, ny } of points) ctx.lineTo(x + nx * top, y + ny * top);
    for (let index = points.length - 1; index >= 0; index -= 1) {
      const { x, y, nx, ny } = points[index];
      ctx.lineTo(x + nx * bottom, y + ny * bottom);
    }
    ctx.closePath();
    ctx.fill();
  }

  function shade(hex, amount) {
    const value = Number.parseInt(hex.slice(1), 16);
    const channels = [value >> 16, (value >> 8) & 255, value & 255];
    return `rgb(${channels.map(channel => Math.max(0, Math.min(255, channel + amount))).join(',')})`;
  }

  function drawTrack(ctx, width, height, row, bend, palette, colors) {
    const points = trackGeometry(width, height, row, bend);
    const half = height * .039;
    ctx.save();
    ctx.fillStyle = colors[0];
    ctx.shadowColor = palette.shadow;
    ctx.shadowBlur = height * .025;
    ctx.shadowOffsetY = height * .018;
    ribbon(ctx, points, -half, half);
    ctx.restore();

    const strips = 28;
    for (let index = 0; index < strips; index += 1) {
      const fraction = (index + .5) / strips;
      const texture = Math.round(15 * (1 - fraction) ** 2 - 11 * fraction ** 2);
      const fill = ctx.createLinearGradient(0, 0, width, 0);
      fill.addColorStop(0, shade(colors[0], texture));
      fill.addColorStop(bend + .105, shade(colors[1], texture));
      fill.addColorStop(1, shade(colors[2], texture));
      ctx.fillStyle = fill;
      ribbon(ctx, points, -half + 2 * half * index / strips, Math.min(half, -half + 2 * half * (index + 1) / strips + 1));
    }
    const shine = Math.max(1.5, height * .0015);
    ctx.fillStyle = shade(colors[1], 22);
    ribbon(ctx, points, -half, -half + shine);
  }

  function drawKobberspor(ctx, width, height, palette) {
    drawTrack(ctx, width, height, .59, .25, palette, palette.tracks[2]);
    drawTrack(ctx, width, height, .465, .34, palette, palette.tracks[1]);
    drawTrack(ctx, width, height, .34, .43, palette, palette.tracks[0]);
  }

  globalThis.drawRiceWideWallpaper = (canvas, motif, appearance) => {
    const palette = palettes[motif][appearance];
    const { width, height } = canvas;
    const ctx = canvas.getContext('2d', { alpha: false });
    ctx.fillStyle = gradient(ctx, 0, 0, width, height, palette.background);
    ctx.fillRect(0, 0, width, height);
    if (motif === 'Nordbuer') drawNordbuer(ctx, width, height, palette);
    else drawKobberspor(ctx, width, height, palette);
  };
})();
