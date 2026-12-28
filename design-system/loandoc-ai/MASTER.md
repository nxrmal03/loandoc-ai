# LoanDoc AI design system

Started from the UI/UX Pro Max plugin's results for a legal and lending document tool: its "Legal Services" palette (navy and gold), its "Financial Trust" type (IBM Plex) and its "Accessible & Ethical" style. The plugin lists purple AI gradients as something to avoid here, so the old purple look is gone.

## Idea

The app is a reading desk for loan papers, not a chat toy. A question is a heading, the answer is plain text under it, and the passages the answer came from sit in the margin beside it.

Two rules carry the look:

1. **Serif means "the document's own words".** Quoted passages use IBM Plex Serif (`.excerpt`). Everything the app or the AI says uses IBM Plex Sans.
2. **Highlighter yellow means "evidence".** `mark` appears only on source numbers and marked clauses. Never use it for buttons, warnings or decoration.

## Colour (tailwind.config.js)

| Token | Use |
|---|---|
| `page` / `white` / `sunk` | Page background / raised surfaces and inputs / sidebar, hover and quiet fills |
| `ink` / `muted` | Text / secondary text. There is no lighter text colour. |
| `line` / `line-strong` | Dividers / borders of inputs and controls (3:1 on white) |
| `brand`, `brand-dark`, `brand-tint` | Main action, links / hover, sign-in panel / drop target |
| `mark`, `mark-ink` | Evidence only / text on it |
| `danger`, `ok` and their `-tint` | Errors and deleting / success. Always with words or an icon too. |

No raw hex in components, except the logo. No gradients, glows or blurs.

## Type

16 px body and inputs, 14 px for controls and lists, 13 px (`text-[0.8125rem]`) for details, and nothing smaller. Headings are semibold and in sentence case. No uppercase labels.

## Shape and motion

- `rounded-md` on controls, `rounded-lg` on panels. Borders separate surfaces; no shadows except on the phone drawer.
- Controls are at least 44 px high on touch screens. Use `.btn-primary`, `.btn-secondary`, `.btn-danger`, `.btn-icon`, `.link` and `.field` from `index.css`.
- Colour changes take 150 ms and the drawer 200 ms. Reduced motion is handled in `index.css`.
- Icons come from `lucide-react`, 16 to 20 px, `aria-hidden` beside text.

## Behaviour to keep

- Every action has a loading state, a visible error next to it and keyboard access. Every input has a visible label, or a hidden one where the purpose is plain.
- Never show a status that was not checked.
- Sources are what the search returned for the whole answer. Do not suggest that a numbered source backs one particular sentence.
- Answers quote uploaded files, so never load images from them.
- Works from 320 px wide with no sideways scrolling.
