# PoE2Helper

Tooling to manage Path of Exile 2 characters and find gear upgrades.

## Ground rules

This repo is deliberately conservative about how it talks to Grinding Gear Games.
GGG's Terms of Use §7.3 bans automated software, §7.6 bans data-gathering tools, and
the 2020 PoE-Overlay ban wave hit a tool the community believed was safe. So:

- **One user action = at most one request.** No loops, no schedules, no polling.
- **No trade automation.** Searches are delivered as links the user opens themselves.
- **No game files, no game memory**, ever.
- **poe.ninja's internal character/build endpoints are off limits** — their docs state
  those are not for third-party use, citing players who hide their profiles.
- Scripted requests send an honest, identifying `User-Agent`; set `POE2HELPER_CONTACT`
  to add a contact address.

## What's here

| Area | Source | Notes |
|---|---|---|
| Mods & bases | [RePoE-fork](https://repoe-fork.github.io/poe2/) | 31 equipment classes, 1832 bases, 6259 mods |
| Passive tree | [GGG's own export](https://github.com/grindinggear/poe2-skilltree-export) | 4912 nodes; the one game-data export GGG sanctions |
| Trade reference | `pathofexile.com/api/trade2/data/*` | 8164 stats, 63 categories; static, unauthenticated |
| Trade queries | — | Builds `?q=` deep links; never POSTs |

`data/` is committed (slim, sorted-key JSON, ~9 MB). `cache/` holds the raw upstream
dumps (~25 MB) and is gitignored.

### Refreshing

Run explicitly, once per league or patch — never on a timer:

```bash
python -m poe2helper.refresh
```

Fetches are conditional, so a no-op refresh costs a handful of 304s rather than 25 MB.
`data/meta.json` records the upstream URL, fetch time and version for every file.

### Tests

```bash
python -m pytest
```

The load-bearing ones:

- **Spawn-weight derivation** reproduces upstream's per-base mod lists exactly across
  428 tagsets. We don't commit those lists — this test is what makes dropping them safe.
- **Stat mapping** holds every gear class to ≥90% coverage from RePoE mod text to trade
  stat id. Without that bridge there is no price check.
- **Trade query** reproduces a real saved search byte-for-byte, pinning the schema
  (including the doubly-nested filter groups).

## Design notes

### Character data comes from Path of Building 2

GGG's OAuth registration is closed ("We are currently unable to process new
applications"), and the website exposes no PoE2 characters at all — the account
Characters tab offers PoE 1 PC/Xbox/Sony only.

PoB2 has its own approved OAuth client. The user clicks Import there, PoB2 writes full
build XML to disk, and we read the file. No API access on our side, no ToS exposure,
and PoB2's headless mode can compute DPS/EHP for upgrade comparisons.

### There is no PoE2 stash access

Checked and closed off, 2026-08-01:

- Account **Characters** tab: PoE 1 PC / Xbox / Sony only, no PoE2.
- Account **Stash Showcase**: same three, and it only ever showed the Unique stash.
- OAuth `GET /stash/poe2/<league>` returns 404; GGG's docs label stash PoE1-only.
- New OAuth client registration is closed.

So upgrade analysis works from **equipped gear only**. If GGG ships a PoE2 stash API,
revisit this.

### Loot filters need no OAuth

`pathofexile.com/item-filter/<id>` is an ordinary web form — name, platform (PoE 2),
filter text, version, and a "Validate Current Game Version" checkbox. Generated filter
text is pasted there by the user. Base filters come from
[NeverSink's PoE2 repo](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2) (MIT).

### Craft of Exile

Not currently used. RePoE-fork covers "what can roll here" better and is versioned and
licensed; Craft of Exile publishes no licence or terms at all. If we add it for its
pre-joined tier/weight tables, the data stays local and is never redistributed. Note its
`.json` files are actually JS assignments — the body starts `poecd={…}`.
