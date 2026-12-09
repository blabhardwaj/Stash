import { useCallback, useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { api, ApiError, type Change, type Me, type Save } from "./api";
import { Detail } from "./Detail";
import { Find } from "./Find";
import { Home } from "./Home";
import { Songs } from "./Songs";
import { go, message, Orb } from "./ui";
import { You } from "./You";

const POLL_MS = 2000;

const watchPath = (changed: () => void) => {
  addEventListener("hashchange", changed);
  return () => removeEventListener("hashchange", changed);
};
const readPath = () => location.hash.slice(1) || "/";

export function App() {
  const path = useSyncExternalStore(watchPath, readPath);
  const [saves, setSaves] = useState<Save[] | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [signedOut, setSignedOut] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [who, list] = await Promise.all([api.me(), api.list()]);
      setMe(who);
      setSaves(list);
      setSignedOut(false);
      setError("");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setSignedOut(true);
      else setError(message(e));
    }
  }, []);

  useEffect(() => void load(), [load]);
  useEffect(() => { scrollTo(0, 0); }, [path]);

  const working = !signedOut && !!saves?.some((s) => s.status === "processing");
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [working, load]);

  const change = useCallback(async (id: string, what: Change) => {
    const changed = await api.change(id, what);
    setSaves((all) => all && all.map((s) => (s.id === id ? changed : s)));
  }, []);
  const remove = async (id: string) => {
    await api.remove(id);
    go("/");
    await load();
  };
  const signOut = async () => {
    await api.signOut();
    setSaves(null);
    setSignedOut(true);
    go("/");
  };

  if (signedOut) return <SignIn onDone={load} />;
  if (!saves || !me) return <main className="loading">{error || "Loading…"}</main>;

  const open = path.startsWith("/save/") && saves.find((s) => s.id === path.slice(6));
  return (
    <>
      {error && <p role="alert" className="banner">{error}</p>}
      {open ? <Detail key={open.id} save={open} onChange={change} onRemove={remove} />
        : path === "/search" ? <Find saves={saves} />
        : path === "/songs" ? <Songs saves={saves} />
        : path === "/you" ? <You me={me} saves={saves} onSignOut={signOut} />
        : <Home me={me} saves={saves} onAdded={load} />}
    </>
  );
}

function SignIn({ onDone }: { onDone: () => Promise<void> }) {
  const [error, setError] = useState("");
  const [shown, setShown] = useState(false);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    try {
      await api.signIn(String(new FormData(e.currentTarget).get("key")));
      await onDone();
    } catch (err) {
      setError(message(err));
    }
  };
  return (
    <main className="sign-in">
      <div className="sign-in-top">
        <Orb />
        <h1>Stash</h1>
        <p>Your stash is locked to you. Unlock it once on this device.</p>
      </div>
      <form onSubmit={submit}>
        <label htmlFor="key">Sign-in key</label>
        <div className="key">
          <input id="key" name="key" type={shown ? "text" : "password"} autoComplete="current-password" required autoFocus />
          <button type="button" aria-pressed={shown} onClick={() => setShown(!shown)}>{shown ? "Hide" : "Show"}</button>
        </div>
        {error && <p role="alert">{error}</p>}
        <button className="unlock">Unlock</button>
      </form>
    </main>
  );
}
