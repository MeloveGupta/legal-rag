/**
 * Draws fingerprints. A direction is set at every point by a few cores (which ridges curl around)
 * and deltas (where three flows meet), and evenly spaced lines are then traced along it. This is
 * how the ridges of a real print are modelled. The same seed always gives the same print.
 */

export type Point = readonly [x: number, y: number];
export type PrintKind = "whorl" | "double" | "loop-left" | "loop-right" | "arch";
export type Print = { ridges: Point[][]; width: number; height: number; gap: number };
type Shape = { seed: number; kind: PrintKind; width: number; height: number; gap: number };

/** How far apart the points of a ridge are, in pixels. */
export const STEP = 3;

/** A small seeded random number generator (mulberry32). */
function random(seed: number) {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Cores and deltas in units of half the print's width and height, measured from its centre. */
function landmarks(kind: PrintKind, jitter: (size: number) => number): [Point[], Point[]] {
  const lean = jitter(0.06);
  switch (kind) {
    case "whorl":
      return [
        [
          [lean, -0.2 + jitter(0.05)],
          [lean + jitter(0.08), 0.1 + jitter(0.05)],
        ],
        [
          [-0.78 + jitter(0.1), 0.62 + jitter(0.1)],
          [0.78 + jitter(0.1), 0.62 + jitter(0.1)],
        ],
      ];
    case "double":
      return [
        [
          [-0.2 + jitter(0.05), -0.16 + jitter(0.05)],
          [0.2 + jitter(0.05), 0.12 + jitter(0.05)],
        ],
        [
          [-0.8, 0.6],
          [0.8, 0.66],
        ],
      ];
    case "loop-left":
    case "loop-right": {
      const side = kind === "loop-left" ? 1 : -1;
      return [
        [[side * 0.05 + jitter(0.06), -0.12 + jitter(0.06)]],
        [[side * 0.72 + jitter(0.1), 0.55 + jitter(0.1)]],
      ];
    }
    case "arch":
      return [[], []];
  }
}

export function makePrint({ seed, kind, width, height, gap }: Shape): Print {
  const next = random(seed);
  const jitter = (size: number) => (next() - 0.5) * size;
  const [cx, cy] = [width / 2, height / 2];
  const [rx, ry] = [cx - 2, cy - 2];
  const [cores, deltas] = landmarks(kind, jitter).map((points) =>
    points.map(([x, y]) => [cx + x * rx, cy + y * ry] as const),
  );
  const [waveX, waveY] = [jitter(6.28), jitter(6.28)];

  function direction(x: number, y: number) {
    let angle = 0;
    if (kind === "arch") {
      const rise = Math.exp(-(((y - cy - ry * 0.1) / (ry * 0.55)) ** 2));
      angle = Math.sin(((x - cx) / rx) * Math.PI) * 0.9 * rise;
    }
    for (const core of cores) angle += Math.atan2(y - core[1], x - core[0]) / 2;
    for (const delta of deltas) angle -= Math.atan2(y - delta[1], x - delta[0]) / 2;
    return angle + 0.09 * (Math.sin((x / width) * 7 + waveX) + Math.cos((y / height) * 8 + waveY));
  }

  /** The same direction, turned round if needed so that a line keeps going the way it was. */
  function onward(x: number, y: number, from: number) {
    let angle = direction(x, y);
    while (angle - from > Math.PI / 2) angle -= Math.PI;
    while (angle - from < -Math.PI / 2) angle += Math.PI;
    return angle;
  }

  const inside = (x: number, y: number) =>
    Math.abs((x - cx) / rx) ** 2.2 + Math.abs((y - cy) / ry) ** 2.2 < 1;

  // Points already drawn, in squares one gap wide, so that a line can tell what is close to it.
  type Drawn = { x: number; y: number; line: number; index: number };
  const columns = Math.ceil(width / gap) + 3;
  const drawn = new Map<number, Drawn[]>();
  const square = (x: number, y: number) =>
    (Math.floor(y / gap) + 1) * columns + Math.floor(x / gap) + 1;

  function draw(point: Drawn) {
    const key = square(point.x, point.y);
    const there = drawn.get(key);
    if (there) there.push(point);
    else drawn.set(key, [point]);
  }

  const ownTail = (gap * 1.6) / STEP + 3;
  function crowded(x: number, y: number, distance: number, line: number, index: number) {
    const middle = square(x, y);
    for (let row = -1; row <= 1; row++) {
      for (let column = -1; column <= 1; column++) {
        for (const point of drawn.get(middle + row * columns + column) ?? []) {
          if (point.line === line && Math.abs(point.index - index) < ownTail) continue;
          if ((point.x - x) ** 2 + (point.y - y) ** 2 < distance ** 2) return true;
        }
      }
    }
    return false;
  }

  let line = 0;
  function trace(start: Point): Point[] {
    line++;
    draw({ x: start[0], y: start[1], line, index: 0 });
    const half = (way: 1 | -1) => {
      const points: Point[] = [];
      let [x, y] = start;
      let angle = direction(x, y) + (way === 1 ? 0 : Math.PI);
      for (let index = 1; index < 2600; index++) {
        const first = onward(x, y, angle);
        angle = onward(x + (Math.cos(first) * STEP) / 2, y + (Math.sin(first) * STEP) / 2, first);
        x += Math.cos(angle) * STEP;
        y += Math.sin(angle) * STEP;
        if (!inside(x, y) || crowded(x, y, gap * 0.62, line, way * index)) break;
        points.push([x, y]);
        draw({ x, y, line, index: way * index });
      }
      return points;
    };
    const after = half(1);
    return [...half(-1).reverse(), start, ...after];
  }

  const ridges: Point[][] = [];
  // Each line offers places one gap to either side for the next ones, so the print grows outwards.
  const places: Point[] = [[cores[0]?.[0] ?? cx, (cores[0]?.[1] ?? cy) + gap * 0.8]];
  const scattered = Array.from({ length: 400 }, (): Point => [next() * width, next() * height]);
  for (let at = 0; at < places.length || scattered.length > 0; at++) {
    const place = places[at] ?? scattered.pop();
    if (!place) break;
    if (!inside(...place) || crowded(...place, gap * 0.97, -1, 0)) continue;
    const ridge = trace(place);
    if (ridge.length * STEP < gap * 1.8) continue;
    ridges.push(ridge);
    for (let index = 0; index < ridge.length; index += 2) {
      const [x, y] = ridge[index];
      const before = ridge[Math.max(index - 1, 0)];
      const after = ridge[Math.min(index + 1, ridge.length - 1)];
      const angle = Math.atan2(after[1] - before[1], after[0] - before[0]);
      const [across, down] = [Math.sin(angle) * gap, Math.cos(angle) * gap];
      places.push([x - across, y + down], [x + across, y - down]);
    }
  }
  return { ridges, width, height, gap };
}

/** Inks the ridges, uneven like a real impression and lighter towards the edge. */
export function inkPrint(context: CanvasRenderingContext2D, print: Print, color: string) {
  const { ridges, width, height, gap } = print;
  context.strokeStyle = color;
  context.lineCap = "round";
  ridges.forEach((ridge, number) => {
    for (let index = 0; index < ridge.length - 1; index++) {
      const [x, y] = ridge[index];
      const fromEnd = Math.min(index, ridge.length - 2 - index);
      const uneven = Math.sin(index * 0.21 + number * 2.4) + Math.sin(index * 0.067 + number * 5.1);
      const outward = (x / width - 0.5) ** 2 + (y / height - 0.5) ** 2;
      const pressure = 0.45 + 0.55 * Math.max(0, 1 - (outward * 4) ** 2.2 * 0.75);
      const taper = Math.min(1, 0.45 + fromEnd * 0.12);
      context.lineWidth = Math.max(0.5, gap * (0.54 + uneven * 0.065) * taper * pressure);
      context.beginPath();
      context.moveTo(x, y);
      context.lineTo(...ridge[index + 1]);
      context.stroke();
    }
  });
}

const KINDS: PrintKind[] = ["whorl", "loop-left", "double", "arch", "loop-right"];

/** The print of an Act: always the same for the same id, and finer the more sections it has. */
export function printOf(id: string, units: number) {
  let hash = 7;
  for (const letter of id) hash = (Math.imul(hash, 31) + letter.charCodeAt(0)) >>> 0;
  const gap = Math.min(16, Math.max(5.5, 17 - Math.log(Math.max(units, 1) / 28) * 3.9));
  return { seed: hash, kind: KINDS[hash % KINDS.length], gap };
}
