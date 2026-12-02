# Step 1 — Facebook Developer App + token

Ei step ta shudhu **tumi** korte parbe. ~20-30 minute lage. Kono taka lage na.

> **Age jene rakho:** ei project tomar **nijer page** er jonno. Tumi page er admin
> na hole ei token kaj korbe na. Onno manusher page manage korte hole pore App
> Review + Business Verification lage — ekhon na.

---

## 1. Developer account

1. [developers.facebook.com](https://developers.facebook.com) e tomar Facebook
   account diye login koro (je account page er admin)
2. Upore **Get Started** → developer hisebe register (phone/email verify)
3. **My Apps** e jao

## 2. App banao

1. **Create App**
2. App name: `Page Agent` (kiu na)
3. App contact email: tomar email
4. Use case jiggesh korle: **Other** → **Business** → **Create app**
5. Password abar dite pare

## 3. App ID ar Secret

**App settings → Basic** e jao:

- **App ID** — copy koro
- **App Secret** — **Show** click kore copy koro

Eta GitHub e `APP_ID` / `APP_SECRET` secret hisebe rakhle token expiry check kaj
korbe. Na rakhleo cholbe.

> App mode **Development** e rakho. Nijer page er jonno eta-i enough.
> **Live** korar dorkar nei.

## 4. Token nao (Graph API Explorer)

1. [developers.facebook.com/tools/explorer](https://developers.facebook.com/tools/explorer)
2. Dan dike **Meta App**: tomar app select koro
3. **User or Page**: `User Token`
4. **Permissions** e ei gulo add koro (ekta ekta kore search kore):

| Permission | Kisher jonno |
|---|---|
| `pages_show_list` | tomar page list + page token pete |
| `pages_read_engagement` | post/comment porte |
| `pages_manage_posts` | page e post korte |
| `pages_manage_engagement` | comment e reply korte |
| `pages_read_user_content` | comment er text porte |
| `pages_manage_metadata` | page info |

5. **Generate Access Token** → popup e login → **tomar page ta select koro** →
   sob permission **Allow**

Ekhon Explorer e ekta **short-lived token** ache (1-2 ghonta meyad).

## 5. Short-lived → long-lived (60 din)

Short-lived token diye schedule cholbe na. Sathe sathe exchange koro.

**Browser e ei URL tao** (APP_ID, APP_SECRET, SHORT_TOKEN bodlao):

```
https://graph.facebook.com/v23.0/oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=SHORT_TOKEN
```

Response:

```json
{"access_token":"EAAG...","token_type":"bearer","expires_in":5184000}
```

`5184000` second = **60 din**. Ei `access_token` tai tomar **long-lived user token**.

> Browser e URL taoai shobcheye shohoj. Terminal lagbe na.
> Kintu URL e App Secret thake — screenshot/share koro na.

## 6. Page ID nao

Browser e:

```
https://graph.facebook.com/v23.0/me/accounts?access_token=LONG_TOKEN
```

`data` array te tomar page gulo thakbe — `"id"` ar `"name"` copy koro.

Ei `id` ta `config.yaml` er `pages[0].id` e bosao (ba GitHub variable `FB_PAGE_ID`).

## 7. Test koro

Browser e (PAGE_ID ar TOKEN bodlao):

```
https://graph.facebook.com/v23.0/PAGE_ID?fields=name,access_token&access_token=LONG_TOKEN
```

`name` ar `access_token` — dutoi ashle sob thik. `access_token` ta ekhane
page token, kintu **eta save koro na** — code nijei protibar user token theke
page token banay.

## 8. GitHub secret

Repo → **Settings → Secrets and variables → Actions → New repository secret**:

- Name: `FB_USER_TOKEN`
- Value: long-lived user token (`EAAG...`)

## 9. 60 din por

Long-lived user token ~60 dine expire hoy. Toker check workflow 7 din age
fail kore email pathabe (`APP_ID`/`APP_SECRET` set thakle).

Renew korte: Step 4 → 5 abar koro, notun token diye `FB_USER_TOKEN` update koro.
Page token nijey nijey refresh hoy, tai code e kichhu bodlate hobe na.

---

## Common error

| Error | Karon |
|---|---|
| `No access_token returned for page` | tumi page admin na, ba `pages_show_list` permission nei |
| `(#200) Requires pages_manage_posts` | token e oi permission nei — Step 4 abar koro |
| `(#10) Application does not have permission` | permission add kora hoyni / app mode bhul |
| `Session has expired` | 60 din sesh — Step 5 abar |
| `Invalid OAuth access token` | token copy te bhul / space dhukeche |

## Security

- Token = tomar account er access. Kokhono git commit, config file, screenshot,
  ba chat e dibe na.
- Leak hole: Facebook → **Settings → Apps and Websites** → app remove, tarpor
  App settings → Basic → **Reset** secret, notun token nao.
