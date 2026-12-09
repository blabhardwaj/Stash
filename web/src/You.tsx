import { useEffect, useState } from "react";
import { api, type Me, type Save, type SpotifyStatus } from "./api";
import { Back, count, Icon, message, Orb, TopBar } from "./ui";

export function You({ me, saves, onSignOut }: { me: Me; saves: Save[]; onSignOut: () => Promise<void> }) {
  const [spotify, setSpotify] = useState<SpotifyStatus | null>(null);
  const [error, setError] = useState("");
  const failed = (e: unknown) => setError(message(e));
  useEffect(() => { api.spotify().then(setSpotify, failed); }, []);
  const disconnect = () =>
    api.disconnectSpotify().then(() => setSpotify((s) => s && { ...s, connected: false, playlist_url: null }), failed);
  const songs = new Set(saves.flatMap((s) => s.data.songs?.map((x) => x.track_id) ?? [])).size;
  const since = new Date(me.since).toLocaleDateString(undefined, { month: "long", year: "numeric" });
  const status = !spotify ? "Checking…"
    : spotify.connected ? "Songs go to your Stash playlist"
    : spotify.available ? "Not connected" : "Add your Spotify keys on the server";

  return (
    <main>
      <TopBar title="You" left={<Back />} />
      <section className="me"><Orb /><div><h2>{me.name}</h2><p>{count(saves.length, "save")} since {since}</p></div></section>
      <dl className="box totals">
        <div><dd>{saves.length}</dd><dt>saved</dt></div>
        <div><dd>{saves.filter((s) => s.opened_at).length}</dd><dt>opened</dt></div>
        <div><dd>{songs}</dd><dt>songs</dt></div>
      </dl>
      {error && <p role="alert" className="error">{error}</p>}
      <h3>Connected</h3>
      <ul className="box rows">
        <li className="row">
          <span className="cover song"><Icon of="note" /></span>
          <span><strong>Spotify</strong><small>{status}</small></span>
          {spotify?.connected && <button className="soft-button small" onClick={disconnect}>Disconnect</button>}
          {spotify?.available && !spotify.connected && <a className="soft-button small" href="/api/spotify/connect">Connect</a>}
        </li>
      </ul>
      <h3>Your stash</h3>
      <ul className="box rows">
        <li><a className="row" href="/api/saves" download="stash.json"><span>Export everything</span><small>JSON</small></a></li>
      </ul>
      <button className="sign-out" onClick={() => onSignOut().catch(failed)}>Sign out of this device</button>
    </main>
  );
}
