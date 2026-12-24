import { inkPrint, makePrint, STEP, type Point, type Print } from "./print";

type Box = { x: number; y: number; width: number; height: number };
type Letter = {
  letter: string;
  from: { x: number; y: number; angle: number; size: number };
  to: { x: number; y: number; size: number };
};
type Options = {
  /** Where the print sits in a canvas of this size. */
  place: (width: number, height: number) => Box;
  seed: number;
  text: string;
};

const LENS = 118;
/** Seconds from the start of the reveal: when the letters leave the print, and when all have landed. */
const LIFT = 1.15;
const LANDED = 2.8;

const clamp = (value: number) => Math.min(1, Math.max(0, value));
function ease(value: number) {
  const t = clamp(value);
  return t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
}

/**
 * A large print whose ridges are lines of text. A lens shows the words under the pointer. When
 * asked to reveal a phrase, its letters leave their ridge and settle over an element on the page,
 * which then takes over from the canvas.
 */
export class PrintStage {
  private readonly context: CanvasRenderingContext2D;
  private readonly still = matchMedia("(prefers-reduced-motion: reduce)");
  private readonly dark = matchMedia("(prefers-color-scheme: dark)");
  private readonly watchers: { disconnect(): void }[] = [];
  private text: string;
  private width = 0;
  private height = 0;
  private scale = 1;
  private color = "";
  private font = "";
  private box: Box = { x: 0, y: 0, width: 0, height: 0 };
  private print?: Print;
  private ink?: HTMLCanvasElement;
  private words?: HTMLCanvasElement;
  private letters: Letter[] = [];
  private target?: HTMLElement;
  private revealedAt?: number;
  private pointer?: { x: number; y: number };
  private lens = { x: 0, y: 0, radius: 0 };
  private visible = false;
  private frame = 0;
  private searching = false;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly options: Options,
  ) {
    this.context = canvas.getContext("2d")!;
    this.text = options.text;
    const size = new ResizeObserver(() => this.resize());
    size.observe(canvas);
    const seen = new IntersectionObserver(([entry]) => {
      this.visible = entry.isIntersecting;
      if (this.visible) this.play();
    });
    seen.observe(canvas);
    this.watchers.push(size, seen);
    this.dark.addEventListener("change", this.rebuild);
    void document.fonts.ready.then(this.rebuild);
  }

  destroy() {
    cancelAnimationFrame(this.frame);
    this.visible = false;
    this.watchers.forEach((watcher) => watcher.disconnect());
    this.dark.removeEventListener("change", this.rebuild);
  }

  /** The pointer's place on the page, or nothing when it has left. */
  point(place?: { clientX: number; clientY: number }) {
    if (!place) {
      this.pointer = undefined;
      return;
    }
    const bounds = this.canvas.getBoundingClientRect();
    const [x, y] = [place.clientX - bounds.left, place.clientY - bounds.top];
    const { box } = this;
    const over = x > box.x && x < box.x + box.width && y > box.y && y < box.y + box.height;
    this.pointer = over ? { x, y } : undefined;
  }

  /** While an answer is being found, the lens hurries about the print. */
  search(searching: boolean) {
    this.searching = searching;
  }

  /** Lifts the words of ``target`` out of the print. ``text`` is the passage they belong to. */
  reveal(target: HTMLElement, text = this.text) {
    this.target = target;
    this.text = text;
    this.searching = false;
    this.rebuild();
    this.revealedAt = performance.now();
    this.play();
  }

  reset() {
    if (this.target) this.target.style.opacity = "0";
    this.target = undefined;
    this.revealedAt = undefined;
    this.rebuild();
  }

  private resize() {
    const { clientWidth, clientHeight } = this.canvas;
    if (clientWidth !== this.width || clientHeight !== this.height) this.rebuild();
  }

  private readonly rebuild = () => {
    this.width = this.canvas.clientWidth;
    this.height = this.canvas.clientHeight;
    if (!this.width || !this.height) return;
    this.scale = Math.min(2, devicePixelRatio);
    this.canvas.width = this.width * this.scale;
    this.canvas.height = this.height * this.scale;
    const style = getComputedStyle(this.canvas);
    this.color = style.color;
    this.font = style.fontFamily;
    this.box = this.options.place(this.width, this.height);
    const { width, height } = this.box;
    const gap = this.width < 700 ? 11 : 12.5;
    this.print = makePrint({ seed: this.options.seed, kind: "whorl", width, height, gap });
    this.ink = this.layer((context) => inkPrint(context, this.print!, this.color));
    this.words = this.layer((context) => this.write(context, this.print!));
    this.measureTarget();
    if (this.lens.radius === 0) {
      this.lens = { x: this.box.x + width * 0.42, y: this.box.y + height * 0.34, radius: 0 };
    }
    this.draw(performance.now());
  };

  private layer(paint: (context: CanvasRenderingContext2D) => void) {
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(this.box.width * this.scale);
    canvas.height = Math.ceil(this.box.height * this.scale);
    const context = canvas.getContext("2d")!;
    context.scale(this.scale, this.scale);
    paint(context);
    return canvas;
  }

  /** Sets the text along the ridges, with the phrase to reveal on a long one near the middle. */
  private write(context: CanvasRenderingContext2D, { ridges, gap }: Print) {
    const { text, box } = this;
    const size = gap * 0.84;
    context.font = `600 ${size}px ${this.font}`;
    context.fillStyle = this.color;
    context.textAlign = "center";
    context.textBaseline = "middle";
    const widths = new Map<string, number>();
    const widthOf = (letter: string) => {
      const known = widths.get(letter) ?? context.measureText(letter).width + 0.15;
      widths.set(letter, known);
      return known;
    };
    const measure = (words: string) => [...words].reduce((sum, letter) => sum + widthOf(letter), 0);

    const phrase = this.target?.textContent ?? "";
    const phraseAt = phrase ? text.indexOf(phrase) : -1;
    const phraseWidth = measure(phrase);
    const phraseEnd = phraseAt + phrase.length;
    let chosen: Point[] | undefined;
    if (phraseAt >= 0) {
      const lengthOf = (ridge: Point[]) => (ridge.length - 1) * STEP;
      const longest = Math.max(...ridges.map(lengthOf));
      const needed = Math.min(phraseWidth * 1.5, longest * 0.9);
      const distance = ([x, y]: Point) => Math.hypot(x - box.width * 0.45, y - box.height * 0.3);
      const middle = (ridge: Point[]) => ridge[ridge.length >> 1];
      chosen = ridges
        .filter((ridge) => lengthOf(ridge) >= needed)
        .sort((a, b) => distance(middle(a)) - distance(middle(b)))[0];
    }

    this.letters = [];
    let index = 0;
    let lifted = false;
    for (const ridge of ridges) {
      const middle = ridge.length >> 1;
      const ahead = ridge[Math.min(middle + 2, ridge.length - 1)];
      const points = ahead[0] < ridge[middle][0] ? ridge.toReversed() : ridge;
      const length = (points.length - 1) * STEP;
      let along = 0;
      if (ridge === chosen) {
        // Start far enough back in the text for the phrase to fall in the middle of the ridge.
        const room = Math.max(0, (length - phraseWidth) / 2);
        index = phraseAt;
        let used = 0;
        while (index > 0 && used + widthOf(text[index - 1]) < room) used += widthOf(text[--index]);
        along = room - used;
        lifted = true;
      }
      for (; ; index = (index + 1) % text.length) {
        const letter = text[index];
        const width = widthOf(letter);
        if (along + width > length) break;
        const place = (along + width / 2) / STEP;
        const start = Math.min(points.length - 2, Math.floor(place));
        const [a, b] = [points[start], points[start + 1]];
        const x = a[0] + (b[0] - a[0]) * (place - start);
        const y = a[1] + (b[1] - a[1]) * (place - start);
        const angle = Math.atan2(b[1] - a[1], b[0] - a[0]);
        along += width;
        if (
          lifted &&
          index >= phraseAt &&
          index < phraseEnd &&
          this.letters.length < phrase.length
        ) {
          const from = { x: box.x + x, y: box.y + y, angle, size };
          this.letters.push({ letter, from, to: from });
        } else if (letter !== " ") {
          context.save();
          context.translate(x, y);
          context.rotate(angle);
          context.fillText(letter, 0, 0);
          context.restore();
        }
      }
    }
  }

  /** Finds where each letter of the phrase stands in the element that is to show it. */
  private measureTarget() {
    const words = this.target?.firstChild;
    if (!this.target || !words) return;
    const bounds = this.canvas.getBoundingClientRect();
    const size = parseFloat(getComputedStyle(this.target).fontSize);
    const range = document.createRange();
    this.letters.forEach((letter, index) => {
      range.setStart(words, index);
      range.setEnd(words, index + 1);
      const place = range.getBoundingClientRect();
      letter.to = {
        x: place.left + place.width / 2 - bounds.left,
        y: place.top + place.height / 2 - bounds.top,
        size,
      };
    });
  }

  private play() {
    cancelAnimationFrame(this.frame);
    this.frame = requestAnimationFrame((now) => {
      this.draw(now);
      if (this.visible && !this.settled(now)) this.play();
    });
  }

  private settled(now: number) {
    if (this.revealedAt === undefined) return this.still.matches;
    return this.still.matches || now - this.revealedAt > (LANDED + 1) * 1000;
  }

  private draw(now: number) {
    const { context, ink, words, box, width, height } = this;
    if (!ink || !words) return;
    const revealing = this.revealedAt !== undefined;
    const time = !revealing ? 0 : this.still.matches ? LANDED + 1 : (now - this.revealedAt!) / 1000;
    if (!revealing) this.moveLens(now);
    const radius = this.lens.radius + ease(time / LIFT) * Math.hypot(box.width, box.height);

    context.setTransform(this.scale, 0, 0, this.scale, 0, 0);
    context.clearRect(0, 0, width, height);
    context.drawImage(ink, box.x, box.y, box.width, box.height);
    context.save();
    context.beginPath();
    context.arc(this.lens.x, this.lens.y, radius, 0, Math.PI * 2);
    context.clip();
    context.clearRect(0, 0, width, height);
    context.globalAlpha = 1 - 0.88 * ease((time - 0.85) / 0.8);
    context.drawImage(words, box.x, box.y, box.width, box.height);
    context.restore();

    const landed = time >= LANDED;
    if (this.target) this.target.style.opacity = landed ? "1" : "0";
    if (landed) return;
    context.fillStyle = this.color;
    context.textAlign = "center";
    context.textBaseline = "middle";
    this.letters.forEach(({ letter, from, to }, index) => {
      if (letter === " " || Math.hypot(from.x - this.lens.x, from.y - this.lens.y) > radius) return;
      const flown = ease((time - LIFT - (index / this.letters.length) * 0.55) / 1.05);
      context.save();
      context.translate(
        from.x + (to.x - from.x) * flown,
        from.y + (to.y - from.y) * flown - Math.sin(flown * Math.PI) * 40,
      );
      context.rotate(from.angle * (1 - flown));
      context.font = `600 ${from.size + (to.size - from.size) * flown}px ${this.font}`;
      context.fillText(letter, 0, 0);
      context.restore();
    });
  }

  /** The lens follows the pointer, or wanders when there is none. */
  private moveLens(now: number) {
    const { box, lens } = this;
    const turn = now / (this.searching ? 420 : 3400);
    const reach = this.searching ? 0.3 : 0.2;
    const wander = {
      x: box.x + box.width * (0.46 + reach * Math.cos(turn)),
      y: box.y + box.height * (0.38 + reach * 0.7 * Math.sin(turn * 1.3)),
    };
    const goal = (!this.searching && this.pointer) || wander;
    if (this.still.matches) {
      this.lens = { x: box.x + box.width * 0.42, y: box.y + box.height * 0.34, radius: LENS };
      return;
    }
    lens.x += (goal.x - lens.x) * 0.11;
    lens.y += (goal.y - lens.y) * 0.11;
    lens.radius += (LENS - lens.radius) * 0.08;
  }
}
