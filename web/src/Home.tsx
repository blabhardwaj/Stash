import { useState } from "react";
import { Add } from "./Add";
import type { Kind, Me, Save } from "./api";
import { caption, Dock, go, Icon, KINDS, Menu, name, openSave, Orb, Row, TopBar } from "./ui";

const TILES = 4;
const PAGE = 30;
const SORTS = ["Newest", "Oldest", "Not opened"] as const;
type Sort = (typeof SORTS)[number];

export function Home({ me, saves, onAdded }: { me: Me; saves: Save[]; onAdded: () => Promise<void> }) {
  const [kind, setKind] = useState<Kind | null>(null);
  const [sort, setSort] = useState<Sort>("Newest");
  const [limit, setLimit] = useState(PAGE);

  const ready = saves.filter((s) => s.status === "ready");
  const kinds = (Object.keys(KINDS) as Kind[]).map((k) => ({ k, n: ready.filter((s) => s.kind === k).length })).filter((x) => x.n);
  const waiting = kind ? [] : saves.filter((s) => s.status === "processing");
  let shown = saves.filter((s) => s.status !== "processing" && (!kind || (s.kind === kind && s.status === "ready")));
  if (sort === "Oldest") shown = [...shown].reverse();
  if (sort === "Not opened") shown = shown.filter((s) => !s.opened_at);
  const tiles = shown.filter((s) => s.status === "ready").slice(0, TILES);
  const rest = shown.filter((s) => !tiles.includes(s));
  const plain = !kind && sort === "Newest";
  const reset = () => { setKind(null); setSort("Newest"); };

  return (
    <main className="wide">
      <TopBar title="Stash" left={<button className="round letter" aria-label="You" onClick={() => go("/you")}>{me.name[0].toUpperCase()}</button>}>
        <Add onAdded={onAdded} />
        {saves.length > 0 && (
          <Menu icon="sliders" label="Filter and sort" badge={Number(!!kind) + Number(sort !== "Newest")}>
            {(close) => (
              <>
                <div className="menu-title"><h2>Filter and sort</h2><button className="text" onClick={reset}>Reset</button></div>
                <div className="segments">
                  {SORTS.map((s) => <button key={s} aria-pressed={s === sort} onClick={() => setSort(s)}>{s}</button>)}
                </div>
                <h3>Kind</h3>
                <div className="chips wrap">
                  {kinds.map(({ k, n }) => (
                    <button key={k} aria-pressed={k === kind} onClick={() => setKind(k === kind ? null : k)}>
                      <Icon of={KINDS[k].icon} />{KINDS[k].many} <small>{n}</small>
                    </button>
                  ))}
                </div>
                <button className="main-button" onClick={close}>Show {shown.length} {shown.length === 1 ? "save" : "saves"}</button>
              </>
            )}
          </Menu>
        )}
      </TopBar>

      {saves.length === 0 ? <Empty /> : (
        <>
          <div className="chips" role="group" aria-label="Kinds">
            <button aria-pressed={!kind} onClick={() => setKind(null)}>All <small>{saves.length}</small></button>
            {kinds.map(({ k, n }) => (
              <button key={k} aria-pressed={k === kind} onClick={() => setKind(k)}>
                <span className={`dot ${k}`}><Icon of={KINDS[k].icon} /></span>{KINDS[k].many} <small>{n}</small>
              </button>
            ))}
          </div>
          {plain && <Counts saves={saves} />}
          {waiting.length > 0 && <ul className="box rows">{waiting.map((s) => <Row key={s.id} save={s} />)}</ul>}
          <ul className="tiles">
            {tiles.map((s) => (
              <li key={s.id}>
                <button className={`tile ${s.kind}`} onClick={() => openSave(s)}>
                  {s.image_url && <img src={s.image_url} alt="" referrerPolicy="no-referrer" />}
                  <span className="tag">{KINDS[s.kind].one}</span>
                  <strong>{name(s)}</strong>
                  <small>{caption(s)}</small>
                </button>
              </li>
            ))}
          </ul>
          {rest.length > 0 && (
            <section className="box">
              <div className="box-top"><h2>{plain ? "Earlier" : "More"}</h2><em>{sort === "Oldest" ? "Oldest first" : "Newest first"}</em></div>
              <ul className="rows">{rest.slice(0, limit).map((s) => <Row key={s.id} save={s} />)}</ul>
              {rest.length > limit && <button className="soft-button" onClick={() => setLimit(limit + PAGE)}>Show more</button>}
            </section>
          )}
          {shown.length === 0 && waiting.length === 0 && <p className="nothing">Nothing here.</p>}
        </>
      )}
      <Dock at="home" />
    </main>
  );
}

function Counts({ saves }: { saves: Save[] }) {
  const today = new Date().setHours(0, 0, 0, 0);
  const weekStart = new Date(today).setDate(new Date(today).getDate() - 6);
  const since = (start: number) => saves.filter((s) => Date.parse(s.created_at) >= start).length;
  return (
    <dl className="counts">
      <div><dd>{saves.length}</dd><dt>{saves.length === 1 ? "save" : "saves"} in total</dt></div>
      <div><dd>{since(weekStart)}</dd><dt>this week</dt></div>
      <div><dd>{since(today)}</dd><dt>today</dt></div>
    </dl>
  );
}

const Empty = () => (
  <section className="empty">
    <Orb />
    <h2>Nothing saved yet</h2>
    <p>Press + to start</p>
    <ul className="box rows">
      <li className="row"><span className="cover link"><Icon of="link" /></span><span><strong>Paste a link</strong><small>A reel, video, article, recipe, song or repo</small></span></li>
      <li className="row"><span className="cover pdf"><Icon of="file" /></span><span><strong>Add a PDF</strong><small>Up to 10 MB</small></span></li>
      <li className="row"><span className="cover screenshot"><Icon of="image" /></span><span><strong>Add a screenshot</strong><small>PNG, JPEG or WebP</small></span></li>
    </ul>
  </section>
);
