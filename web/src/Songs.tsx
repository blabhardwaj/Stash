import { useEffect, useState } from "react";
import { api, type Kind, type Save, type Song, type SpotifyStatus } from "./api";
import { Back, count, Cover, Dock, Icon, openSave, TopBar } from "./ui";

const FROM: Record<Kind, string> = {
  song: "from Spotify", reel: "from a reel", video: "from a video", article: "from an article", pdf: "from a PDF",
  screenshot: "from a screenshot", recipe: "from a recipe", repo: "from a repo", link: "from a link",
};

export function Songs({ saves }: { saves: Save[] }) {
  const [spotify, setSpotify] = useState<SpotifyStatus | null>(null);
  useEffect(() => { api.spotify().then(setSpotify, () => undefined); }, []);

  const songs = new Map<string, { song: Song; save: Save }>();
  for (const save of saves) {
    for (const song of save.data.songs ?? []) {
      if (!songs.has(song.track_id)) songs.set(song.track_id, { song, save });
    }
  }
  const all = [...songs.values()];
  const covers = all.flatMap(({ song }) => song.image_url ?? []).slice(0, 3);

  return (
    <main>
      <TopBar title="Songs" left={<Back />} />
      <section className="songs-hero">
        <div><p>In your stash</p><h2>{count(all.length, "song")}</h2><p>Found in reels, videos and links you saved</p></div>
        <div className="covers" aria-hidden="true">{covers.map((src) => <img key={src} src={src} alt="" />)}</div>
        {spotify?.playlist_url && <a href={spotify.playlist_url} target="_blank" rel="noreferrer"><Icon of="play" />Open the playlist</a>}
        {spotify?.available && !spotify.connected && <a href="/api/spotify/connect">Connect Spotify</a>}
      </section>
      {all.length > 0 ? (
        <ul className="box rows">
          {all.map(({ song, save }) => (
            <li key={song.track_id}>
              <button className="row" onClick={() => openSave(save)}>
                <Cover src={song.image_url} kind="song" />
                <span><strong>{song.title}</strong><small>{song.artist}</small></span>
                <b className={`from ${save.kind}`}>{FROM[save.kind]}</b>
              </button>
            </li>
          ))}
        </ul>
      ) : <p className="nothing">Save a Spotify link, or something with a song named in it.</p>}
      <Dock at="songs" />
    </main>
  );
}
