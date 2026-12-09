import { useRef, type ReactNode } from "react";
import { ApiError, type Kind, type Save } from "./api";

const ICONS = {
  back: "M15 5l-7 7 7 7",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M18 6L6 18",
  sliders: "M4 8h9M19 8h1M4 16h1M11 16h9M16 5.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5ZM8 13.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5Z",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  out: "M7 17L17 7M9 7h8v8",
  pen: "M4 20l1-4L16 5l3 3L8 19l-4 1Z",
  trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  search: "M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13ZM15.5 15.5L20 20",
  grid: "M5 5h.01M12 5h.01M19 5h.01M5 12h.01M12 12h.01M19 12h.01M5 19h.01M12 19h.01M19 19h.01",
  note: "M9 18V6l10-2v12M6.5 15.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5ZM16.5 13.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5Z",
  fork: "M7 4v16M4 4v4a3 3 0 0 0 6 0V4M17 20V4c-3 2-4 5-4 9h4",
  page: "M6 3h12v18H6ZM9 8h6M9 12h6M9 16h3",
  play: "M8 5l11 7-11 7Z",
  reel: "M4 4h16v16H4ZM4 9h16M9 4l2 5M14 4l2 5M10 12l5 2.5-5 2.5Z",
  file: "M6 3h8l4 4v14H6ZM14 3v4h4",
  image: "M4 5h16v14H4ZM4 16l5-5 4 4 2-2 5 5M15.5 9h.01",
  code: "M8 7l-5 5 5 5M16 7l5 5-5 5",
  globe: "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18ZM3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18",
  link: "M10 14l4-4M9 8l2-2a4 4 0 0 1 6 6l-2 2M15 16l-2 2a4 4 0 0 1-6-6l2-2",
};
export type IconName = keyof typeof ICONS;

export const KINDS: Record<Kind, { one: string; many: string; icon: IconName }> = {
  recipe: { one: "Recipe", many: "Recipes", icon: "fork" },
  article: { one: "Article", many: "Articles", icon: "page" },
  video: { one: "Video", many: "Videos", icon: "play" },
  reel: { one: "Reel", many: "Reels", icon: "reel" },
  pdf: { one: "PDF", many: "PDFs", icon: "file" },
  screenshot: { one: "Screenshot", many: "Screenshots", icon: "image" },
  song: { one: "Song", many: "Songs", icon: "note" },
  repo: { one: "Repo", many: "Repos", icon: "code" },
  link: { one: "Link", many: "Links", icon: "globe" },
};

export const message = (e: unknown) => (e instanceof ApiError ? e.message : "Can't reach the server");
export const go = (path: string) => { location.hash = path; };
export const openSave = (s: Save) => go(`/save/${s.id}`);
export const openOriginal = (s: Save) =>
  void window.open(s.url.startsWith("file:") ? `/api/files/${s.id}/original` : s.url, "_blank", "noreferrer");
export const name = (s: Save) => s.title ?? s.url;
export const count = (n: number, one: string) => `${n.toLocaleString()} ${one}${n === 1 ? "" : "s"}`;

export const duration = (minutes: number) => (minutes < 120 ? `${minutes} min` : `${Math.round(minutes / 6) / 10} h`);

export const Icon = ({ of }: { of: IconName }) => (
  <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[of]} /></svg>
);

export const Round = ({ icon, label, onClick }: { icon: IconName; label: string; onClick: () => void }) => (
  <button type="button" className="round" aria-label={label} onClick={onClick}><Icon of={icon} /></button>
);

export function TopBar({ title, left, children }: { title: string; left: ReactNode; children?: ReactNode }) {
  return <header className="top"><div>{left}</div><h1>{title}</h1><div>{children}</div></header>;
}

export const Back = () => (
  <Round icon="back" label="Back" onClick={() => (history.length > 1 ? history.back() : go("/"))} />
);

export const Orb = () => (
  <div className="orb" aria-hidden="true">
    <svg viewBox="0 0 48 48"><path d="M24 12a6.2 6.2 0 0 1 3.9 11l2.6 14h-13l2.6-14A6.2 6.2 0 0 1 24 12Z" /></svg>
  </div>
);

export function Dock({ at }: { at: "home" | "search" | "songs" }) {
  const here = (tab: typeof at) => (tab === at ? ("page" as const) : undefined);
  return (
    <nav className="dock" aria-label="Main">
      <a href="#/" aria-label="Stash" aria-current={here("home")}><Icon of="grid" /></a>
      <a href="#/search" aria-label="Search" aria-current={here("search")} className="dock-orb"><Icon of="search" /></a>
      <a href="#/songs" aria-label="Songs" aria-current={here("songs")}><Icon of="note" /></a>
    </nav>
  );
}

interface MenuProps {
  icon: IconName;
  label: string;
  badge?: number;
  onClose?: () => void;
  children: (close: () => void) => ReactNode;
}

export function Menu({ icon, label, badge, onClose, children }: MenuProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const close = () => dialog.current?.close();
  return (
    <div className="menu-anchor">
      <Round icon={icon} label={label} onClick={() => dialog.current?.showModal()} />
      {!!badge && <span className="badge">{badge}</span>}
      <dialog ref={dialog} className="menu" aria-label={label} onClose={onClose}
        onClick={(e) => { if (e.target === e.currentTarget) close(); }}>
        <div className="menu-body">{children(close)}</div>
      </dialog>
    </div>
  );
}

export const Cover = ({ src, kind }: { src: string | null; kind: Kind }) => (
  <span className={`cover ${kind}`}>
    {src ? <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <Icon of={KINDS[kind].icon} />}
  </span>
);

export function Row({ save }: { save: Save }) {
  const busy = save.status === "processing";
  return (
    <li>
      <button className="row" onClick={() => openSave(save)}>
        {busy ? <span className="cover busy" /> : <Cover src={save.image_url} kind={save.kind} />}
        <span><strong>{busy ? "Saving…" : name(save)}</strong><small>{caption(save)}</small></span>
        <time dateTime={save.created_at}>{ago(save.created_at)}</time>
      </button>
    </li>
  );
}

function details({ kind, data }: Save): (string | null | undefined | false | 0)[] {
  switch (kind) {
    case "recipe": return [data.minutes && duration(data.minutes), data.servings && `serves ${data.servings}`];
    case "article": return [data.site, data.read_minutes && `${data.read_minutes} min read`];
    case "pdf": return ["PDF", data.pages && count(data.pages, "page")];
    case "screenshot": return ["Screenshot"];
    case "repo": return ["Repo", data.language];
    default: return [data.author ?? data.site];
  }
}

export function caption(s: Save): string {
  if (s.status === "processing") return name(s);
  if (s.status === "failed") return "Couldn't read it. The link is safe.";
  return details(s).filter(Boolean).join(", ");
}

export function ago(when: string): string {
  const minutes = (Date.now() - Date.parse(when)) / 60_000;
  if (minutes < 1) return "now";
  if (minutes < 60) return `${Math.floor(minutes)}m`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h`;
  if (minutes < 10_080) return `${Math.floor(minutes / 1440)}d`;
  return new Date(when).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
