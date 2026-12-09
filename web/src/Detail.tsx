import { useEffect, useState, type FormEvent } from "react";
import { api, type Change, type FullSave, type Save } from "./api";
import { LyricCards } from "./LyricCards";
import { Back, count, Cover, duration, Icon, KINDS, Menu, message, name, openOriginal, Round, TopBar } from "./ui";

const NUMBER = "(?:\\d+\\s+\\d+/\\d+|\\d+(?:[.,/]\\d+)?\\s*[¼½¾⅓⅔⅛]?|[¼½¾⅓⅔⅛])";
const UNIT = "(?:kg|g|mg|ml|l|lit(?:re|er)s?|oz|ounces?|lbs?|pounds?|cups?|tbsps?|tablespoons?|tsps?|teaspoons?|cloves?|slices?|cans?|tins?|inch(?:es)?)";
const AMOUNT = new RegExp(`^(${NUMBER}(?:\\s*[-–]\\s*${NUMBER})?(?:\\s*${UNIT}\\b\\.?)?)\\s+(?:of\\s+)?(\\D.*)$`, "i");
const ORIGINAL: Partial<Record<Save["kind"], string>> = {
  recipe: "Open the recipe", article: "Read the original", video: "Watch the video", reel: "Watch the reel",
  pdf: "Open the PDF", screenshot: "Open the screenshot", song: "Open in Spotify", repo: "Open on GitHub",
};

interface Props {
  save: Save;
  onChange: (id: string, what: Change) => Promise<void>;
  onRemove: (id: string) => Promise<void>;
}

export function Detail({ save, onChange, onRemove }: Props) {
  const { data, kind } = save;
  const [full, setFull] = useState<FullSave | null>(null);
  const [editing, setEditing] = useState<"title" | "delete" | null>(null);
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState("");
  const ready = save.status === "ready";

  useEffect(() => { api.one(save.id).then(setFull, () => undefined); }, [save.id, save.status]);
  useEffect(() => {
    if (ready && !save.opened_at) onChange(save.id, { opened: true }).catch(() => undefined);
  }, [ready, save.id, save.opened_at, onChange]);

  const attempt = (work: Promise<void>, then: () => void = () => undefined) =>
    work.then(() => { setError(""); then(); }, (e) => setError(message(e)));
  const points = data.points ?? [];
  const songs = data.songs ?? [];

  const menu = (close: () => void) => {
    if (editing === "title") {
      const submit = (e: FormEvent<HTMLFormElement>) => {
        e.preventDefault();
        void attempt(onChange(save.id, { title: String(new FormData(e.currentTarget).get("title")) }), close);
      };
      return (
        <form onSubmit={submit}>
          <label className="field">Title<input name="title" defaultValue={name(save)} maxLength={200} required autoFocus /></label>
          <div className="pair"><button type="button" className="soft-button" onClick={close}>Cancel</button><button className="main-button">Save title</button></div>
        </form>
      );
    }
    if (editing === "delete") {
      return (
        <>
          <p className="ask">Delete this save? It can't be undone.</p>
          <div className="pair"><button className="soft-button" onClick={close}>Keep it</button><button className="main-button danger" onClick={() => attempt(onRemove(save.id))}>Delete</button></div>
        </>
      );
    }
    return (
      <>
        {ready && <button className="menu-item" onClick={() => { close(); setWriting(true); }}><span className="menu-icon"><Icon of="page" /></span>{save.note ? "Edit your note" : "Add a note"}</button>}
        {ready && <button className="menu-item" onClick={() => setEditing("title")}><span className="menu-icon"><Icon of="pen" /></span>Edit title</button>}
        <button className="menu-item danger" onClick={() => setEditing("delete")}><span className="menu-icon"><Icon of="trash" /></span>Delete save</button>
      </>
    );
  };

  return (
    <main>
      <TopBar title={ready ? KINDS[kind].one : "Save"} left={<Back />}>
        <Round icon="out" label="Open the original" onClick={() => openOriginal(save)} />
        <Menu icon="more" label="More" onClose={() => setEditing(null)}>{menu}</Menu>
      </TopBar>
      {error && <p role="alert" className="error">{error}</p>}

      <Hero save={save} onNote={() => setWriting(true)} />
      {(save.note || writing) && (
        <Note key={String(writing)} text={save.note ?? ""} writing={writing} onEdit={() => setWriting(true)} onCancel={() => setWriting(false)}
          onSave={(note) => attempt(onChange(save.id, { note }), () => setWriting(false))} />
      )}
      {save.status === "failed" && <section className="box"><p>Stash couldn't read this one. The link is safe, and you can still open it.</p></section>}
      {data.reason && <section className="box"><p>{data.reason}.</p></section>}
      {data.summary && kind !== "repo" && kind !== "recipe" && (
        <section className="box"><h2><i>{kind === "screenshot" ? "What it says" : "The gist"}</i></h2><p>{data.summary}</p></section>
      )}
      {points.length > 0 && (kind === "video" || kind === "reel" ? (
        <section className="lines"><em>The {kind} in {count(points.length, "line")}</em><ul>{points.map((x, i) => <li key={i}>{x}</li>)}</ul></section>
      ) : (
        <section className="box"><h2><i>Main points,</i> in order</h2><ol className="numbered">{points.map((x, i) => <li key={i}>{x}</li>)}</ol></section>
      ))}
      {!!data.ingredients?.length && <section className="box"><h2><i>Ingredients,</i> tap what you have</h2><Ingredients items={data.ingredients} /></section>}
      {!!data.steps?.length && (
        <section className="box">
          <h2><i>Steps{data.minutes ? "," : ""}</i>{data.minutes ? ` about ${duration(data.minutes)}` : ""}</h2>
          <ol className="numbered">{data.steps.map((x, i) => <li key={i}>{x}</li>)}</ol>
        </section>
      )}
      {!!data.topics?.length && <section className="box"><h2><i>Topics</i></h2><div className="chips wrap">{data.topics.map((t) => <span key={t}>{t}</span>)}</div></section>}
      {kind === "song" && songs[0] && full?.body && <LyricCards song={songs[0]} cover={save.image_url} lyrics={full.body} />}
      {kind !== "song" && songs.length > 0 && (
        <section className="box">
          <h2><i>Songs</i> in this</h2>
          <ul className="rows">
            {songs.map((x) => (
              <li key={x.track_id}>
                <a className="row" href={x.spotify_url} target="_blank" rel="noreferrer">
                  <Cover src={x.image_url} kind="song" /><span><strong>{x.title}</strong><small>{x.artist}</small></span><Icon of="out" />
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
      {kind !== "song" && full?.body && (
        <details className="box"><summary>Full text, {count(full.body.split(/\s+/).length, "word")}</summary><p className="full-text">{full.body}</p></details>
      )}
      <button className="main-button original" onClick={() => openOriginal(save)}>{(ready && ORIGINAL[kind]) || "Open the link"}</button>
    </main>
  );
}

function Hero({ save, onNote }: { save: Save; onNote: () => void }) {
  const { data, kind } = save;
  const ready = save.status === "ready";
  const by = data.author ? ` by ${data.author}` : data.site ? ` from ${data.site}` : "";
  const tags = (
    <div className="tags">
      <span className="tag"><Icon of={KINDS[kind].icon} />{ready ? KINDS[kind].one + by : "Saving…"}</span>
      {ready && !save.note && <button className="tag add-note" onClick={onNote}><Icon of="pen" />Add a note</button>}
    </div>
  );
  const image = save.image_url && <img src={save.image_url} alt="" referrerPolicy="no-referrer" />;

  if (kind === "video" || kind === "reel") {
    return (
      <section className="video-hero">
        <button className={`screen ${kind}`} aria-label={`Watch the ${kind}`} onClick={() => openOriginal(save)}>{image}<span className="play"><Icon of="play" /></span></button>
        <div>{tags}<h2>{name(save)}</h2></div>
      </section>
    );
  }
  if (kind === "song") {
    return (
      <section className="hero song">
        {tags}
        <div className="song-top"><Cover src={save.image_url} kind="song" /><div><h2>{name(save)}</h2><p>{data.author}</p></div></div>
      </section>
    );
  }
  const facts = [
    [data.minutes && duration(data.minutes), "in total"], [data.servings, "servings"], [data.ingredients?.length, "ingredients"],
    [data.read_minutes, "min read"], [data.pages, "pages"], [data.language, "language"],
    [data.stars?.toLocaleString("en", { notation: "compact" }), "stars"], [data.license, "licence"], [data.points?.length, "main points"],
  ].filter(([value]) => value).slice(0, 3);
  const pictured = kind !== "repo" && image;
  return (
    <section className={`hero ${kind}${pictured ? " pictured" : ""}`}>
      {pictured}
      {tags}
      <h2>{name(save)}</h2>
      {kind === "repo" && data.summary && <p>{data.summary}</p>}
      {facts.length > 0 && <dl>{facts.map(([value, label]) => <div key={label}><dd>{value}</dd><dt>{label}</dt></div>)}</dl>}
    </section>
  );
}

interface NoteProps {
  text: string;
  writing: boolean;
  onEdit: () => void;
  onCancel: () => void;
  onSave: (note: string) => void;
}

function Note({ text, writing, onEdit, onCancel, onSave }: NoteProps) {
  const [draft, setDraft] = useState(text);
  return (
    <section className="your-note">
      <div className="box-top"><em><Icon of="pen" />Your note</em>{!writing && <button className="text" onClick={onEdit}>Edit</button>}</div>
      {writing ? (
        <>
          <textarea aria-label="Your note" value={draft} maxLength={5000} rows={3} autoFocus onChange={(e) => setDraft(e.target.value)} />
          <div className="pair"><button className="soft-button" onClick={onCancel}>Cancel</button><button className="main-button" onClick={() => onSave(draft)}>Save note</button></div>
        </>
      ) : <p>{text}</p>}
    </section>
  );
}

const Ingredients = ({ items }: { items: string[] }) => (
  <ul className="ingredients">
    {items.map((item, i) => {
      const found = AMOUNT.exec(item);
      return <li key={i}><label><input type="checkbox" /><span>{found ? found[2] : item}</span>{found && <b>{found[1]}</b>}</label></li>;
    })}
  </ul>
);
