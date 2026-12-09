import type { Kind, Save } from "./src/api.ts";
import { buildIndex, findIds } from "./src/search.ts";

const SAVES = 2000;
const RUNS = 1000;
const WORDS = ("paneer gravy dal rajma biryani masala chai coffee cafe delhi mumbai python postgres search index vector " +
  "kesariya yellow onion garlic ginger tomato butter cream trek hike beach goa review guide tips best easy quick crispy " +
  "spicy sweet camera lens focus budget rent lease savings notice repair garden balcony plant soil water").split(" ");
const KINDS: Kind[] = ["recipe", "video", "article", "reel", "pdf", "song"];
const QUERIES = ["p", "pa", "pan", "pane", "paneer", "paneer g", "paneer gravy", "panner", "goa beach", "postgres ind", "camera foc"];

let seed = 7;
const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const text = (n: number) => Array.from({ length: n }, () => WORDS[Math.floor(random() * WORDS.length)]).join(" ");

const saves: Save[] = Array.from({ length: SAVES }, (_, i) => ({
  id: String(i), url: `https://example.com/${i}`, status: "ready", kind: KINDS[i % KINDS.length], title: text(5), note: null, image_url: null,
  created_at: "2026-01-01T00:00:00Z", opened_at: null,
  data: { summary: text(25), points: [text(12), text(12), text(12)], ingredients: [text(2), text(2), text(3)], author: text(2) },
}));

const index = buildIndex(saves);
QUERIES.forEach((q) => findIds(index, q));
const times = Array.from({ length: RUNS }, (_, i) => {
  const start = performance.now();
  findIds(index, QUERIES[i % QUERIES.length]);
  return performance.now() - start;
}).sort((a, b) => a - b);

const at = (share: number) => times[Math.floor(RUNS * share)].toFixed(1);
console.log(`${SAVES} saves, ${RUNS} searches: median ${at(0.5)} ms, p95 ${at(0.95)} ms`);
