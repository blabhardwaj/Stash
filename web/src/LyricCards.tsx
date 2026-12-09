import { useEffect, useMemo, useRef, useState } from "react";
import type { Song } from "./api";
import { Round } from "./ui";

const WIDTH = 1080;
const MARGIN = 84;
const LINE = 76;
const COVER = 150;
const MAX_LINES = 6;
const BACKGROUNDS = [
  { name: "Teal", fill: "#17616c", ink: "#fff" },
  { name: "Purple", fill: "#5b35d5", ink: "#fff" },
  { name: "Red", fill: "#c43d2b", ink: "#fff" },
  { name: "Black", fill: "#17171a", ink: "#fff" },
  { name: "Mint", fill: "#cfe9dd", ink: "#143a2c" },
];
type Background = (typeof BACKGROUNDS)[number];

const picture = (src: string | null) => new Promise<HTMLImageElement | null>((done) => {
  if (!src) return done(null);
  const image = new Image();
  image.crossOrigin = "anonymous";
  image.onload = () => done(image);
  image.onerror = () => done(null);
  image.src = src;
});

export function LyricCards({ song, cover, lyrics }: { song: Song; cover: string | null; lyrics: string }) {
  const lines = useMemo(() => lyrics.split("\n").map((l) => l.trim()).filter(Boolean), [lyrics]);
  const sheet = useRef<HTMLDialogElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [picked, setPicked] = useState<number[]>([]);
  const [background, setBackground] = useState(BACKGROUNDS[0]);
  const toggle = (i: number) =>
    setPicked((now) => (now.includes(i) ? now.filter((x) => x !== i) : now.length < MAX_LINES ? [...now, i].sort((a, b) => a - b) : now));

  useEffect(() => {
    let stale = false;
    const font = document.fonts.load("600 60px 'Instrument Sans'").catch(() => undefined);
    void Promise.all([picture(cover), picture("/icon.png"), font]).then(([art, mark]) => {
      if (!stale && canvas.current) draw(canvas.current, picked.map((i) => lines[i]), song, background, art, mark);
    });
    return () => { stale = true; };
  }, [picked, background, cover, lines, song]);

  const save = () => canvas.current?.toBlob((blob) => {
    if (!blob) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "lyrics.png";
    link.click();
    URL.revokeObjectURL(link.href);
  });

  return (
    <section className="box">
      <div className="box-top"><h2><i>Lyrics</i></h2><button className="soft-button small" onClick={() => sheet.current?.showModal()}>Make a card</button></div>
      <p className="lyrics">{lyrics}</p>
      <dialog ref={sheet} className="sheet" aria-label="Make a card" onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
        <div className="sheet-body">
          <div className="box-top">
            <div><h2><i>Make a</i> card</h2><small>{picked.length} of up to {MAX_LINES} lines</small></div>
            <div className="tags">
              {picked.length > 0 && <button className="text" onClick={() => setPicked([])}>Clear</button>}
              <Round icon="close" label="Close" onClick={() => sheet.current?.close()} />
            </div>
          </div>
          <div className="pick">
            {lines.map((line, i) => <button key={i} aria-pressed={picked.includes(i)} onClick={() => toggle(i)}>{line}</button>)}
          </div>
          <div className="swatches" role="group" aria-label="Background">
            <span>Background</span>
            {BACKGROUNDS.map((b) => (
              <button key={b.name} aria-label={b.name} aria-pressed={b === background} onClick={() => setBackground(b)}
                style={{ background: b.fill }} />
            ))}
          </div>
          <canvas ref={canvas} width={WIDTH} height={620} role="img" aria-label={`Lyric card for ${song.title}`} />
          <button className="main-button" disabled={!picked.length} onClick={save}>Save card</button>
        </div>
      </dialog>
    </section>
  );
}

function wrap(c: CanvasRenderingContext2D, text: string, width: number): string[] {
  const rows = [""];
  for (const word of text.split(" ")) {
    const last = rows[rows.length - 1];
    const longer = `${last} ${word}`.trim();
    if (c.measureText(longer).width <= width || !last) rows[rows.length - 1] = longer;
    else rows.push(word);
  }
  return rows;
}

function tile(c: CanvasRenderingContext2D, image: HTMLImageElement, x: number, y: number, size: number, round: number) {
  const side = Math.min(image.width, image.height);
  c.save();
  c.beginPath();
  c.roundRect(x, y, size, size, round);
  c.clip();
  c.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, x, y, size, size);
  c.restore();
}

function draw(canvas: HTMLCanvasElement, lines: string[], song: Song, b: Background, art: HTMLImageElement | null, mark: HTMLImageElement | null) {
  const c = canvas.getContext("2d")!;
  const font = (weight: number, size: number) => `${weight} ${size}px "Instrument Sans", system-ui, sans-serif`;
  c.font = font(600, 60);
  const rows = (lines.length ? lines : ["Pick a line above"]).flatMap((l) => wrap(c, l, WIDTH - MARGIN * 2));
  const top = MARGIN + COVER + 110;
  canvas.height = top + rows.length * LINE + 150;

  c.fillStyle = b.fill;
  c.fillRect(0, 0, WIDTH, canvas.height);

  if (art) tile(c, art, MARGIN, MARGIN, COVER, 24);
  const x = art ? MARGIN + COVER + 36 : MARGIN;
  c.fillStyle = b.ink;
  c.font = font(600, 48);
  c.fillText(song.title, x, MARGIN + 66, WIDTH - MARGIN - x);
  c.font = font(400, 40);
  c.fillText(song.artist, x, MARGIN + 122, WIDTH - MARGIN - x);
  c.font = font(600, 60);
  rows.forEach((row, i) => c.fillText(row, MARGIN, top + i * LINE));
  const foot = canvas.height - MARGIN - 64;
  if (mark) tile(c, mark, MARGIN, foot, 64, 18);
  c.font = font(500, 42);
  c.fillText("Stash", mark ? MARGIN + 84 : MARGIN, foot + 46);
}
