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
| `TELEGRAM_BOT_TOKEN` | (optional) Telegram notification er bot token |

## 5. Variables

Pashapashi **Variables** tab:

| Name | Value | Kano |
|---|---|---|
| `DRY_RUN` | `1` | prothome draft only |
| `GRAPH_VERSION` | `v27.0` | Explorer e je version dekho |
| `GEMINI_MODEL` | (optional) | default `gemini-3.5-flash-lite` |
| `FB_PAGE_ID` | (optional) | config.yaml er page id override |
| `TELEGRAM_CHAT_ID` | (optional) | tomar Telegram chat id |
| `NOTIFY_WEBHOOK_URL` | (optional) | generic notification webhook |

## 6. Prothom run

0. (Optional) **Import Products** → **Run workflow** — storefront theke
   `data/products.json` refresh kore. Content Agent o roj post er age nijei
   sync kore, tai ei step charao cholbe.
1. **Actions** tab → workflow enable korar prompt ashle **I understand, enable**
2. **Content Agent** → **Run workflow**
3. `DRY_RUN=1` e log e `DRY RUN - not publishing` ashbe ar `data/drafts/` e file commit hobe

## 7. Approval mode (default)

`config.yaml` e `posting.require_approval: true` ache. Tai `DRY_RUN=0` korle
Content Agent post kore dey na — **GitHub Issue** khole:

1. **Issues** tab e `[Approval] Mavero — ...` issue khulo
2. Image, product, dam, puro caption dekho
3. Comment koro:

| Comment | Result |
|---|---|
| `/approve` | Post publish hobe |
| `/edit <notun caption>` | Caption bodlabe, issue update hobe, abar approval chabe |
| `/reject` | Post bail hobe |

Approve korle `Approve Post` workflow chole, Facebook e publish kore, issue close
kore, ar `data/history.json` update kore.

### Telegram notification (optional)

1. Telegram e `@BotFather` → `/newbot` → bot token nao
2. GitHub Secret `TELEGRAM_BOT_TOKEN` = oi token
3. Bot ke Telegram e `/start` pathao
4. **Actions → Telegram Chat ID → Run workflow** — log e chat id dekhabe
5. (Optional) GitHub Variable `TELEGRAM_CHAT_ID` = oi id; na dileo Content
   Agent nijei chat khuje nibe

Ei notification e shudhu issue link thakbe. Approve/edit kintu GitHub Issue e
comment kore korte hobe — Telegram shudhu alert, approval surface na.

`/getUpdates` browser e khule kaj na korle URL e placeholder `<TOKEN>` boshiye
dekhcho kina ar bot ke `/start` pathiyecho kina check koro. Workflow ta nijei
dui ta check kore tomake bole.

## 8. Live

1. **Settings → Variables → `DRY_RUN`** → `0`
2. **Content Agent → Run workflow**
3. **Issues** tab e giye `/approve`
4. Page e check koro

Er por schedule nijei cholbe:

| Workflow | Somoy (Dhaka) |
|---|---|
| Import Products | manual |
| Content Agent | roj 10:30 (draft + approval issue) |
| Approve Post | issue comment er sathe |
| Telegram Chat ID | manual (ekbar) |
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
