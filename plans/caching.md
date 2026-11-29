# Prompt caching (1.7.3)

The owner, 29 November 2026: "You can also add a feature for caching. So I think cache stays hot for an hour and
hottest for 5 minutes. So that should be displayed for each project for whatever session the cache is still
open. So we're saving more money."

## In short

- Text a model has already read (the job's instructions, the tools, the conversation so far) can be kept by the
  service for a while. The next step reads it for a fraction of the normal price.
- On Claude the harness chooses how long it is kept: **5 minutes** (the default; each use restarts the clock)
  or **1 hour** (the first write costs more). It now picks per conversation from how far apart the calls have
  been, and turns the cache off when calls are so far apart that every write would be wasted.
- Each project's Overview and Watch, and each chat, show one **Cache** line while a cache is open, counting
  down; Home shows **Cache saved today**. Details (tokens, lifetime, calls) are behind More.
- The owner's "hot for an hour, hottest for 5 minutes" is how OpenAI's automatic cache behaves (5 to 10 minutes
  for sure, up to an hour). On Claude there is no "hotter": the price of a read is the same until the chosen
  lifetime ends.

## The facts (checked 29 November 2026)

| Route | Who marks it | Lifetime | Write costs (x normal input) | Read costs | The harness chooses | Source |
|---|---|---|---|---|---|---|
| Claude through Anthropic | the harness (`cache_control`, top-level automatic) | 5 min default; 1 h with `"ttl": "1h"`; a read restarts it free | 1.25 (5 min), 2 (1 h) | 0.1x most models; 0.05x Opus 5.5 / Sonnet 5.5 ($0.20 / $0.10 a million); 0.025x Fable 5.1 / 5.2 | 5 min, 1 h or off | Anthropic prompt caching docs; the claude-api reference |
| Claude through OpenRouter | the harness (two marks: system prompt and newest message) | as Anthropic; OpenRouter passes `ttl: "1h"` on | 1.25 / 2 | 0.1x (Anthropic's rate) | 5 min, 1 h or off | openrouter.ai/docs/features/prompt-caching |
| Claude through Openference | the harness (same marks) | 5 min assumed (verify); whether `ttl` is passed on isn't published (verify) | 1.25 assumed (verify) | its `cache_read` price | 5 min or off only | docs.openference.com says nothing about caching (verify) |
| DeepSeek | the service, by itself | "a few hours to a few days" once unused, best effort; shown as 1 h for sure, up to 6 h (verify) | 1 (a miss is normal input) | its `cache_read` price (`DEFAULT_PRICING`) | nothing | api-docs.deepseek.com/guides/kv_cache |
| OpenAI (older models) | the service, by itself (1,024 tokens or more) | in memory: about 5 to 10 minutes of quiet, up to an hour; 24 h retention where offered | free | a fraction of input (model's `cache_read`) | nothing | developers.openai.com/api/docs/guides/prompt-caching |
| OpenAI GPT-5.6 and later | explicit breakpoints, `prompt_cache_options.ttl` "30m" / "12h" | 30 min / 12 h | 1.25 (30 min), 2.5 (12 h) | 0.1x (0.05x some models) | not used yet (verify before use) | the same page |

Other facts that matter here:

- The smallest prefix Claude caches: 512 tokens on Opus 5.5, Sonnet 5.5 and Haiku 5.5 (shorter: no cache, no
  error). The lifetime counts from the **start** of the request that wrote or read it.
- Mixing lifetimes: a 1-hour mark must come before any 5-minute mark. A read of a 5-minute entry restarts its 5
  minutes even when the request asks for an hour; the new, longer entry is written at the mark.
- Anthropic's usage splits writes: `cache_creation.ephemeral_5m_input_tokens` and `ephemeral_1h_input_tokens`.
  OpenRouter reports `prompt_tokens_details.cached_tokens` and `cache_write_tokens`. DeepSeek reports
  `prompt_cache_hit_tokens` and `prompt_cache_miss_tokens`.

In code: the rules in `src/roundtable/providers/cachefacts.py` (`ROUTES`), the prices in
`src/roundtable/harness/config.py` (`DEFAULT_PRICING`; a model without `cache_read` is read at 0.1x input, a write
at 1.25x, a 1-hour write at 2x – `cache_write`, `cache_write_1h` override them).

## How the lifetime is chosen

`cachefacts.choose_ttl(gaps, route, read, new_share)`: the last six start-to-start gaps of the conversation
(`harness/cachebook.CacheBook`, keyed by project, session and model), priced three ways in units of the cached
part's normal price –

- 5 minutes: a gap under 5 min reads (`read`) and writes the new tail at 1.25; a longer gap writes everything
  again at 1.25;
- 1 hour: the same with 60 min and 2;
- off: everything at 1.

The cheapest wins if it saves at least 5 % on the 5-minute default (so it doesn't flip each call); with fewer
than two gaps known it stays on 5 minutes. Tight tool loops stay on 5 minutes; a run that waits on the owner's
cards, long builds or tests (gaps of 5 to 60 minutes) moves to an hour; calls hours apart turn it off. The tests
(`tests/test_cache_caching.py`) check the choice is never dearer than no cache or the default in five scenarios.

`ttl` is sent only to Claude through Anthropic and OpenRouter; "off" drops the marks on any Claude route; DeepSeek
and OpenAI choose for themselves. A test model's requests are unchanged (the golden request test).

## Savings

Per call: cache reads x (input price − read price) − 5-minute writes x 0.25 x input − 1-hour writes x 1 x input.
The first call of a conversation usually only writes, so "Saved so far" starts at nothing and grows with the
reads. Written to `<app home>/cache/saved-<yyyy-mm>.jsonl` (`{day, pid, usd}`: a project's fingerprint, never its
path); the open caches to `<app home>/cache/open-<process>.json`, so any program on the PC shows them.

## Not done yet

- The phone: the Cache line needs the project's live data in the hub (`plans/shots/<name>/live.json`) and a line
  on `ProjectScreen.kt`. Desktop only for now.
- The card hint ("Answer within 3 min to keep the cheap cache") is worked out (`cachebook.answer_hint`, in
  `GET /api/cache?path=` as `hint`) but not shown on the cards yet (`static/needs.js` belongs to another helper).
- A keep-alive (a `max_tokens: 0` read just before a 5-minute cache ends) is cheaper than the hour on Fable
  5.1 / 5.2; not used, because the harness doesn't route to those models by default.
- OpenAI's GPT-5.6+ explicit cache options.
