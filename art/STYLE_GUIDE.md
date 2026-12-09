# Art style guide

One look for the whole series: 1890s British illustration, not a photograph. A strong style keeps
assets consistent and hides generation artefacts.

## Style
- Ink-wash and watercolour illustration with fine engraving-like line work.
- Muted sepia, umber and slate palette; warm oil-lamp and candle light against cold grey daylight.
- Victorian, rational, grim: no magic, no fantasy, no modern objects (no electric bulbs in rooms
  that lack them, no zips, no wristwatches, no plastic).
- **No text anywhere in images.** Letters, labels and telegrams are rendered by the UI on top.

**Style prefix** (start of every prompt):

> Victorian illustration, ink wash and watercolor, fine engraved line work, muted sepia and slate palette, warm lamplight, 1890s England, detailed, atmospheric, no text, no lettering

## Assets

| Asset | Size | Model | Final path |
|---|---|---|---|
| Scene | 1920×1088, landscape | Z-Image Turbo | `cases/<case>/assets/scenes/<scene_id>.png` |
| Portrait | 832×1216, bust, 3/4 view, plain dark backdrop | FLUX.2 [klein] 4B | `cases/<case>/assets/portraits/<npc_id>/<emotion>.png` |
| Evidence icon | 768×768, object on aged paper | Z-Image Turbo | `cases/<case>/assets/evidence/<evidence_id>.png` |
| Case cover | 1216×832 | Z-Image Turbo | `cases/<case>/assets/cover.png` |
| Ending | 1920×1088 | Z-Image Turbo | `cases/<case>/assets/endings/<ending_id>.png` |
| UI texture (paper, frames, menu) | as needed | Z-Image Turbo | `assets/ui/` |

Emotions per NPC: `neutral`, `nervous`, `angry`, `sad`.

## Rules per asset type
- **Scenes:** every clickable object must be clearly visible, not cut off, not hidden behind
  something else, and not too small to click (at least ~3 % of the image width).
- **Portraits:** same framing, head height and light direction for every character, so they sit
  in the dialogue panel the same way. Emotion variants change the face only.
- **Evidence:** one object, centred, plain background, readable as a small icon.

## Characters

| Id | Who | Look |
|---|---|---|
| `graves` | Mr. Nathaniel Graves, 37, insurance investigator, former Scotland Yard detective sergeant | tall and lean, dark hair greying early at the temples, neat moustache, tired attentive eyes, dark overcoat, bowler hat, burn scar on the back of his left hand |

Add each NPC here (age, build, hair, clothing, one distinctive detail) before generating their portrait.
