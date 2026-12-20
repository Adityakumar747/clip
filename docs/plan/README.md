# ClipStudio · Product aur delivery plan

Start with the [creator-platform research and roadmap](04-creator-platform.md), [42-finding release checklist](05-release-checklist.md), [local studio guide](local-studio.md), [assistant setup](assistant-setup.md) and [publishing guide](publishing.md). The earlier discovery notes below describe the original baseline.

**17 December 2026 · Planning draft · Existing working tree including local changes**

**Product ka promise** — Ek long recording se best standalone moments choose karo, Hinglish sahi karo aur selected clips ko apne style mein export karo. Agar ek short pehle se ready hai, seedha usko edit karo.

Pehla audience Hindi, English aur Hinglish mein bolne wale podcasters, educators aur solo creators maana hai. Private, single-creator workflow se shuru karna meri recommendation hai. Public SaaS, budgets aur final brand abhi decide nahi hue. ClipStudio current working name hai. **Piku**, ek chhota headphone pehna hua bird, original mascot ka working concept hai.

| Agar aapko ye dekhna hai | Yahan padhein |
|---|---|
| Moonshot aur doosre editors se kya seekha, project abhi kya karta hai, kaunse issues reproduce hue | [Research, measurements aur code audit](01-research.md) |
| Home se export tak har screen, mascot ka role, desktop, phone aur language details | [UI aur creator journey](02-experience.md) |
| Code ko kaise organize karein, edit timing, API, migration, security, test cases aur pehle engineering tasks | [Engineering aur delivery](03-engineering.md) |

## Sabse pehle kya badlega

1. **Ek hi edit ka har jagah ek result.** 8 s ke controlled test mein direct export 6.807 s tha, review ke baad 8 s. Single review ne title settings bhi renderer ko nahi bheji. Pehle ek shared edit plan save karenge. Uske baad review default banayenge.
2. **Upload aur ek clear action.** Phone par pehla submit control y≈1,001 px tha. Goal hai 390×844 par source, mode, language aur primary button bina scroll ke. Detailed title controls editor ke andar.
3. **Sirf pasand ki clips export karo.** Candidate pehle original recording se play hoga. Hook, context, ending aur exact time dikhayenge. Creator choose, adjust aur compare kar sakega. 6/10 minimum aur requested count ki ceiling preserve rahegi.
4. **Kaam wapas mile.** Project URL, recent projects, saved transcript fixes, undo aur versioned renders. Ek tab band hone se creator ko upload dobara na karna pade.
5. **Public access se pehle data protection.** Account, media aur publishing permissions isolate karenge. Tab tak local/private use, publishing default off karna hai. [Release blockers](03-engineering.md#public-release-gate) ko public demo se pehle close karna hoga.

## Research se product decision

[Moonshot ki clipping guide](https://makemoonshot.co/blog/how-to-start-clipping) chosen clip ko finish karne ka workflow batati hai. [OpusClip](https://www.opus.pro/clipanything) moment discovery par focus karta hai. Hamaare paas discovery aur finishing ke building blocks already hain. Inko ek project, ek transcript aur ek editor mein jodna sabse high-value kaam hai. Real difference tab dikhega jab naam ek baar correct karne se sab selected clips ke captions sahi hon aur original speech preserve rahe.

**Example journey** · 28-minute podcast → Find clips, max 5 → 3 distinct moments mile → source context sun kar 2 select kiye → “Anaya” sab clips mein correct kiya → ek clean aur ek energetic version preview kiya → dono ka 9:16 MP4 aur matching SRT mila. Ye proposed experience hai, measured outcome nahi.

## Feature priorities

| Priority | Creator ko kya milega | Existing work ka use | Kab ready maanenge |
|---|---|---|---|
| P0 · Reliability | Safe drafts, identical cuts/titles, cancel aur retry | Job JSON, checkpoints, FFmpeg, existing review endpoints | Direct, single, batch aur re-render ke same revision par timing aur layers match |
| P0 · Create | File ya supported link, Find clips / Auto Edit, script sample, ek CTA | JobForm, quality check, presets | Explicit mode ko duration override na kare. Primary action desktop aur phone par visible |
| P0 · Review | Play, why selected, context handles, shortlist, no-match recovery, manual range | PreRenderReview, selector, source stream | Rejected clip ka final encode zero. Empty list par transcript aur manual controls available |
| P0 · Edit | Text fix, separate video cut, restore, glossary, timing, clean captions, saved revisions | Captions, timeline, Hinglish polish, ClipStudio | Spelling correction se audio intact. Cut se caption, title aur sound saath move hon |
| P0 · Deliver | 9:16 MP4, SRT, individual/selected ZIP, last good version | Current renderer aur downloads | ZIP mein wahi revisions jo user ne select kiye. SRT time edited output se match |
| P1 · Find faster | Transcript keyword, topic, include/exclude range, related moments grouped, hook variants | Chunking, word timings, energy peaks | Har suggestion se original line tak jump ho. Similar answers ek group mein |
| P1 · Better picture | Speaker-aware reframe, two-person split, slides + face, manual lock, fit/blur, 1:1 aur 16:9 | Face survey, OpenCV, manual crop, existing layouts | Two-speaker recording mein face cut ya rapid switching ko annotated sample par check karein |
| P1 · Style | 6 curated recipes, saved brand kit, replace B-roll, move SFX/zooms, custom music, raw/edit compare | Current 16 title designs, looks, music, Remotion | Sample aur own footage clearly labeled. Missing model/asset ka visible fallback |
| P1 · Captions only | Standalone subtitle file, VTT, bilingual alternate track, no-video route | Word timestamps aur caption grouping | SRT-only job ko video encode ki zarurat na ho. Audio inputs alag validation ke baad |
| P2 · Repurpose | Cover frame + headline, platform copy, chapters, narrated short, translations | Alternate titles, Shorts Studio, TTS, end card | Names, numbers aur claims approve karne ke baad hi save/share |
| P2 · Team and publish | Timestamped comments, approval, channel presets, scheduling, failure history | Publisher Hub, SQLite queue, providers | Approval jis version ko mila tha sirf wahi post ho. Duplicate retry se duplicate post na ho |
| P2 · Learn | Creator feedback, accepted vs rejected moments, opt-in platform results | Existing feedback endpoint | Example aur real data visibly alag, metrics source aur date dikhayein |
| Experiment | Visual search for low-speech gaming, multilingual dubbing, reference-style matching | Separate experiments behind toggles | Speech workflow stable ho aur creator sessions mein demand mile tab evaluate |

**Limit scope** · First release mein new framework, hundreds of extra preset combinations, open-ended AI chat, automatic posting, subscriptions aur multi-machine processing defer karein. Existing Shorts aur Publisher functionality ko delete karne ki zarurat nahi. Secondary tools mein rakhein aur current permissions maintain karein.

## Kaam ka order

Rough estimate ek experienced full-stack developer ke liye hai, current local setup aur available models assume karke. Yeh planning ranges hain. Live platform approvals, public hosting, model tuning aur device supply alag hain.

| Stage | Approx. engineering effort | Deliverable aur exit check |
|---|---|---|
| 0 · Stabilize | 3–5 working days | Baseline fixtures, dependency/setup fixes, default-off publishing, public access blockers recorded, failing parity test fixed |
| 1 · Start and resume | 4–6 days | Slim home, Piku states, explicit modes, recent jobs/recovery. Browser reload se same job aur status khule |
| 2 · Pick moments | 4–7 days | Saved candidates, context playback, source scrub, selection and manual fallback. Unselected candidates unrendered |
| 3 · Edit and export | 6–10 days | Shared revision, script correction vs cut, undo, short proof render, versioned MP4/SRT/ZIP |
| 4 · Private pilot | 3–5 days plus creator availability | Real Hinglish speech, phone and desktop sessions, top blockers fixed, go/no-go review |
| Next | Pilot evidence ke baad re-estimate | First P1 bet speaker framing ya transcript discovery, actual rejection reasons ke hisaab se. Public release ka separate gate |

**First private pilot estimate** · 20–33 engineering days. Existing large files aur preview differences sabse bade unknowns hain. Stage 0 ke baad estimate dobara banayein. Agar scope kam karna ho to ek style, ek resolution aur single clip export se pilot karein. Draft recovery, accurate timing aur review ko rakhein.

## Success kaise measure karenge

Pilot ke liye proposed targets hain. Abhi conversion, accuracy, render speed ya user satisfaction ka measured baseline available nahi hai.

- 5 creators, har creator ek 20–45 s take aur ek 10–30 min recording. Phone aur desktop dono cover karein. Same recordings ka current vs proposed task order alternate karein. Permission ke saath media lein.
- Kam se kam 4/5 creators bina help ke ek short export aur ek long recording se moment select kar sakein. Note karein kis word, control ya decision par rukna pada.
- Har long recording mein top 3 mein se kitne moments minor changes ke saath usable lage, aur human-chosen good moments kitne miss hue. Low-quality control recording mein empty result bhi valid hai. Quality threshold ko count ke liye lower na karein.
- Time to first playable candidate, first usable export, active editing seconds aur processing wait alag record karein. Source duration, device, resolution, provider aur model saath note karein. Aim median active editing time mein 30% reduction, same media aur task par.
- Har sample par wrong names/numbers, Hindi script issues, cut-off speech, missing effects, speaker framing aur unwanted music log karein. Data loss, unexpected publication, credentials exposure ya meaning-changing cut release ko block karega.
- Existing [creator test guide](../../AUTO_EDIT_TEST_GUIDE.md) ki pending physical-device checks aur [Director notes](../../DIRECTOR.md) ke batch hold ko carry forward karein. [Engineering test matrix](03-engineering.md#verification-matrix) mein proposed automated checks hain.

## Decisions open hain

- **Brand** · ClipStudio + Piku working direction. Name clearance aur creator feedback ke baad lock karein.
- **Hosting** · Local/private first. Agar public multi-user launch day one par chahiye to authentication, workspace isolation, storage quotas aur deployment work Stage 1 ke pehle aayega.
- **Cost** · Existing local and configured providers ka use. Pahle real hardware par minutes, disk aur provider usage log karein. Uske baad pricing aur free limits set karein.
- **Default** · Duration sirf suggestion de. Find clips mein review pehle, Auto Edit mein full timeline rahe. Story cuts aur filler removal ke effects alag explain karein.
