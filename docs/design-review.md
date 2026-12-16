# Canonical sticker design review

Apply this review before presenting a new design or revision. Review the rendered PDF at its intended physical size, then enlarge it to diagnose defects. Record the result beside the SVG in `review.md`. A successful build establishes page geometry only.

## 1. Define the task and usable surface

- State what a person must recognize first, where the sticker will go, the likely viewing angle and the intended reading distance. For a plug, someone tracing a cord should identify the connected device at a glance.
- Record the trim size, orientation, stock, printable area and allowance for feed or cutting variation. Mark unknowns explicitly. Keep essential marks inside the safe area. Check curved surfaces, seams and occlusion on the object.
- Preserve requested wording and case. Never end a sticker title or standalone label with punctuation. Check the rendered words character by character, including outlined lettering.
- Identify the dominant group before adding anything else. For a name label, the name is the composition. Remove ornaments, frames and repeated information that compete with it.

## 2. Check the composition as a whole

| Principle | Required visual test | Revise when |
| --- | --- | --- |
| Figure and ground | Squint at the proof and check that the main silhouette separates clearly from the stock. Inspect the white openings in letters such as a and e. | Counters fill, adjacent strokes fuse, or a dark background becomes the first thing seen. |
| Proximity | Compare gaps within a word, between words, between lines and between independent groups. Read each intended group aloud in order. | A word splits, two words merge, or a detail appears closer to the wrong group. |
| Similarity | Give elements with the same role consistent weight, shape, spacing and contrast. Compare repeated glyphs side by side. | A change of style suggests emphasis or a category that the message does not need. |
| Good continuation | Follow the reading path from the expected viewing angle. Check baselines, edges, curves and line breaks. | A jump in alignment, a stray tangent or an awkward wrap interrupts reading. |
| Closure and common region | Temporarily remove borders, panels and separators. Check whether spacing alone keeps the intended group intact. | A box consumes useful space, a partial frame looks clipped or an opening makes one character resemble another. |
| Balance and hierarchy | Look at the full outline and then blur your focus. Compare apparent weight on opposite sides, allowing for ascenders, rounded ends and asymmetric shapes. | The eye lands on a secondary element first or a mathematically centered group looks displaced. |
| Simplicity | Hide each optional element in turn. Retain it only if it improves recognition, meaning or operation. | Removing it makes the message easier to identify. |

## 3. Account for the space

1. Measure the visible bounds of the main content on a raster of the final PDF. Exclude backgrounds, borders and registration marks. Record left, right, top and bottom clearances in mm. Measure the visible marks, since a text box can contain substantial invisible padding.
2. Divide the group's width and height by the corresponding usable dimensions. Report each axis separately. If printer margins are unknown, use the whole page as a provisional reference and say so. Bounding-box coverage includes white space inside the group.
3. For a short standalone name, aim initially for at least **85% of usable width and 65% of usable height**. These are review targets. If either falls short, compare a different line break, type width or orientation and document why the chosen layout reads better. Never sacrifice safe margins or legibility to meet a number.
4. Inspect internal space as well. A tall initial or a decorative rule can inflate the measured bounds while leaving most letters small. Compare x-height, open counters, stroke thickness and the gaps between letters. Use a condensed face or draw lettering for the format if a conventional line leaves broad empty bands.
5. Compare revisions on the same physical canvas at the same magnification. Explain which empty space protects the cut, separates groups or aids recognition. Rework unexplained dead space.

## 4. Decide and record

- Check the full-size proof and a small monochrome preview. Verify that the reading order, word gaps and letter openings survive. Compare the previous version where available.
- Record the intended reading, dimensions and assumptions, measured bounds, visual findings, changes and unresolved risks. State whether to revise or proceed to a test print. A failed check needs a correction or a specific documented tradeoff.
- On a physical test, check scale, clipping, ink spread, alignment and recognition at the actual viewing distance. Mark these checks pending until tested. Keep notes with that version and make corrections in the next one.
