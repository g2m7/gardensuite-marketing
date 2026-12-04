# Fresh Site Review — gardensuite.in

- **Date:** 2026-12-03
- **URL:** `https://gardensuite.in/`
- **Scope:** Live homepage (desktop `1440×900`, tablet `~796px`, mobile `390×844`) + 10 subpages (`/products/attendance`, `/products/payroll`, `/products/factory`, `/products/stores`, `/products/mis`, `/guides`, `/tea-estate-glossary`, `/tea-garden-software-assam`, `/privacy`, `/terms`)

## Verdict

A solid, above-average niche B2B site — well ahead of typical Indian industrial/ERP sites in clarity and structure — held back by a broken nav anchor, cramped display typography, an unnecessary splash loader, and avoidable credibility/conversion gaps.

## What Works Well

- **Clear, domain-specific positioning:** Above-the-fold copy immediately states what it is and what pain it solves (*"Run your tea garden. Not your paperwork."* — proxy attendance, stolen leaf weights, hazira/PF/ESI payroll, offline-first).
- **Grounded product visuals:** Shows real tea-estate UI (*Chapar Tea Estate* dashboard, mobile face-capture with a tea worker, plantation backdrops) instead of generic SaaS illustrations.
- **Technical hygiene:** Clean HTTPS `200`, `0` console errors, `0` failed network requests across homepage and all 10 tested subpages, `0` broken images, descriptive `alt` text on product screenshots, clean heading hierarchy (`1` H1, `8` H2, `32` H3).
- **Mobile basics:** `0` horizontal overflow at `390×844`, stacked full-width CTAs, clean mobile drawer with `44px+` touch targets.

## Issues & Friction

### 1. Functional & Layout Bugs
- **Broken `Features` nav link:** Clicking `Features` in the navbar navigates to `/#features`, which does not exist in the DOM (`0` matches) — the click does nothing.
- **Tablet-width clipping (`~796px`):** The `Products` dropdown clips off the left edge and the footer email clips off the right edge.
- **Unnecessary splash preloader & slow scroll reveals:** Full-screen dark splash (`GARDENSUITE / SARBANI ASSOCIATES`) delays first paint without clear benefit; scroll-triggered lazy mounting causes temporary blank white gaps when scrolling fast.

### 2. Visual & Typographic Polish
- **Cramped display headline tracking:** Aggressive negative `letter-spacing` crowds words together across headings (`Run your tea garden.`, `Paper way vs GardenSuite`, `linked to leaf weight.`), especially on mobile.
- **Hero mockup framing:** On desktop (`1440×900`), the browser mockup cuts off right above the actual KPI cards, showing mostly an empty toolbar above the fold; on mobile, the preview fades heavily into a mist overlay.
- **Low contrast in dark Contact panel:** Muted grey body copy on the near-black left panel is dim and harder to scan.
- **Awkward footer elements:** Giant vertically cropped `"sarbaa"` watermark is unexplained on the page and reads like a truncated `"Sarbani"` to first-time visitors. The *"Add as a preferred source on Google"* publisher badge feels out of place on a B2B ERP footer.

### 3. Credibility, Accessibility & Conversion Gaps
- **Free `@gmail.com` email:** `sarbaniassociates@gmail.com` undermines enterprise trust for a company claiming 25 years and 20+ estates, and links to `/#contact` instead of `mailto:`.
- **No verifiable proof & hidden pricing:** Estate privacy is explained, but there are no anonymized ROI metrics or mini case studies either. Starting price (*Rs. 10,000/yr*) is buried inside the last FAQ accordion instead of surfaced clearly.
- **Form accessibility & UX:** Contact inputs lack `<label>` associations, `id`/`name` attributes, and visible required markers (relying on disappearing placeholders). Bright green WhatsApp CTA visually competes with `Send Enquiry`.
- **Minor inconsistencies:** Homepage says *"Six connected modules"* while navbar and footer list 5 (*Plucking* shares `/products/attendance`); Contact section mixes *"24 hours"* (right) and *"1 working day"* (left); comparison grid uses `<div>`s instead of a semantic `<table>`.

## Scorecard

| Dimension | Rating | Notes |
| :--- | :---: | :--- |
| Copy & niche clarity | **8/10** | Speaks the tea-estate buyer's exact language. |
| Technical hygiene | **7.5/10** | Clean loads, alt text, and subpages; loses points for broken `#features`, tablet clipping, unlabeled inputs. |
| Visual polish & typography | **5.5/10** | Clean overall layout, dragged down by cramped headline tracking, splash screen, and footer quirks. |
| Trust & conversion | **5/10** | Gmail address, no concrete proof metrics, buried pricing. |

## Top Priority Fixes

1. Fix or remove the broken `#features` link in the navbar and fix `~796px` dropdown/footer clipping.
2. Loosen negative `letter-spacing` (or increase `word-spacing`) on display headings and remove the initial splash preloader.
3. Replace `sarbaniassociates@gmail.com` with a branded domain email (`mailto:`), add visible `<label>`s to the contact form, and surface starting pricing + anonymized estate outcomes outside the FAQ.
4. Remove the Google publisher badge and clarify or replace the cropped `"sarbaa"` footer watermark.

## Not Checked

- Live form submission, throttled-mobile Lighthouse/CWV profiling, and line-by-line review of every guide/regional subpage.
