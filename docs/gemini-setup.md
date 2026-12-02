# Step 2 — Gemini API key

1. [aistudio.google.com](https://aistudio.google.com) e Google account diye login
2. **Get API key** (ba **API Keys**) e jao
3. **Create API key** → project select koro (ba notun project banao)
4. Key copy koro (`AIza...`)

Repo → **Settings → Secrets and variables → Actions → New repository secret**:

- Name: `GEMINI_API_KEY`
- Value: key

## Model

Default: `gemini-3.5-flash-lite`. Bodlate chaile repo **Variable** `GEMINI_MODEL` set koro.

Model name bhul hole error ashbe `model not found`. Thik naam dekhte:

```
https://generativelanguage.googleapis.com/v1beta/models?key=YOUR_KEY
```

Response e `"name": "models/gemini-..."` gulo theke ekta flash model select koro
(`models/` prefix chhara) ar `GEMINI_MODEL` e bosao.

## Free tier

Free tier er limit **model ar project onujayi bodlay**, ar Google majhe majhe
change kore. Tai blog er number na dekhe nijer ta dekho:

- [aistudio.google.com/rate-limit](https://aistudio.google.com/rate-limit)

Ei project er usage khub kom:

- Content: din e 1 call
- Reply: proti run e 1 call, din e ~10-30 call (comment ashle)
- Weekly: 1-2 call

Ortho: din e 2-5 call. Free tier e kono model er jonno eto kom limit thake na.
Tao code e `429` er jonno retry + backoff ache — temporary limit e nijei thik hoye jay.

Din er quota shesh hole oi diner agent fail korbe, porer dine abar cholbe.
Bar bar hole `reply.max_per_run` kome dao ba `GEMINI_MODEL` sosta model e bodlao.

## Security

Key leak hole AI Studio theke delete kore notun key banao. Key kokhono code e
likho na — shudhu GitHub Secret e.
