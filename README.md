<p align="center">
  <img src="web/public/icon.png" width="140" alt="Stash icon: a glowing orb with a keyhole">
</p>

<h1 align="center">Stash</h1>

<p align="center"><i>It doesn't just save the link. It keeps the useful part.</i></p>

---

I save a lot of things. Reels with a recipe in them, YouTube videos I'll "watch later", essays, repos, songs I heard once in the background of something. Then they sit in a saved folder and I never open them again.

Stash is my fix for that. I give it a link and it keeps only the part I wanted: the recipe with real quantities, the main points from a 27 minute video, the song added straight to a Spotify playlist. Most of the time I never have to reopen the source.

You host it yourself. It runs on one small server with your own keys, and everything you save stays in your own database. Add your friends if you like. Everyone gets their own stash, and there's no sharing between people.

## What it looks like

With some sample saves in it:

<table>
  <tr>
    <td align="center"><img src="screenshots/home.png" width="200"><br><sub>The stash</sub></td>
    <td align="center"><img src="screenshots/recipe.png" width="200"><br><sub>A recipe</sub></td>
    <td align="center"><img src="screenshots/article.png" width="200"><br><sub>An article</sub></td>
    <td align="center"><img src="screenshots/video.png" width="200"><br><sub>A YouTube video</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="screenshots/reel.png" width="200"><br><sub>A reel</sub></td>
    <td align="center"><img src="screenshots/pdf.png" width="200"><br><sub>A PDF</sub></td>
    <td align="center"><img src="screenshots/repo.png" width="200"><br><sub>A GitHub repo</sub></td>
    <td align="center"><img src="screenshots/song.png" width="200"><br><sub>A song</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="screenshots/lyric-card.png" width="200"><br><sub>Making a lyric card</sub></td>
    <td align="center"><img src="screenshots/songs.png" width="200"><br><sub>Songs it found</sub></td>
    <td align="center"><img src="screenshots/search.png" width="200"><br><sub>Search</sub></td>
    <td align="center"><img src="screenshots/add.png" width="200"><br><sub>The + button</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="screenshots/filter.png" width="200"><br><sub>Filter and sort</sub></td>
    <td align="center"><img src="screenshots/you.png" width="200"><br><sub>You</sub></td>
    <td align="center"><img src="screenshots/empty.png" width="200"><br><sub>First run</sub></td>
    <td align="center"><img src="screenshots/sign-in.png" width="200"><br><sub>Sign in</sub></td>
  </tr>
</table>

<p align="center"><img src="screenshots/desktop.png" width="720" alt="Stash on a computer"></p>

Each kind of save gets its own colour, so the stash reads by colour: red for recipes, magenta for songs, purple for reels, blue for articles and videos, green for repos.

## What it keeps

| You give it | You get back |
|---|---|
| A recipe page | Servings, time, ingredients with quantities, steps. Not the life story above it |
| An article or blog | The gist, the main points, author, read time |
| A YouTube video | The gist and the main points, from its captions |
| An Instagram reel | The same, from the caption and what's said in it |
| A PDF | The gist, the main points, and text you can search |
| A screenshot | What it says |
| A GitHub repo | What it is, its language, stars and licence |
| A Spotify song | Cover, lyrics, and lyric cards you can make from it |
| Anything else | A title and the link, so nothing is ever lost |

Along the way it picks up the songs that get named in reels, videos and articles, and adds them to a Spotify playlist called *Stash*. The title and the artist both have to match. It would rather miss a song than add the wrong one.

One rule I care about a lot: **it never invents a quantity.** Recipes are copied from the page. If the page doesn't say how much salt, the card just says salt.

## Using what it kept

- **Search** runs in the browser as you type and forgives typos. A moment later the server adds results that match by meaning, including things said inside videos.
- **Notes:** write your own note on any save. Search finds those too.
- **Lyric cards:** pick up to six lines of a song, pick a colour, save the picture.
- **Not opened yet:** one filter shows everything you saved and never looked at.
- **Leaving is easy:** export everything as one JSON file.

## How it works

```
 link or file ──► save instantly ──► job queue ──► worker
                                                     │
                 reels       caption + what's said ──┤
                 YouTube     captions ───────────────┤
                 web, PDFs   the text ───────────────┤
                 screenshots the picture ────────────┤
                                                     ▼
                                           Groq ──► your notes
                                             │
                              Gemini for long text, or if Groq says no
                                                     │
                                            card in the stash
```

The link is stored before anything slow happens. If a model is down, the job retries. If a page can't be read at all, you still get a link card. It doesn't disappear.

Some parts worth a look:

- **The queue is just a Postgres table** ([jobs.py](backend/stash/jobs.py), [worker.py](backend/stash/worker.py)). Workers claim jobs with `FOR UPDATE SKIP LOCKED`, so two never take the same one. Failed jobs wait longer each time, and jobs left behind by a crashed worker get picked up again.
- **A small router picks the model** ([ai.py](backend/stash/ai.py)). Groq by default, Gemini for long text and failed calls.
- **Search happens twice** ([search.ts](web/src/search.ts), [search.py](backend/stash/search.py)). Once in the browser, then on the server by words (`tsvector`) and by meaning (`pgvector`).
- **Nobody sees anyone else's saves** ([scoping.py](backend/stash/scoping.py)). Every query is limited to the signed-in person automatically. A query with no person raises an error instead of returning everything.
- **It opens links strangers could paste** ([netguard.py](backend/stash/netguard.py)), so it refuses private addresses and connects only to the address it checked.

**Stack:** Python, FastAPI, Postgres with pgvector, a worker that pulls jobs from a Postgres table, Groq with Gemini as backup, Gemini embeddings, and a React and TypeScript web app. It all runs with Docker Compose, and Caddy handles HTTPS.

## Host it yourself

You need a machine with Docker. It's tuned for a server with 1 GB of RAM, like Google Cloud's e2-micro.

```bash
git clone https://github.com/blabhardwaj/Stash.git
cd Stash
cp .env.example .env                            # then set POSTGRES_PASSWORD to any long random string
docker compose up -d --build                    # everything: database, api, worker, web app
docker compose exec api stash add-user yourname # prints your sign-in key, once
```

Open http://127.0.0.1:8000 and paste the key in. That's a working stash. Run the last line again for each person you want to add.

Everything below is optional. Set it in `.env`, then run `docker compose up -d` again.

### Give it a brain

Without AI keys it still saves everything, reads recipes and repos, and lets you search the text of articles, captions and PDFs. With them you get the gist, the main points and the songs.

| Setting | What to put |
|---|---|
| `NOTES_PROMPT` | Your own instructions: what you want in the title, summary, main points and songs. It's yours to write, because what's useful is different for everyone. |
| `GROQ_API_KEY`, `GROQ_MODEL` | A key from [console.groq.com](https://console.groq.com) and a model that supports structured outputs |
| `GROQ_SPEECH_MODEL` | A Groq speech model, for what's said in reels |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | A key from [aistudio.google.com](https://aistudio.google.com) and a model |
| `GEMINI_EMBED_MODEL` | A Gemini embedding model, for search by meaning |

Pick a model that can read images if you want to save screenshots.

### Connect Spotify

Make an app in the [Spotify dashboard](https://developer.spotify.com/dashboard), set these, then press **Connect** on the You page.

| Setting | What to put |
|---|---|
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` | From your Spotify app |
| `SPOTIFY_REDIRECT_URI` | `https://your-domain/api/spotify/callback`, or `http://127.0.0.1:8000/api/spotify/callback` at home. Add the same address in the Spotify app. |
| `SECRET_KEY` | Any long random string. It locks your Spotify login in the database. |

### Put it on the internet

Point a domain at the server, open ports 80 and 443, and set `SITE_ADDRESS` to the domain. Caddy gets the certificate for you.

```bash
docker compose --profile https up -d
```

On a 1 GB server, add 2 GB of swap before the first build.

## Good to know

- **Instagram hides some reels from anyone not logged in.** There's nothing to download, so Stash says so and keeps the link.
- **YouTube sometimes blocks cloud servers** from reading captions. The job retries, and the link is safe either way.
- **GitHub has an hourly limit.** Set `GITHUB_TOKEN` if you save a lot of repos.
- **Backups are on you.** This writes one file with everything in it:

```bash
docker compose exec db pg_dump -U stash stash > stash.sql
```

## Working on it

```bash
docker compose up -d db              # just the database
cd backend
uv sync                              # Python env + deps
uv run pytest                        # backend tests
cd ../web
npm ci
npm run build                        # type check + build
npm run bench                        # time the browser search on 2,000 saves
```

---

<sub>Made by Nishant Bhardwaj. Read the code and host it for yourself. Please ask before reusing it in something else.</sub>
