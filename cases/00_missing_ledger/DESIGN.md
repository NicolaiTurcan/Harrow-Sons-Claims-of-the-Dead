# The Missing Ledger: case design

For the author only: the whole truth of the tutorial case. Never indexed for retrieval and never
shown to the model. Background lives in `lore/`; every secret lives only in an NPC fact.

Status: draft of 11 December 2026, for approval before PM meeting 1 (16 December). The case
files (`case.yaml`, `scenes/`, `npcs/`, `evidence.yaml`, `endings.yaml`, `i18n/en/`) were written
from this design on 11 December; the scene pictures and hotspot polygons are placeholders until
the art is made in stage 4.

## 1. The case in one paragraph

London, Thursday 15 October 1891. The auditors arrive at Harrow & Sons at five o'clock, and the
claims ledger with the SS *Marigold* claim has vanished from the clerks' office. Everyone suspects
the nervous junior clerk, Arthur Bell. In truth the senior clerk, Silas Gowan, paid the
*Marigold*'s owner £4,800 on a cargo claim the surveyor valued at £1,800 and took £1,000 for
himself. When Bell noticed the figure on Tuesday, Gowan tore out the surveyor's page, burnt it,
and hid the ledger in Mr Harrow's own office, meaning to rewrite the page tonight and put the book
back before the audit. The case teaches every mechanic in 10–15 minutes: examining, keeping
evidence, asking, persuading, pressing, presenting, the clock, search risk and the accusation.

## 2. Setting

- **Harrow & Sons Assurance**, Fenchurch Street, City of London. Two scenes: the clerks' office
  and Mr Harrow's private office next to it.
- **Time:** 09:00 to 17:00, when the auditors from Pyke & Dunmore arrive. One day, no night.
- **Mr Reginald Harrow** is at Lloyd's all day and appears only in the introduction and the
  endings. He has left Gowan the key to his office, as he always does.

### Introduction text (goes to `i18n/en/strings.yaml` as `intro`)

> London, October 1891. At five o'clock this afternoon the auditors from Pyke & Dunmore will
> walk into Harrow & Sons, and the claims ledger for the quarter has gone missing from the
> clerks' office. Mr Harrow is at Lloyd's until the evening. He has left a note on your desk:
>
> "Graves. Find the book before five, and find out who took it. Quietly. R.H."
>
> You have until five o'clock.

## 3. The *Marigold* claim (the truth)

- In August 1891 the steamer SS *Marigold*, owned by Mr Obadiah Crane of Wapping, shipped
  water in a Biscay gale and damaged part of a cargo of tea. Crane claimed on the cargo policy.
- The company's surveyor valued the damage at **£1,800**. Gowan, who handles cargo claims,
  entered and paid **£4,800**. Crane paid Gowan **£1,000** in notes for his trouble.
- On Tuesday 13 October Bell, checking totals, noticed that the *Marigold* figure did not match
  the surveyor's report and asked Gowan about it. Gowan said he would look into it.
- On Wednesday evening, alone in the office, Gowan tore the surveyor's page out of the ledger and
  burnt it in the clerks' office grate; the fire was low, and a corner survived. He wrote a new
  total on his blotter to practise the figures. Then he hid the ledger in the false bottom of the
  archive cabinet in Mr Harrow's office, which he had the key to, meaning to rewrite the page
  that night and put the book back in the morning before anyone missed it.
- Bell came in early on Thursday, found the ledger gone and raised the alarm before Gowan could
  put it back. Gowan let suspicion fall on Bell.

Bell's own secret is harmless: he has been borrowing Mr Harrow's actuarial books from the private
office after hours, without permission, to study for the Institute of Actuaries examination. He is
terrified of being found out, which is why he looks guilty.

## 4. People

| NPC | Age | Met in | Trust | Pressure | Refuses below | Persuade | Press (trust / pressure) |
|---|---|---|---|---|---|---|---|
| Arthur Bell, junior clerk | 22 | clerks' office | 50 | 20 | 20 | +10 | −10 / +15 |
| Silas Gowan, senior clerk (guilty) | 48 | clerks' office | 40 | 5 | 15 | +5 | −4 / +12 |

Both are met in the clerks' office, so the tutorial needs one talk picture with both clerks at
their desks.

- **Arthur Bell:** thin, earnest, ink on his cuffs, frightened of losing his place. Tells the
  truth except about the borrowed books.
- **Silas Gowan:** twenty-six years with the firm, respected, dry, helpful in a way that steers
  Graves towards Bell. Has a sick wife and doctor's bills; that is his reason, not an excuse.

## 5. Scenes and hotspots

| Scene | Kind | Owner (risk) | Hotspots (evidence in bold) |
|---|---|---|---|
| `clerks_office` | shared, start | none | **`gowans_blotter`** (a new total, "£4,800", written backwards in fresh ink on the blotting paper), **`fireplace`** (evidence `burnt_fragment`: a charred corner of a ledger page, "*Marigold*... surveyor's estimate £1,8—"), **`gowans_coat`** (evidence `crane_note` in the pocket: "Our arrangement stands. With thanks. O.C."), `bells_desk` (actuarial notes: Bell is studying), decoys `ledger_shelf` (an empty gap where the book stood), `copying_press`, `wall_clock`, `window` |
| `harrows_office` | private | Gowan, +5% per object examined | `archive_cabinet` (sets `noticed_false_bottom`: the bottom drawer is shallower inside than outside), **`hidden_ledger`** (appears after `noticed_false_bottom`), `bookcase` (a gap among the actuarial books), decoys `harrows_desk`, `globe`, `albion_ledger` |

**The arc hint:** `albion_ledger` is a dusty old ledger with the crest of Albion Mutual of Bristol
on its spine. It is not evidence and nobody comments on it. Graves's examine text is one dry line:
"Albion Mutual. I have not seen that crest in twenty-five years." No more, ever, in this case.

## 6. Topics and facts

Topics: `bell`, `gowan`, evidence ids, and the subjects `the_ledger`, `the_marigold` and
`harrows_office`. (`tuesday` was dropped: no fact is on it; Tuesday is part of `the_marigold`.)

*Broken by* (17 December) is what catches a lie: once it is told and this holds, in either
order, the notebook strikes it through with Graves's thought on it. It changes no rule. The
tutorial shows it with both of Gowan's lies.

### Bell (`bell`)
- `b_ledger` · the_ledger · always → the ledger was on the shelf when he left last night and gone
  when he came in at eight.
- `b_marigold` · the_marigold · trust ≥ 60 → on Tuesday he noticed the *Marigold* payment did not
  match the surveyor's report and asked Mr Gowan. Sets `bell_noticed`.
- `b_key` · harrows_office · always → Mr Gowan keeps the guv'nor's key when he is out. Evidence
  `bell_testimony_key`.
- `b_books` · bell · pressure ≥ 50 or flag `bell_books_seen` (set by examining `bells_desk`) →
  admits borrowing Mr Harrow's actuarial books after hours. Trust +10 (relief). Sets
  `bell_books`.
- `b_gowan_late` · gowan · trust ≥ 60 → Mr Gowan stayed late on Wednesday; Bell saw the light
  under the door when he went for his omnibus. Sets `gowan_stayed_late`.

### Gowan (`gowan`)
- `g_ledger` · the_ledger · always → *lie:* young Bell was the last to leave last night; he has
  been odd all week. *Broken by* flag `gowan_stayed_late`.
- `g_marigold_lie` · the_marigold · always → *lie:* a straightforward claim, properly surveyed.
  *Broken by* `burnt_fragment` or flag `bell_noticed`.
- `g_key` · harrows_office · always → yes, he holds Mr Harrow's key; nobody has been in there.
- `g_fragment` · burnt_fragment · presented `burnt_fragment` → goes pale; "Old papers. Any of us
  might burn old papers." Pressure +20.
- `g_note` · crane_note · presented `crane_note` → "A private matter, Mr Graves." Pressure +25.
  Sets `gowan_cornered`.
- `g_marigold_true` · the_marigold · flag `bell_noticed` and pressure ≥ 50 → admits the figure was
  "generous" and that Bell asked about it. Sets `marigold_overpaid`.

Gowan never confesses in conversation; he confesses in the solved ending. In `npcs/gowan.yaml`
`g_marigold_true` comes before `g_marigold_lie`, and the lie needs `marigold_overpaid` unset: asked
late, Gowan tells only the truth; asked early, he lies first and admits it later.

## 7. Evidence matrix

| Evidence | Where | Shown to | Points to | Accusation slot |
|---|---|---|---|---|
| `gowans_blotter` | clerks' office | Gowan: pressure +15 | Gowan was rewriting the figures | means |
| `burnt_fragment` | clerks' office fireplace | Gowan: `g_fragment` | a page was burnt; the true figure | means |
| `crane_note` | Gowan's coat | Gowan: `g_note` | Crane paid Gowan | motive |
| `bell_testimony_key` | Bell's fact `b_key` | Gowan: pressure +10 | only Gowan could open Harrow's office | opportunity |
| `hidden_ledger` | Harrow's office, false bottom | Gowan: pressure +20; Bell: trust +10 | the book was hidden where only a key holder could put it | opportunity |

## 8. Tutorial steps

The tutorial is a sequence of short prompts from Graves's own thoughts, shown once each:

1. Examine the empty gap on `ledger_shelf` (examining, the clock moves).
2. Take the `burnt_fragment` from the fireplace into the notebook (keeping evidence).
3. Ask Bell about `the_ledger`, then persuade him (asking and persuading; trust rises).
4. Ask Bell about `harrows_office` (a testimony goes into the notebook).
5. Search Mr Harrow's office (search risk: Gowan may walk in).
6. Present the fragment to Gowan and press him (presenting and pressing).
7. Accuse, with motive, means and opportunity.

## 9. Endings

All three end with Mr Harrow handing Graves the Vael file: "Cornwall, Graves. Twenty thousand
pounds on one man's life. Go and see."

| # | Ending | Condition | What happens |
|---|---|---|---|
| 1 | `solved` | accused `gowan`; motive `crane_note`; means `burnt_fragment` or `gowans_blotter`; opportunity `bell_testimony_key` or `hidden_ledger` | Gowan confesses; the auditors find the book in order but for one page, and Harrow deals with Crane himself. Harrow is dry but pleased: "You'll do" |
| 2 | `mistake` | accused `bell`, `gowan` with the wrong evidence, or `suicide` (nobody died here, so it is simply wrong) | Harrow listens, then points out what Graves missed: the blotter, the coat, the key. Gowan is found out anyway, and Bell keeps his place. "Next time, look before you leap" |
| 3 | `audit` | always (five o'clock came) | The auditors find the hole in the accounts. Gowan is caught by the auditors, not by Graves. Harrow is not pleased |

## 10. Golden paths

Recorded in `hs play-text` and kept in `playthroughs/<ending>.yaml`; pytest replays them.

- **solved:** clerks' office: take `burnt_fragment`; Gowan: ask `the_ledger` and `the_marigold`
  (two lies; the fragment catches the second at once); take `crane_note`; Bell: persuade on
  `gowan` (→ `gowan_stayed_late`, which catches the first), ask `harrows_office`
  (→ `bell_testimony_key`); accuse Gowan with `crane_note` / `burnt_fragment` /
  `bell_testimony_key`.
- **mistake:** accuse Bell with any items.
- **audit:** wait until 17:00.

## 11. Secrets that must never appear in `lore/`

These become `lore_secrets` in `case.yaml` when the case files are written.

`£4,800`, `£1,800`, `Crane paid`, `false bottom`, `blotter`, `burnt`, `actuarial books`,
`Institute of Actuaries`, `Albion Mutual`.
