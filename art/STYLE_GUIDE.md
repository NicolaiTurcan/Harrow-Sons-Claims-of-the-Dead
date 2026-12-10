# Art style guide

One look for the whole series: 1890s British illustration, not a photograph. A strong style keeps
assets consistent and hides generation artefacts.

## Style
- Realistic Victorian oil painting in the manner of late 19th-century British genre painting:
  detailed brushwork, rich dark colours, dramatic light and shadow.
- Cold grey daylight against warm oil-lamp and candle light.
- Victorian, rational, grim: no magic, no fantasy, nothing from after the 1890s. Country houses of
  the period are lit by oil lamps and candles.
- **No text anywhere in images**, including artist signatures and monograms in the corners.
  Letters, labels and telegrams are rendered by the UI on top.

**Style prefix** (start of every prompt):

> Realistic Victorian oil painting, academic realism like late 19th-century British genre painting, detailed brushwork, dramatic chiaroscuro, cold grey daylight against warm oil-lamp glow, 1890s England, moody, atmospheric, the painting fills the whole frame edge to edge, no text, no lettering, no signature, no monogram, no watermark

## Writing prompts
- Z-Image Turbo and FLUX.2 [klein] have no negative prompt. Naming an unwanted object ("no light
  switches") tends to put it in the picture. Describe only what should be there ("lit only by an
  oil lamp on the desk and grey daylight from the window").
- Anchor the place: an interior room says what lies behind its doors and windows ("the door opens
  into a dim panelled corridor of the house"), otherwise the model may open it onto the outdoors.
- A dead or sleeping person: say what the hands do ("hands lie still on the desk, away from the
  pen"); otherwise the model often draws them writing or reading.
- Generated candidates are checked for anachronisms first: electric switches and sockets,
  telephones, electric lamps, modern furniture.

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
- **Scenes:** clickable objects are painted into the scene, never pasted in afterwards; the UI
  highlights them with a hotspot polygon. Every clickable object must be clearly visible, not cut off, not hidden behind
  something else, and not too small to click (at least ~3 % of the image width).
- **Portraits:** same framing, head height and light direction for every character, so they sit
  in the dialogue panel the same way. Emotion variants change the face only.
- **Evidence:** one object, centred, plain background, readable as a small icon.

## Characters

| Id | Who | Look |
|---|---|---|
| `graves` | Mr. Nathaniel Graves, 37, insurance investigator, former Scotland Yard detective sergeant | tall and lean, dark hair greying early at the temples, neat moustache, tired attentive eyes, dark overcoat, bowler hat, burn scar on the back of his left hand |

Add each NPC here (age, build, hair, clothing, one distinctive detail) before generating their portrait.
