# Copy review: Norwegian strings that need a native look

Strings the author was not fully sure about. A native speaker should confirm or rewrite them, then
delete the row. See [`VOICE.md`](VOICE.md).

| Key | EN | NB | Why unsure |
|---|---|---|---|
| `start.eyebrow` | Payment provider | Betalingsleverandør | Short label above the heading; maybe too plain. |
| `start.entity.sole_trader` | Sole trader | Enkeltpersonforetak | Long for a card title; "ENK" alone may be clearer. |
| `start.billing.one_time` | One-time | Engangskjøp | Fine for products; check it also reads right for services. |
| `readiness.status.attention` | Worth fixing | Bør rettes | Tone: could be "Bør fikses". |
| `fix.not_bot_blocked` | Let the review bot in ... | Slipp vurderingsroboten inn ... | "vurderingsroboten" is a compound I made up. |
| `readiness.manual.no_fake_social_proof` | Do not show invented testimonials ... | Ikke vis oppdiktede anbefalinger ... | "oppdiktede anbefalinger" vs "falske omtaler". |
| `scan.check.mor_clause.title` | Terms name the Merchant of Record | Vilkårene nevner Merchant of Record | No common Norwegian term; kept in English on purpose. |
| `start.wants_mor` | I want the provider to handle VAT ... | Jeg vil at leverandøren skal håndtere MVA ... | Uses "MVA" in capitals here; elsewhere "mva." |
| `start.keep_line` | On a {price} sale you keep {keep} | På et salg på {price} sitter du igjen med {keep} | "sitter du igjen med" is idiomatic but informal. |
| `start.hero.line` | {status}, {ready} of {total} ready | {status}, {ready} av {total} klare | Agreement of "klare" with the status word. |
| `start.entity.*.hint_example` | ... for example {example} | ... for eksempel {example} | Local legal-form names are not translated. |
| `cli.*`, `connect.*`, `golive.*`, `doctor.*` (all of them) | see `messages.en.json` | see `messages.nb.json` | Written natively but not yet read by a Norwegian speaker. Most unsure: `connect.line.manual_done` ("Gjort av deg"), `connect.step.verify_event.title`, `doctor.webhook.title`, `golive.remaining`, and "sandkassekasse" for a sandbox checkout. |
