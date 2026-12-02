# Step 3 — GitHub repo + secrets

## 1. Repo banao

[github.com/new](https://github.com/new):

- Repository name: `fb-page-agent`
- **Public** recommend kori — public repo te Actions minutes unlimited free
- Private o cholbe ($12/month compute included, ei project ~150 min/mash)
- **README / .gitignore / license add koro na** (file already ache)

## 2. Ei folder push koro

Ei folder e git already init kora ache. Sudhu remote add kore push koro:

```powershell
git remote add origin https://github.com/USERNAME/fb-page-agent.git
git push -u origin main
```

`USERNAME` tomar GitHub username. Push e login chaile browser e authorize koro.

> Abar theke push korte: `git add . ; git commit -m "update" ; git push`

## 3. Workflow permission (must)

Repo → **Settings → Actions → General** → niche **Workflow permissions**:

- **Read and write permissions** select koro
- **Save**

Eta na korle agent `data/` ar `reports/` commit korte parbe na (`403` error).

## 4. Secrets

**Settings → Secrets and variables → Actions → Secrets** tab:

| Name | Value |
|---|---|
| `FB_USER_TOKEN` | long-lived Facebook token ([Step 1](facebook-setup.md)) |
| `GEMINI_API_KEY` | Gemini key ([Step 2](gemini-setup.md)) |
| `APP_ID` | (optional) app id, token expiry alert er jonno |
| `APP_SECRET` | (optional) app secret |

## 5. Variables

Pashapashi **Variables** tab:

| Name | Value | Kano |
|---|---|---|
| `DRY_RUN` | `1` | prothome draft only |
| `GRAPH_VERSION` | `v27.0` | Explorer e je version dekho |
| `GEMINI_MODEL` | (optional) | default `gemini-3.5-flash-lite` |
| `FB_PAGE_ID` | (optional) | config.yaml er page id override |

## 6. Prothom run

0. (Optional) **Import Products** → **Run workflow** — storefront theke
   `data/products.json` refresh kore. Content Agent o roj post er age nijei
   sync kore, tai ei step charao cholbe.
1. **Actions** tab → workflow enable korar prompt ashle **I understand, enable**
2. **Content Agent** → **Run workflow**
3. Log dekho: `DRY RUN - not publishing` ar caption
4. `data/drafts/` e file commit hoyeche kina dekho

Reply draft test:

1. **Reply Agent** → **Run workflow**
2. `data/outbox.json` kholo
3. Pochhondo hole **Approve Reply** → `comment_id` paste koro

## 7. Live

1. **Settings → Variables → `DRY_RUN`** → `0`
2. **Content Agent → Run workflow** — ebar sotti post hobe
3. Page e check koro

Er por schedule nijei cholbe:

| Workflow | Somoy (Dhaka) |
|---|---|
| Import Products | manual |
| Content Agent | roj 10:30 (age product sync) |
| Reply Agent | proti 15 min |
| Weekly Report | Soptahbar 12:00 |
| Token Health Check | Sombar 09:00 |

## Jene rakho

- Scheduled run **exact time e hoy na** — GitHub queue er karone 5-30 min delay
  normal. Content post er jonno somossa na.
- 60 din repo te kono activity na thakle GitHub schedule bondho kore dey. Agent
  nijei commit kore, tai ei project e hobe na.
- Manual run (`Run workflow`) schedule ke disturb kore na.
- `FORCE` variable `1` korle "today already posted" guard bypass hoy — test er por
  abar `0`/empty koro, nahole din e ekadhik post hobe.
