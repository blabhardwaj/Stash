import MiniSearch from "minisearch";
import type { Save } from "./api.ts";

const FIELDS = ["title", "note", "summary", "points", "songs", "ingredients", "author"];

export function buildIndex(saves: Save[]): MiniSearch {
  const index = new MiniSearch({
    fields: FIELDS,
    searchOptions: { prefix: true, fuzzy: (term) => (term.length > 3 ? 0.2 : false), combineWith: "AND", boost: { title: 3 } },
  });
  index.addAll(saves.map((s) => ({
    id: s.id,
    title: s.title ?? s.url,
    note: s.note ?? "",
    summary: s.data.summary ?? "",
    points: s.data.points?.join(" ") ?? "",
    songs: s.data.songs?.map((x) => `${x.title} ${x.artist}`).join(" ") ?? "",
    ingredients: s.data.ingredients?.join(" ") ?? "",
    author: s.data.author ?? "",
  })));
  return index;
}

export function findIds(index: MiniSearch, query: string): string[] {
  return index.search(query).map((r) => r.id as string);
}
