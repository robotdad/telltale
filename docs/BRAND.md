# Telltale identity

The project, app and new reports use **Telltale**. Description: *Tools for studying
human and AI writing.* Selected 7 December 2026: paragraph mark, concept 2, with all
four lines aligned on the left and an orange segment in the third line.

Canonical editable artwork lives in assets/brand/telltale/: horizontal wordmark,
standalone mark and monochrome mark. These are SVG shapes and editable text, with
no embedded raster. The wordmark uses Arial bold with Helvetica/sans-serif fallback;
no font binary is bundled. Preview sketches are not final assets and stay private.

| Token | Color |
| --- | --- |
| Mark and wordmark | #111D30 |
| Accent segment | #F45C37 |
| Warm page background | #FFF9F0 |

The app serves exact copies of the horizontal wordmark as /telltale.svg and the
mark as /favicon.svg. Keep source/serving copies synchronized. Preserve the left
edge at x=0 for rows 1, 2, 3 and 4; the orange segment follows row 3 on the right.
The app's detector highlight color is separate from this brand accent.

Use Telltale in page titles, headings, current docs, clean report templates,
download filenames and application labels. Keep prose-detector/prose_detector
package, CLI, repository/service paths, API schema and frozen model/run/collection
identifiers unchanged for compatibility. Downloads retain format prose-analysis-v1
and add application:Telltale. Historical evidence and result files keep their
original titles and hashes; new clean reports use the current name.

The model card bundles a small PNG wordmark for Markdown compatibility and the
editable SVG master. Personal deployment/gateway branding is operator configuration
and is not part of a public model or source artifact.
