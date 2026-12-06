# Copy review: strings that need a native look

Strings the author was not fully sure about. A native speaker should confirm or rewrite them, then
delete the row. See [`VOICE.md`](VOICE.md).

## Polish, Swedish and German (added with the five-language site)

The `pl`, `sv` and `de` catalogs (web, shared SDK messages and the provider facts in
`providers.yaml`) were AI-drafted and **have not been read by a native speaker**. This covers every
key, including the legal pages (`legal.*`, `terms.*`, `privacy.*`, `refund.*`, `contact.*`), which
are also **not lawyer-reviewed** in any language. Ask a native reader to go through each catalog
once, starting with the legal pages, `guide.*` and `start.tax.*`, and record doubts as rows below
(add a column per language if needed). Words that are the same as English on purpose
(`Hosting`, `Menu`, `Guide` in Swedish, `Operator`) are allow-listed in `scripts/copy_rules.yaml`.

## Norwegian

| Key | EN | NO | Why unsure |
|---|---|---|---|
| `start.eyebrow` | Payment provider | Betalingsleverandør | Short label above the heading; maybe too plain. |
| `start.entity.sole_trader` | Sole trader | Enkeltpersonforetak | Long for a card title; "ENK" alone may be clearer. |
| `start.billing.one_time` | One-time | Engangskjøp | Fine for products; check it also reads right for services. |
| `readiness.status.attention` | Worth fixing | Bør rettes | Tone: could be "Bør fikses". |
| `fix.not_bot_blocked` | Let the review bot in ... | Slipp vurderingsroboten inn ... | "vurderingsroboten" is a compound I made up. |
| `readiness.manual.no_fake_social_proof` | Do not show invented testimonials ... | Ikke vis oppdiktede anbefalinger ... | "oppdiktede anbefalinger" vs "falske omtaler". |
| `scan.check.mor_clause.title` | Terms name the Merchant of Record | Vilkårene nevner Merchant of Record | No common Norwegian term; kept in English on purpose. |
| `start.keep_line` | On a {price} sale you keep {keep} | På et salg på {price} sitter du igjen med {keep} | "sitter du igjen med" is idiomatic but informal. |
| `start.hero.line` | {status}, {ready} of {total} ready | {status}, {ready} av {total} klare | Agreement of "klare" with the status word. |
| `start.entity.*.hint_example` | ... for example {example} | ... for eksempel {example} | Local legal-form names are not translated. |
| `cli.*`, `connect.*`, `golive.*`, `doctor.*` (all of them) | see `messages.en.json` | see `messages.no.json` | Written natively but not yet read by a Norwegian speaker. Most unsure: `connect.line.manual_done` ("Gjort av deg"), `connect.step.verify_event.title`, `doctor.webhook.title`, `golive.remaining`, and "sandkassekasse" for a sandbox checkout. |
| `start.tax.mor` / `start.tax.self` / `start.tax.unsure` | Let the provider handle VAT and sales tax for me ... | La leverandøren ta seg av mva og salgsskatt for meg ... | Labels follow the brief. "salgsskatt" is not a Norwegian tax term (it is US sales tax); consider "mva og andre salgsavgifter". |
| `match.tax.model.self` | handling tax yourself | å ta skatten selv | Used inside "Vi foreslår {model}."; reads fine, but "skatten" for mva is loose. |
| `match.tax.rule.*` | see `messages.en.json` | see `messages.no.json` | "har sjelden en regnskapsfører på lur" is idiomatic but informal. |
| `start.tax.row.*` | see `locales/en.json` | see `locales/no.json` | "mva- og OSS-meldinger" for VAT and OSS returns; confirm the usual term. |
| `start.other_model.merchant_of_record` | Merchant of Record options: ... | Merchant of Record-alternativer: ... | Hyphenated compound with an English term. |
| `match.approx.quote_only`, `start.pricing_on_request` | Pricing on request | Pris på forespørsel | Fine, but "Pris etter avtale" may be more common. |
| `refund.*`, `terms.*`, `privacy.*`, `contact.*` (all of them) | see `locales/en.json` | see `locales/no.json` | Legal-style copy written natively, not read by a Norwegian speaker or a lawyer. Most unsure: "Refusjons- og oppsigelsesvilkår" for "Refund and cancellation policy" (consider "Angrerett og refusjon"), "krever inn skatt og mva", "Polsk rett gjelder" and "ufravikelig forbrukerlovgivning" in the terms, and "personvernforordningen (GDPR)". |
| `meta.*` | see `locales/en.json` | see `locales/no.json` | Page titles and descriptions for search results; check length and tone. |
| `pricing.accept` | By buying you accept the Terms and the Refund policy. | Når du kjøper, godtar du vilkårene og refusjonsreglene. | "refusjonsreglene" vs "refusjonsvilkårene" (the page itself is titled "vilkår"). |
| `guide.*`, `meta.guide.*` (all of them) | see `locales/en.json` | see `locales/no.json` | Written natively, not read by a Norwegian speaker. Most unsure: "Veiviser" for "Guide", "kasse" for checkout in "live kasse" and "testkasse", "Dette ser du" for "What you'll see", "Står du fast?", "Merk steg {n} som ferdig", "Begynn på nytt", and the copy-as-prompt text (`guide.prompt.*`), which is read by an assistant as well as by you. |
| `guide.overview.role.*` | Merchant of Record: sells to your customer and handles the tax. | Merchant of Record: selger til kunden din og tar seg av avgiftene. | "avgiftene" for VAT and sales tax together; consider "mva og skatt". |
