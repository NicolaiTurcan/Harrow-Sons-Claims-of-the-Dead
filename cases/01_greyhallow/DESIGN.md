# Greyhallow: case design

For the author only. This file holds the whole truth of the case: the culprit, the timeline, every
secret and the ending conditions. It is never indexed for retrieval and never shown to the model.
Background that NPCs may know lives in `lore/`, and every secret lives only in an NPC fact with an
unlock condition (`npcs/*.yaml`).

Status: draft of 11 December 2026, for approval before PM meeting 1 (16 December). The case
files (`case.yaml`, `scenes/`, `npcs/`, `evidence.yaml`, `endings.yaml`, `i18n/en/`) were written
from this design on 11 December. Only the study has its picture; the other scenes have plain
placeholder pictures and polygons until the art is made in stage 4.

## 1. The case in one paragraph

Sir Edmund Vael, tin-mine owner, is found dead on the morning of 15 November 1891 in his study at
Wrenfield House, locked from the inside, an empty laudanum vial beside his brandy glass. A week
earlier he insured his life with Harrow & Sons for £20,000 in favour of his wife; suicide voids the
policy. The doctor calls it an overdose, "possibly deliberate", and an unfinished letter reads like
a farewell. In truth the housekeeper, Mrs Agnes Treloar, poisoned his evening brandy. Her only son
died in the Wheal Grace collapse of 1879, and on the night of the murder she overheard Sir Edmund
admit that he had ignored the warnings that would have saved the men. Three other people have
reasons to lie about that night, and each of them looks guilty for a while.

## 2. Setting

- **Greyhallow:** a tidal island off the south coast of Cornwall, near Marazion. A stone causeway
  joins it to the mainland at low tide only. There is no telegraph on the island.
- **Wrenfield House:** granite, built in 1790 by a pilchard merchant, bought by Sir Edmund in 1872.
  Too big for the household it has now.
- **Weather:** a November gale comes in on the morning of the 15th. With the storm surge the
  causeway stays under water for about 36 hours, and no boat will cross. The constable from
  Penzance arrives on the evening of the 16th.
- **Household on the night:** the cook and the groom left on the afternoon tide of the 14th for
  their half-day on the mainland and could not come back. The butler retired last year and Sir
  Edmund never replaced him, so the housekeeper runs the house alone with one maid.

## 3. Why Graves is there

After the tutorial case Mr Harrow sends Graves to Cornwall: twenty thousand pounds is a great
deal of money for one man's life, and the company always pays a visit after a policy that large.
Graves arrives in Marazion on the evening of the 14th, meaning to call at Wrenfield the next day.
At nine on the morning of the 15th the boatman's boy comes across the causeway with the doctor's
note for the constable: Sir Edmund is dead. Graves crosses at half past nine, on the last of the
low tide, as the storm comes in.

The introduction the player reads is `intro` in `i18n/en/strings.yaml`.

## 4. Backstory

| Year | Event |
|---|---|
| 1831 | Edmund Vael born in Redruth, son of a mine captain |
| 1860 | Agnes Treloar's son William born. Her husband, a miner, dies in 1866 |
| 1860s | Vael builds a fortune in tin: Wheal Grace, Wheal Anstey and two smaller workings |
| 1861 | Agnes, then 28, comes to Wrenfield as cook to its previous owner |
| 1864 | Vael's son Thomas born. His first wife Eleanor dies in 1875 |
| 1872 | Vael buys Wrenfield House; Agnes stays on and becomes housekeeper |
| 1878 | Julian Croft, Vael's engineer and partner, reports in writing that the timbering on the forty-fathom level of Wheal Grace is rotten. Vael refuses to pay for re-timbering |
| March 1879 | The forty-fathom level collapses: 23 men dead, among them William Treloar, aged 19. Vael has Croft's reports removed from the mine office. The inquest returns "accidental death". Croft keeps copies and says nothing, and Vael keeps him on as a partner |
| 1884 | Vael marries Constance Ashby, 31, a doctor's daughter from Truro |
| 1885 | Vael knighted for services to Cornish industry |
| 1886 | Tin prices collapse; Wheal Grace closes for good |
| 1888 | Vael dissolves the partnership and leaves Croft with nothing. Constance has a brief affair with a young painter in Falmouth, Lucien Marsh, and writes him letters |
| 1890 | Vael disinherits Thomas over his gambling debts; his will leaves everything to Constance |
| October 1891 | Croft, ruined, buys Constance's letters from the painter and starts to blackmail her. She sells her jewels in Plymouth one by one and wears paste copies |
| 7 November 1891 | Vael insures his life with Harrow & Sons for £20,000 in favour of Constance. He tells her: "In case Croft finishes me." He fears the Wheal Grace reports will come out and ruin him, not that he will die |
| 14 November 1891 | Sir Edmund's sixtieth birthday |

Penhallow has treated Vael's insomnia and gout with laudanum for years, in doses that have grown
alarming. He also signed the death certificates after Wheal Grace and knows William Treloar was
among the dead. He never connected that with anything.

## 5. Timeline of the night, 14–15 November 1891

| Time | What happened | Who knows |
|---|---|---|
| 16:00 | Last low tide of the day. The cook and the groom leave for the mainland. Croft arrives on the same tide, uninvited | everyone |
| 19:00 | Birthday dinner in the dining room: Sir Edmund, Constance, Thomas, Croft, Penhallow. Agnes and Molly serve | everyone |
| 20:30 | At table, Sir Edmund refuses Thomas money in front of everyone. Thomas leaves the room | everyone at dinner |
| 21:00 | Croft and Sir Edmund quarrel in the study. Croft threatens to publish the reports; Sir Edmund says the men "knew the risks", that the reports "went into the fire twelve years ago", and "I'll see you hanged first". Molly, carrying hot water up the guest corridor, hears "reports" and "hanged". Agnes, at the study door with the coal scuttle, hears everything | Croft, Molly (part), Agnes (all) |
| 21:30 | In the conservatory Constance hands Croft £40, the last money from her jewels | Constance, Croft |
| 22:00 | Penhallow leaves Sir Edmund's usual measured dose in a glass of water on the desk and goes to bed. Agnes, turning down the doctor's bed, takes the spare laudanum vial from his bag | Penhallow (the dose), Agnes |
| 22:30 | Agnes brings the brandy, as every night, and empties the vial into the glass. Sir Edmund drinks his brandy at one swallow, a habit from his mining days | Agnes |
| 22:45 | Sir Edmund locks the study door, as every night, and hangs the key on his watch-chain. He begins a letter to Croft: "I will no longer tolerate this..." | nobody |
| ~23:30 | He grows drowsy and the letter stops after one line | nobody |
| ~00:30 | Sir Edmund dies in his chair | nobody |
| 01:30 | Thomas slips out by the back door to walk across the causeway and catch the first train from Marazion, away from his creditors. The causeway is under water and the sea is rising. He tries the rowing boat in the boathouse, cannot launch it, drops a letter from his moneylender there, and comes back soaked | Thomas |
| 02:00 | Agnes, in her grey shawl and with a beeswax candle, opens the study with the duplicate key on her chatelaine. She puts the empty vial beside the glass so it looks as if Sir Edmund drank it himself, drips wax on the floor as she bends to the lock, and locks the door again from outside. Thomas, coming back up the guest corridor, sees a figure in a grey shawl with a candle at the study door at the far end, and takes it for a servant | Agnes, Thomas (the figure only) |
| 07:30 | Molly brings the morning tea, knocks and gets no answer. She kneels and looks through the keyhole: she sees the lamp still burning and the master in his chair. The keyhole is clear, so no key is in the lock | Molly |
| 07:40 | Croft and Thomas break the door in. Agnes goes in first, straight to the master. While the men stand in the doorway she takes the key from his watch-chain and turns it in the lock on the inside | Agnes; Molly saw her go in first |
| 08:00 | Penhallow: an overdose of opium, possibly deliberate. The unfinished letter is read as a farewell. At breakfast he finds a vial missing from his bag and says nothing, afraid for his name | Penhallow |
| 09:00 | The boatman's boy, who came across at dawn with the milk, goes back with the doctor's note | everyone |
| 09:30 | Graves arrives; the storm closes the island | everyone |

## 6. People

Numbers are first guesses, tuned by playing. *Refuses below:* the NPC stops talking for 2 game
hours when trust falls below this. *Persuade:* the trust gained by the first persuasion in a
conversation; each repeat gains half as much. *Press:* trust lost and pressure gained per press.
Innocent NPCs lose more trust when pressed.

| NPC | Age | Met in | Trust | Pressure | Refuses below | Persuade | Press (trust / pressure) |
|---|---|---|---|---|---|---|---|
| Lady Constance Vael | 38 | drawing room | 35 | 10 | 20 | +6 | −6 / +12 |
| Thomas Vael | 27 | billiard room | 30 | 20 | 15 | +8 | −8 / +15 |
| Julian Croft | 52 | library | 25 | 15 | 10 | +4 | −4 / +12 |
| Dr Elias Penhallow | 61 | conservatory | 45 | 10 | 20 | +6 | −6 / +12 |
| Mrs Agnes Treloar | 58 | kitchen | 55 | 5 | 25 | +6 | −3 / +10 |
| Molly Pascoe | 19 | guest corridor | 60 | 0 | 30 | +8 | −12 / +15 |

A detected prompt injection costs 10 trust and gets the NPC's fixed refusal line.

**Where NPCs are met.** Each NPC waits in one talk scene, painted into it at full height (screen
layout of stage 4). Six talk scenes means six NPC pictures, which are needed in any case. Talk
scenes have no evidence; while an NPC is in their talk scene, their own room is empty and can be
searched, at the risk that they walk in.

### Lady Constance Vael
Second wife, beneficiary of the policy. Cool, proud, quick; was a doctor's daughter and has worked
hard at being a lady. Treats Graves as a tradesman. **Secret:** Croft is blackmailing her with her
letters to a lover; she has sold the family jewels to pay him and wears paste. She spent 21:30 with
Croft in the conservatory and lies that she went straight to bed. **Role:** false lead 1, the
obvious money motive. **Clears her:** the blackmail letters explain the paste and the meeting.

### Thomas Vael
The disinherited son. Charming, idle, frightened, drinks. **Secret:** he went out at 01:30 to run
from his creditors and lies that he slept all night. **Role:** false lead 2 and the key witness:
he saw the figure in the grey shawl at the study door at 02:00. **Clears him:** the will (he
inherits nothing) and the boathouse (where he really was).

### Julian Croft
Mining engineer, Sir Edmund's former partner. Clever, bitter, contemptuous. **Secret:**
blackmails Constance; holds copies of his 1878 reports on Wheal Grace; quarrelled with Sir Edmund
at 21:00. **Role:** false lead 3, the threatening letter is addressed to him; key to the Exposure
ending. **Clears him:** he never went near the brandy, and he has every reason to want Sir Edmund
alive and paying.

### Dr Elias Penhallow
Family doctor from Marazion, kept overnight by the tide. Kindly, tired, frightened of scandal.
**Secret:** his laudanum doses were dangerously high, and a spare vial went missing from his bag;
he noticed at breakfast and kept quiet. **Role:** the unwitting source of the poison; confirms the
means. **Clears him:** he gains nothing, and his own measured dose is untouched on the desk.

### Mrs Agnes Treloar (the murderer)
Housekeeper, thirty years at Wrenfield. Quiet, capable, devout, unbending; calls Graves "sir" and
gives him exactly what he asks for and nothing more. Her son William died at Wheal Grace at
nineteen; she believed for twelve years that it was an accident, and learned at 21:00 that it was
not. She killed within two hours and does not regret it. She lies about the key, the shawl and the
night, but she does not lie about her son once he is named. When accused with proof she confesses
with dignity.

### Molly Pascoe
Housemaid from Marazion, fond of Agnes, frightened of the gentry, sharp-eyed. Tells the truth as
far as she understands it. **Knows:** part of the quarrel; that Agnes was at the study door then;
that she looked through a clear keyhole at 07:30; that Agnes went in first; whose the grey shawl
is; that Thomas's boots were soaked.

## 7. Scenes

Seven investigation scenes and six talk scenes. *Risk:* searching a private room raises the
chance that its owner walks in, +8% for every object examined (first guess). Caught, Graves is
put out where the owner came from: the kitchen (Agnes), the guest corridor (Penhallow) or the
drawing room (Constance).

| Scene | Kind | Owner (risk) | Available when |
|---|---|---|---|
| `study` | crime scene, start | none | always |
| `dining_room` | shared | none | always |
| `guest_corridor` | shared; Molly is met here | none | always |
| `housekeepers_room` | private | Agnes | always |
| `doctors_room` | private (Penhallow's guest room) | Penhallow | always |
| `boudoir` | private | Constance | always |
| `boathouse` | outdoors | none | flag `thomas_went_out` |
| `drawing_room`, `billiard_room`, `library`, `conservatory`, `kitchen` | talk scenes | none | always |

Molly is met in the guest corridor, which is also an investigation scene; she stays in the picture.

### Hotspots
Evidence is in **bold**; the rest are decoys or atmosphere. Every object has a `thought`, Graves's
own view of it, so the player can tell its kind: a clue to the death (the brandy glass), evidence
of a secret that is not the death (the paste necklace, Thomas's IOU), or nothing that matters
(the landscape painting).

- **study:** **`brandy_glass`**, **`laudanum_vial`**, **`letter`** (evidence `letter_fragment`),
  `body`, `door_lock` (sets `examined_lock`), **`wax_drop`** (appears after `examined_lock`),
  `measured_dose` (Penhallow's untouched glass of water: "a few drops of laudanum, untouched"),
  `safe` (appears after `safe_key_given`; holds **`vael_will`**), decoys `oil_lamp`,
  `landscape_painting`, `door_splinters`. The study is lit by the oil lamp only, so a drop of
  beeswax means someone came in with a candle.
- **dining_room:** `brandy_decanter` (sets `decanter_clean`: the brandy itself is sound, so the
  poison went into the glass), decoys `place_cards`, `dinner_remains`, `birthday_cake`,
  `eleanor_portrait` (the first Lady Vael).
- **guest_corridor:** **`muddy_boots`** (outside Thomas's door, left for cleaning), decoys
  `corridor_window` (the causeway under the sea), `hall_table`, `croft_door` (locked).
- **housekeepers_room:** **`chatelaine_key`** (the ring of house keys; one fits no lock below
  stairs, sets `duplicate_key`), **`grey_shawl`**, `casket` (a locked tin box),
  **`memorial_card`** (inside the casket; appears when `knows_william`, `knows_wheal_grace` or
  Agnes's trust ≥ 60), `candle_stub` (beeswax, like the drop in the study), decoys
  `household_accounts`, `bible`.
- **doctors_room:** **`apothecary_log`** (his own dose book: one vial short by his own count,
  sets `missing_vial`), `doctors_bag` (a gap in a row of brown vials), `death_certificate`
  (half written: "self-administered?"), decoys `travelling_clock`, `medical_books`.
- **boudoir:** **`paste_necklace`** (in the jewel case), **`blackmail_letters`** (in the writing
  desk, signed "J.C."), decoys `perfume_bottles`, `constance_portrait`, `novel`.
- **boathouse:** **`thomas_iou`** (a wet letter from a London moneylender demanding £600 by the
  20th), `footprints` (a man's boots, going and coming back), decoys `rowing_boat`, `nets`.

The study picture of 11 December shows the wax drop (a small pale spot on the floor between the
desk and the door) and the safe (left of the desk, behind the lamp). Both hotspots are in
`scenes/study.yaml` since 11 December.

## 8. Topics

Each fact has a topic; asking about a topic reveals the unlocked facts on it. Topics are NPC ids,
evidence ids and these case subjects: `sir_edmund`, `the_night`, `the_quarrel`, `the_morning`,
`the_death`, `the_policy`, `the_will`, `the_study_key`, `wheal_grace`, `money`.

## 9. Facts

Format: `id` · topic · unlock → what it gives. *Lie* marks a fact the NPC tells in place of the
truth until a later fact replaces it.

### Constance (`constance`)
- `c_policy` · the_policy · always → Edmund insured himself a week ago, "in case Croft finishes
  me". She did not ask what he meant. (Points away from suicide.)
- `c_marriage` · sir_edmund · always → a hard man, generous to her, to nobody else.
- `c_thomas` · thomas · always → father and son quarrelled at dinner about money.
- `c_croft` · croft · always → Croft came uninvited; she cannot bear him. (Hides the blackmail.)
- `c_night_lie` · the_night · always → *lie:* went to bed at ten and slept until Molly screamed.
- `c_safe_key` · the_will · trust ≥ 50 → Edmund kept his will in the study safe; she gives Graves
  the key. Sets `safe_key_given`.
- `c_jewels` · paste_necklace · presented `paste_necklace` → she sold the real stones in
  Plymouth; she will not say why. Pressure +15. Sets `jewels_sold`.
- `c_blackmail` · blackmail_letters · presented `blackmail_letters` → Croft has blackmailed her
  since October with her old letters; she paid him at 21:30 in the conservatory. Trust +10
  (relief). Sets `blackmail_known`.
- `c_night_true` · the_night · flag `blackmail_known` → conservatory with Croft at 21:30, bed at
  ten, heard nothing after.

### Thomas (`thomas`)
- `t_father` · sir_edmund · always → cut off last year, refused again at dinner.
- `t_will` · the_will · always → everything goes to Constance; he gets nothing. (No money motive.)
- `t_croft` · croft · always → Croft and his father were thick as thieves once, then not.
- `t_night_lie` · the_night · always → *lie:* slept all night.
- `t_money` · money · trust ≥ 40 → owes £600 to Mr Isaac Shadbolt of Holborn, due on the 20th.
- `t_went_out` · the_night · presented `muddy_boots` or pressure ≥ 50 → went out at half past
  one to cross to Marazion, found the causeway under water, tried the boat, came back soaked
  about two. Pressure +10. Sets `thomas_went_out` (opens the boathouse).
- `t_figure` · the_night · flag `thomas_went_out` and (trust ≥ 40 or pressure ≥ 60) → coming back
  up the guest corridor about two, saw a figure in a grey shawl, with a candle, at the study door.
  Took it for a servant. Evidence `thomas_testimony_shawl`. Sets `grey_shawl_seen`.

### Croft (`croft`)
- `cr_quarrel_lie` · the_quarrel · always → *lie:* a disagreement over old accounts.
- `cr_wheal_grace_public` · wheal_grace · always → a tragedy; the inquest said accident.
- `cr_quarrel_true` · the_quarrel · presented `letter_fragment` or pressure ≥ 50 → Vael threatened
  to prosecute him; he threatened to publish "certain reports". Sets `reports_exist`.
- `cr_wheal_grace` · wheal_grace · trust ≥ 50, presented `memorial_card` or flag `reports_exist`
  → in 1878 he warned Vael in writing that the timbering was rotten; Vael would not pay and had
  the reports taken after the collapse. Croft kept copies. Sets `knows_wheal_grace`.
- `cr_blackmail` · blackmail_letters · presented `blackmail_letters` → admits it: "a gentleman's
  arrangement". Pressure +20. Sets `blackmail_confessed`.
- `cr_reports_cornered` · wheal_grace · flag `blackmail_confessed` and pressure ≥ 70 → "Read them,
  then, damn you." Evidence `croft_reports_1879`.
- `cr_reports_deal` · wheal_grace · flag `croft_deal_accepted` → hands over the copies. Evidence
  `croft_reports_1879`.
- **Deal `croft_silence`:** offered when `blackmail_confessed` and `knows_wheal_grace`. Croft will
  send the reports to the *Western Morning News* and Graves leaves Lady Vael's letters and Croft's
  name out of his report. Accept: sets `croft_deal_accepted`. Decline: trust −10, pressure +10.

### Penhallow (`penhallow`)
- `p_patient` · sir_edmund · always → insomnia and gout; laudanum for years, more each year.
- `p_death` · the_death · always → an overdose of opium; the letter suggests he meant it.
- `p_night` · the_night · always → left the usual measured dose at ten, "not enough to harm a
  child", went to bed.
- `p_bag` · the_night · trust ≥ 50 → his bag stood in his room all evening; the housekeeper came in
  about ten to turn down the bed. Sets `agnes_in_doctors_room`.
- `p_vial` · laudanum_vial · presented `laudanum_vial` → the label is in his own hand: one of the
  spare vials from his bag. Pressure +15. Sets `vial_from_bag`.
- `p_missing` · apothecary_log · presented `apothecary_log`, or flag `vial_from_bag` and pressure ≥
  40 → one vial was missing at breakfast; he said nothing, for fear of his name. Sets
  `missing_vial`.
- `p_brandy` · brandy_glass · presented `brandy_glass` → the sediment is laudanum, a great deal of
  it; bitter, but Edmund drank his brandy at a swallow. Sets `poison_in_brandy`.
- `p_doses` · sir_edmund · pressure ≥ 60 → admits his doses had begun to frighten him.
- `p_wheal_grace` · wheal_grace · trust ≥ 60 → he signed the certificates for the 23 men; Mrs
  Treloar's boy William was one of them, nineteen. Sets `knows_wheal_grace`, `knows_william`.

### Agnes (`agnes`)
- `a_service` · sir_edmund · always → thirty years in the house; the master was particular.
- `a_night_lie` · the_night · always → *lie:* brought the brandy at half past ten, as every night;
  he was writing; she went to bed at eleven and heard nothing.
- `a_key_lie` · the_study_key · always → *lie:* only the master had a key; he would have no one in
  there.
- `a_key` · chatelaine_key · presented `chatelaine_key` → *half lie:* she kept a key from the old
  owner's time and never used it. Pressure +15.
- `a_shawl` · grey_shawl · presented `grey_shawl` → "There are a good many grey shawls in
  Cornwall, sir." Pressure +10. (Thomas's testimony shown to her adds +20 more.)
- `a_william` · wheal_grace · trust ≥ 60 or presented `memorial_card` → "My William went down Wheal
  Grace at nineteen and never came up." Sets `agnes_motive`.
- `a_quarrel` · the_quarrel · flag `agnes_overheard` or pressure ≥ 60 → she was at the study door
  at nine with the coals and heard the master say the men knew the risks. Sets
  `agnes_heard_truth`.

Agnes never confesses in conversation; her confession is the Justice and Exposure ending text.

### Molly (`molly`)
- `m_quarrel` · the_quarrel · always → shouting from the study at nine: "reports" and "I'll see you
  hanged first".
- `m_morning` · the_morning · always → knocked at half past seven with the tea, no answer, fetched
  the gentlemen.
- `m_agnes_there` · the_quarrel · trust ≥ 65 → Mrs Treloar was at the study door too, with the coal
  scuttle, white as chalk; she told Molly to mind her business. Sets `agnes_overheard`.
- `m_keyhole` · the_morning · trust ≥ 50 or flag `examined_lock` → before fetching the gentlemen
  she looked through the keyhole and saw the lamp burning and the master in his chair. Evidence
  `molly_keyhole`. Sets `keyhole_clear`. Graves's notebook adds: if she could see through the
  keyhole, no key was in the lock at half past seven.
- `m_first_in` · the_morning · flag `keyhole_clear` → Mrs Treloar went in first, past the
  gentlemen, straight to the master. Sets `agnes_first_in`.
- `m_shawl` · grey_shawl · presented `grey_shawl` → that is Mrs Treloar's; Molly's is brown, her
  mother's. Sets `shawl_is_agnes`.
- `m_boots` · thomas · trust ≥ 55 → Mr Thomas's boots were outside his door this morning, wet
  through.

## 10. Evidence matrix

| Evidence | Where | Taking it | Shown to | Points to | Accusation slot |
|---|---|---|---|---|---|
| `brandy_glass` | study | | Penhallow: `poison_in_brandy` | the poison was in the brandy | means |
| `laudanum_vial` | study | | Penhallow: `vial_from_bag` | the doctor's spare vial | means |
| `letter_fragment` | study | | Croft: `cr_quarrel_true` | not a farewell but a threat to Croft | |
| `wax_drop` | study, after `examined_lock` | sets `someone_entered_at_night` | Agnes: pressure +10 | someone came in with a candle | |
| `vael_will` | study safe, after `safe_key_given` | sets `thomas_disinherited` | Thomas: trust +5 | Thomas gains nothing | |
| `muddy_boots` | guest corridor | | Thomas: `t_went_out` | Thomas went out at night | |
| `thomas_iou` | boathouse | | Thomas: trust +5 (he is caught; he gives up) | why Thomas ran | |
| `thomas_testimony_shawl` | Thomas's fact `t_figure` | | Agnes: pressure +20 | a woman at the study door at two | opportunity |
| `molly_keyhole` | Molly's fact `m_keyhole` | | Agnes: pressure +15 | the key was put in the lock later | opportunity |
| `chatelaine_key` | housekeeper's room | sets `duplicate_key` | Agnes: `a_key` | Agnes could open the study | opportunity |
| `grey_shawl` | housekeeper's room | | Agnes: `a_shawl`; Molly: `m_shawl` | the figure was Agnes | |
| `memorial_card` | housekeeper's room, casket | sets `agnes_motive` | Agnes: `a_william`; Croft: `cr_wheal_grace` | why Agnes killed | motive |
| `apothecary_log` | doctor's room | sets `missing_vial` | Penhallow: `p_missing` | a vial was taken from his bag | means |
| `paste_necklace` | boudoir | | Constance: `c_jewels` | Constance needed money | |
| `blackmail_letters` | boudoir | | Constance: `c_blackmail`; Croft: `cr_blackmail` | the blackmail; clears Constance | |
| `croft_reports_1879` | Croft's facts | sets `wheal_grace_truth` | Agnes: pressure +20 | Wheal Grace was no accident | |

Every piece of evidence has at least one route that needs no luck, so the fuzzer can reach it:
the memorial card through Penhallow's trust or Croft's reports, the reports through pressure or the
deal, the testimonies through trust or a flag.

## 11. The accusation and the endings

The player names a suspect (`agnes`, `constance`, `thomas`, `croft`, `penhallow`, `molly`) and
fills motive, means and opportunity, or names suicide with no slots. Endings are checked in order.

**A full case against Agnes:** accused `agnes`; motive `memorial_card`; means `apothecary_log`,
`brandy_glass` or `laudanum_vial`; opportunity `chatelaine_key`, `thomas_testimony_shawl` or
`molly_keyhole`.

| # | Ending | Condition | What happens |
|---|---|---|---|
| 1 | `exposure` | a full case against Agnes and flag `croft_deal_accepted` | Agnes confesses. Croft's reports appear in the *Western Morning News*; the widows of Wheal Grace sue the estate. Harrow & Sons pays Lady Vael, whose letters never come out. Graves kept a blackmailer's secret to bring a dead man's crime to light |
| 2 | `justice` | a full case against Agnes | Agnes confesses: she heard him say the men knew the risks. She is taken to Bodmin to await the assizes. Harrow & Sons pays the widow twenty thousand pounds. Wheal Grace stays buried |
| 3 | `mercy` | accused suicide, flags `agnes_motive` and `duplicate_key` | Graves writes "suicide" knowing it is false. The company pays nothing, Lady Vael is ruined, Agnes goes on keeping house. Harrow reads the report twice and says nothing |
| 4 | `wrong_man` | accused `constance`, `thomas`, `croft`, `penhallow` or `molly` | The constable takes the person Graves named. The epilogue shows Agnes alone in the kitchen, folding a grey shawl |
| 5 | `storm_passes` | always (time ran out, a weak case against Agnes, or suicide without knowing the truth) | The constable arrives with the evening tide and accepts the doctor's word: suicide. The company pays nothing. Graves leaves Greyhallow knowing he has missed something |

## 12. Golden paths

Kept in `playthroughs/<ending>.yaml` since 11 December, all on seed 0; `validate-case` replays
them and needs one for every ending. The sketches below were the plan; the files differ where the
numbers made a shorter route: the memorial card shows once Agnes trusts Graves (55 + one
persuasion = 61), so justice and mercy go through her and not through Penhallow, who cannot reach
60 trust in one conversation (45 + 6 + 3 + 1). Thomas needs two persuasions to reach 40.

- **justice:** study: examine `door_lock`, take `brandy_glass`, `laudanum_vial`; corridor: take
  `muddy_boots`; Molly: ask `the_morning` (→ `molly_keyhole` through `examined_lock`); Thomas:
  present `muddy_boots`, persuade, ask `the_night` (→ `thomas_testimony_shawl`); Penhallow: persuade
  ×2, ask `wheal_grace` (→ `knows_william`); housekeeper's room: take `chatelaine_key`,
  `memorial_card`; accuse Agnes with `memorial_card` / `brandy_glass` / `chatelaine_key`.
- **exposure:** as justice, plus boudoir: take `blackmail_letters`; Croft: present
  `letter_fragment`, ask `wheal_grace`, present `blackmail_letters`, accept `croft_silence`.
- **mercy:** housekeeper's room: take `chatelaine_key`, `memorial_card` (after Penhallow); accuse
  suicide.
- **wrong_man:** accuse Thomas with any three items.
- **storm_passes:** wait until the clock runs out (or accuse suicide at once).

## 13. Secrets that must never appear in `lore/`

The list is `lore_secrets` in `case.yaml`: `validate-case` rejects any lore file that contains one
of these phrases, ignoring case and line breaks. A phrase that turns out to be ordinary in another
sense gets narrowed, as `reports` became `Croft's reports`.
