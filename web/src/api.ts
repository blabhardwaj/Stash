export type Kind = "recipe" | "article" | "video" | "reel" | "pdf" | "screenshot" | "song" | "repo" | "link";

export interface Song {
  track_id: string;
  title: string;
  artist: string;
  spotify_url: string;
  image_url: string | null;
}

export interface Save {
  id: string;
  url: string;
  status: "processing" | "ready" | "failed";
  kind: Kind;
  title: string | null;
  note: string | null;
  image_url: string | null;
  created_at: string;
  opened_at: string | null;
  data: {
    site?: string;
    author?: string | null;
    summary?: string | null;
    reason?: string;
    points?: string[];
    songs?: Song[];
    pages?: number;
    read_minutes?: number;
    servings?: number | null;
    minutes?: number | null;
    ingredients?: string[];
    steps?: string[];
    language?: string | null;
    stars?: number;
    license?: string | null;
    topics?: string[];
  };
}

export type FullSave = Save & { body: string | null };

export interface SpotifyStatus {
  available: boolean;
  connected: boolean;
  playlist_url: string | null;
}

export interface Me {
  name: string;
  since: string;
}

export interface Change {
  title?: string;
  note?: string;
  opened?: boolean;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function call<T>(method: string, path: string, body?: object): Promise<T> {
  const file = body instanceof File;
  const r = await fetch(`/api${path}`, {
    method,
    headers: body && !file ? { "Content-Type": "application/json" } : undefined,
    body: file ? body : body && JSON.stringify(body),
  });
  const answer = await r.json().catch(() => null);
  if (!r.ok) {
    const detail = answer?.detail;
    throw new ApiError(r.status, typeof detail === "string" ? detail : r.status === 422 ? "That isn't a web link" : "Something went wrong");
  }
  return answer as T;
}

export const api = {
  signIn: (key: string) => call("POST", "/login", { key }),
  signOut: () => call("POST", "/logout"),
  me: () => call<Me>("GET", "/me"),
  list: () => call<Save[]>("GET", "/saves"),
  add: (url: string) => call<Save>("POST", "/saves", { url }),
  upload: (file: File) => call<Save>("POST", `/uploads?name=${encodeURIComponent(file.name)}`, file),
  one: (id: string) => call<FullSave>("GET", `/saves/${id}`),
  search: (q: string) => call<string[]>("GET", `/search?q=${encodeURIComponent(q)}`),
  spotify: () => call<SpotifyStatus>("GET", "/spotify"),
  disconnectSpotify: () => call("DELETE", "/spotify"),
  change: (id: string, change: Change) => call<Save>("PATCH", `/saves/${id}`, change),
  remove: (id: string) => call("DELETE", `/saves/${id}`),
};
