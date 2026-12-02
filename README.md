# Facebook Page Agent

Ekta Facebook Page chalate free stack: **Gemini** lekhe, **Graph API** post kore,
**GitHub Actions** schedule kore, **repo-r JSON file** memory rakhe. Tomar computer
on thakte hobe na.

Prothome shob kichhu **dry run** mode e chole — kono post publish hoy na. Tumi
draft dekhe thik lagle ekta variable flip kore live korbe.

---

## Ki ki kore

| Agent | Kaj | Kokhon chole |
|---|---|---|
| Import | Storefront theke product, dam, chhobi update kore | Content er age + manual |
| Content | Product list theke ekta product niye post lekhe, publish kore | Roj 10:30 (Dhaka) |
| Reply | Notun comment pore reply draft kore (ba publish kore) | Proti 15 minute |
| Analytics | Saptahik report: kon post bhalo chollo, keno | Soptahbar 12:00 |
| Ads | Top post er jonno boost proposal (budget soho) | Soptahbar 12:00 |
| Token check | Token fail/expire hole email alert | Sombar 09:00 |

```
config.yaml + data/products.json
            |
            v
   +--------+---------+
   |   GitHub Actions |  cron
   +--------+---------+
            |
     +------+------+
     |             |
 Gemini API    Facebook Graph API
 (likhe)       (post / comment)
     |             |
     +------+------+
            v
   data/history.json  (post log)
   data/replied.json  (comment log)
   data/outbox.json   (reply draft)
   reports/*.md       (weekly + ads)
```

## Folder map

```
config.yaml                 brand, page list, limits
requirements.txt
agents/
  config.py                 config + env loading
  brain.py                  Gemini REST client (retry + 429 backoff)
  graph.py                  Facebook Graph API client
  memory.py                 JSON store (atomic writes)
  metrics.py                engagement score
  import_products.py        Zatiq storefront theke product sync
  content.py                daily post
  reply.py                  comment reply / draft
  approve.py                outbox theke reply publish
  analytics.py              weekly report
  ads.py                    ads proposal
  token_check.py            token health
data/
  products.json             tomar product list
  history.json              post history (auto)
  replied.json              comment history (auto)
  outbox.json               pending reply drafts (auto)
  drafts/                   dry-run drafts (auto)
reports/                    weekly + ads reports (auto)
.github/workflows/           schedule + manual workflows
docs/                       step-by-step setup
```

---

## Setup (ekbar)

Detail step gulo `docs/` folder e:

1. **[docs/facebook-setup.md](docs/facebook-setup.md)** — Facebook App + token
2. **[docs/gemini-setup.md](docs/gemini-setup.md)** — Gemini API key
3. **[docs/github-setup.md](docs/github-setup.md)** — repo push + secrets

Short version:

**Step A — config.yaml**

```yaml
pages:
  - id: "1234567890"       # tomar page id
    name: "My Page"
    niche: "handmade jewellery"
    import_url: "https://mavero.zatiq.app"   # optional: auto product sync
```

Page id na janle: `https://graph.facebook.com/v27.0/me/accounts?access_token=TOKEN`
(khana theke `"id"` copy koro).

`import_url` dile Content Agent roj age storefront er sitemap + product JSON-LD
theke `data/products.json` nijei update kore (naam, dam, chhobi, description).
Manual refresh: **Actions → Import Products → Run workflow**.

`data/products.json` hateo bhorte paro. `image_url` dile photo post hobe,
na dile text post.

**Step B — GitHub secrets** (Settings → Secrets and variables → Actions)

| Name | Type | Value |
|---|---|---|
| `FB_USER_TOKEN` | Secret | long-lived Facebook user token |
| `GEMINI_API_KEY` | Secret | AI Studio key |
| `APP_ID` | Secret (optional) | token expiry check er jonno |
| `APP_SECRET` | Secret (optional) | token expiry check er jonno |
| `DRY_RUN` | Variable | `1` (draft) / `0` (live) |
| `GEMINI_MODEL` | Variable (optional) | default `gemini-3.5-flash-lite` |
| `GRAPH_VERSION` | Variable (optional) | default `v27.0` |
| `FB_PAGE_ID` | Variable (optional) | config.yaml override |

**Step C — Workflow permission**

Settings → Actions → General → **Workflow permissions** →
**Read and write permissions** → Save.
(Eta na korle agent report/history commit korte parbe na.)

---

## Prothom run (dry run)

1. Repo → **Actions** → **Content Agent** → **Run workflow**
2. Log e puro caption dekhte pabe, ar `data/drafts/` e file commit hobe
3. Pagla? `config.yaml` e `voice` / `niche` bodlao, abar run

Comment reply draft dekhte: **Reply Agent** run koro, tarpor
`data/outbox.json` kholo. Pochhondo hole:

- **Actions → Approve Reply → Run workflow** → `comment_id` paste koro
- ba sob ek sathe: `ALL`

## Live kora

1. Variable `DRY_RUN=0` set koro
2. **Content Agent → Run workflow** (manual test)
3. Page e post dekha gele ar kichhu korte hobe na — roj nijei cholbe

Auto reply chalu korte: `config.yaml` e `reply.auto_reply: true` (prothome
2 shoptaho draft review kore tarpor).

---

## Niymmito dekha

- **Actions tab** — red run mane kichhu fail koreche, log poro
- **`data/outbox.json`** — reply draft gulo
- **`reports/`** — saptahik analytics + ads proposal
- Token 60 dine expire hoy — `APP_ID`/`APP_SECRET` dile Token Check 7 din age
  fail kore email pathabe

## Notun page / brand / bhasha

`config.yaml` e arekta block:

```yaml
pages:
  - id: "..."
    name: "Page Two"
    language: bn
    niche: "..."
    products_file: data/products-two.json
    voice: "..."
```

Ek page er block copy kore page id, niche, language, product file bodlao. Code
change lagbe na.

> Nijer admin e thaka page gulo ek token diyei cholbe. **Onno manusher page**
> manage korte hole App Review + Business Verification lage — sheta ekhon na.

---

## Cost ar limit (shotyi)

| Jinish | Kharoch | Note |
|---|---|---|
| Gemini API | 0 | free tier; limit project/modele bodlay — `aistudio.google.com/rate-limit` e dekho |
| GitHub Actions | 0 | public repo te standard runner free |
| GitHub Actions (private) | 0 | $12/month compute included (~2000 Linux min); ei project ~150 min/mash |
| Graph API | 0 | free |
| Ads | taka lagbe | boost korle Meta ke pay korte hobe |

Risks:

- GitHub scheduled job **:00 e delay** hoy — tai 10:30 e schedule kora, ±30 min
  difference normal. Exact time dorkar hole pore `scheduled_publish_time` use korbo.
- 60 din repo te kono activity na thakle GitHub schedule bondho kore dey —
  agent nijei commit kore, tai problem hoy na.
- Meta spam dhore page limit korte pare. Tai din e **1 post**, comment e **1-3 reply**,
  dheere barano. Code e daily cap ache.

## Troubleshooting

| Error | Mane ki | Ki korbe |
|---|---|---|
| `FB_USER_TOKEN is not set` | secret missing | repo secret add koro |
| `No access_token returned for page` | token e `pages_show_list`/`pages_manage_posts` nei, ba tumi admin na | Explorer e permission add kore token abar nao |
| `(#200) Requires pages_manage_posts` | token scope bhul | notun token, notun secret |
| `Session has expired` | 60 din sesh | token regenerate koro |
| `Gemini 429` | free tier quota | kichukkhon por nijei retry kore; bar bar hole model bodlao |
| `403` on push | workflow permission read-only | Step C koro |
| Workflow cholena | schedule disable / branch bhul | Actions tab e manually run koro |

## Security

- Token kokhono code, config, ba chat e likho na — shudhu GitHub Secrets e.
- Repo public hote pare; secret thakle o safe. Tarpor o private rakhte chao, cholbe.
- `FB_USER_TOKEN` holo tomar account er access — leak hole sathe sathe revoke koro
  (Facebook → Settings → Apps and Websites).

## Meta policy (important)

- Page er nijer content post kora thik ache; bar bar same post/reply spam hisebe
  dhora jay.
- Inbox reply shudhu **24-hour window** er vitore. Ei project comment reply kore,
  inbox auto-DM kore na — intentionally.
- Ads Agent shudhu **proposal** dey. Nije taka kharch kore na.
