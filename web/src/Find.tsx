import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Kind, type Save } from "./api";
import { buildIndex, findIds } from "./search";
import { caption, count, Dock, go, Icon, KINDS, name, openSave, Row } from "./ui";

const SERVER_SEARCH_MS = 400;
const ROWS = 30;
const KEEP = "stash-search";

export function Find({ saves }: { saves: Save[] }) {
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(() => sessionStorage.getItem(KEEP) ?? "");
  const [fromServer, setFromServer] = useState<string[]>([]);
  const [kind, setKind] = useState<Kind | null>(null);
  const index = useMemo(() => buildIndex(saves), [saves]);
  const q = query.trim();

  useEffect(() => {
    sessionStorage.setItem(KEEP, q);
    setFromServer([]);
    if (!q) return;
    let stale = false;
    const timer = setTimeout(() => {
      api.search(q).then((ids) => { if (!stale) setFromServer(ids); }, () => undefined);
    }, SERVER_SEARCH_MS);
    return () => { stale = true; clearTimeout(timer); };
  }, [q]);

  const pool = useMemo(() => {
    if (!q) return saves;
    const byId = new Map(saves.map((s) => [s.id, s]));
    return [...new Set([...findIds(index, q), ...fromServer])].flatMap((id) => byId.get(id) ?? []);
  }, [saves, index, q, fromServer]);
  const kinds = (Object.keys(KINDS) as Kind[]).filter((k) => pool.some((s) => s.kind === k && s.status === "ready"));
  const picked = kind && kinds.includes(kind) ? kind : null;
  const shown = pool.filter((s) => !picked || (s.kind === picked && s.status === "ready"));
  const best = q && shown[0]?.status === "ready" ? shown[0] : null;
  const rest = (best ? shown.slice(1) : shown).slice(0, ROWS);

  return (
    <main>
      <div className="search-top">
        <div className="search-field">
          <Icon of="search" />
          <input ref={input} type="search" aria-label="Search your stash" placeholder="Search your stash" value={query} autoFocus
            onChange={(e) => setQuery(e.target.value)} />
          {query && <button aria-label="Clear" onClick={() => { setQuery(""); input.current?.focus(); }}><Icon of="close" /></button>}
        </div>
        <button className="text" onClick={() => { sessionStorage.removeItem(KEEP); go("/"); }}>Cancel</button>
      </div>
      <div className="chips" role="group" aria-label="Kinds">
        <button aria-pressed={!picked} onClick={() => setKind(null)}>All</button>
        {kinds.map((k) => <button key={k} aria-pressed={k === picked} onClick={() => setKind(k)}>{KINDS[k].many}</button>)}
      </div>
      <p className="found" role="status">{q ? count(shown.length, "result") : "Your latest saves"}</p>
      {best && (
        <button className={`best ${best.kind}`} onClick={() => openSave(best)}>
          <span className="tag">Best match, {best.kind === "pdf" ? "PDF" : KINDS[best.kind].one.toLowerCase()}</span>
          <strong>{name(best)}</strong>
          <small>{best.note || best.data.summary || best.data.ingredients?.slice(0, 4).join(", ") || caption(best)}</small>
        </button>
      )}
      {rest.length > 0 && <ul className="box rows">{rest.map((s) => <Row key={s.id} save={s} />)}</ul>}
      {q && shown.length === 0 && <p className="nothing">No match. Try fewer words.</p>}
      <Dock at="search" />
    </main>
  );
}
