# Voice

Everything a person reads in Merqli (web, CLI, errors, guide) follows this page. The banned words
and style limits live in [`scripts/copy_rules.yaml`](../scripts/copy_rules.yaml); the same file feeds
`python scripts/lint_copy.py`, which runs in CI and as `npm run lint:copy` in `web/`.

## The voice in one paragraph

Personal, warm, positive, plain. We sound like a friendly founder who has done this before and wants
you to get it working. Short sentences. Concrete verbs: "paste the key", "run this command". We talk
to the reader directly ("you" / "du"). We say what will happen and how long it takes. We admit what
we don't know. No hype.

## Native, not translated

English is the source of *meaning*, not of wording. Write the Norwegian Bokmål the way a Norwegian
founder would say it, from the same intent. Do not follow English sentence structure or idioms. If a
string only makes sense as a translation, rewrite it.

Use the terms people actually use: *betalingsleverandør*, *kasse* (checkout), *merverdiavgift* /
*mva*, *enkeltpersonforetak (ENK)*, *aksjeselskap (AS)*, *utbetaling*, *abonnement*, *engangskjøp*,
*vilkår*, *personvernerklæring*, *angrerett*, *testmodus*. Keep proper nouns and unavoidable tech
words (webhook, API, CLI) as they are, and explain them once in plain words the first time they
appear in a guide.

## Banned words and phrases

Checked by the lint, case-insensitive, whole phrase. The full list is in `scripts/copy_rules.yaml`.

- EN: seamless, leverage, unlock, empower, elevate, robust, delve, supercharge, streamline, harness,
  unleash, cutting-edge, game-changer, revolutionize, best-in-class, world-class, holistic,
  landscape, plethora, "dive in", "it's important to note", "look no further", effortless, please,
  and the other filler in the file.
- NB: sømløs, "utnytte potensialet", "i dagens digitale landskap", revolusjonerende, banebrytende,
  "skreddersydd løsning", "levere verdi", "låse opp", helhetlig, innovativ, "digital reise",
  "på daglig basis", adressere, booste, vennligst.

Style limits:

- No emojis in UI copy.
- At most one exclamation mark per string, and none in headings or errors.
- At most one em dash per string, and none in headings. Prefer a period or a comma.
- No ALL CAPS words except acronyms (API, CLI, MCP, VAT, ENK, AS, PL ...).
- No "please" / "vennligst". Ask plainly: "Paste the key."

## Good and bad: English

| Bad | Good |
|---|---|
| Seamlessly connect your payment provider and unlock effortless billing. | Paste your test key. Merqli sets up the product and the webhook, then checks that it works. |
| We leverage a robust engine to evaluate your eligibility. | We check your answers against each provider's rules and tell you who will take you, and why. |
| Please be advised that your site may not meet requirements. | Your site is missing a refund policy. Add one and scan again. |
| Elevate your checkout experience! | Add a checkout in about 5 minutes. |
| An error occurred while processing your request. | That didn't work. This looks like a live key. Use a test key. |
| No data available. | Nothing here yet. Run `merqli simulate` to see your first event. |
| Submit | Check my site |
| Processing... | Checking your site. Takes about 20 seconds. |
| Our world-class solution handles VAT. | Paddle sells to your customer and handles VAT. You get a payout. |

## Good and bad: Norwegian Bokmål

| Dårlig | Bra |
|---|---|
| Koble sømløst til din betalingsleverandør og utnytt potensialet i betalingene dine. | Lim inn testnøkkelen. Merqli lager produktet og webhooken og sjekker at alt virker. |
| Dette vil levere verdi til dine kunder. | Kundene dine får det de har betalt for med en gang. |
| Vennligst oppgi din API-nøkkel. | Lim inn API-nøkkelen. |
| En feil oppstod under behandling av din forespørsel. | Det gikk ikke. Nøkkelen ser ut til å være fra live-modus. Bruk en testnøkkel. |
| Ingen data tilgjengelig. | Ingenting her ennå. Kjør `merqli simulate` for å se den første hendelsen. |
| Send inn | Sjekk siden min |
| Behandler ... | Sjekker siden din. Tar ca. 20 sekunder. |
| Vår robuste løsning håndterer merverdiavgift. | Paddle selger til kunden din og tar seg av mva. Du får utbetaling. |
| Utforsk våre skreddersydde løsninger. | Se hva som passer for deg. |

Also: error messages say what happened and what to do next. Empty states say the next action in one
sentence. Buttons are verbs. Time estimates are plain ("Takes about 2 minutes" / "Tar ca. 2 minutter").

## Process

- Write NB first-hand for each string. Never machine-translate the EN text.
- List every NB string you are unsure about in [`COPY_REVIEW.md`](COPY_REVIEW.md) (key, EN text, NB
  text, why unsure) so a native speaker can review it.
- Polish and other locales follow the same rules.
