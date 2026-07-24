# Pilot Validation Report

Generated: 2026-07-08T09:52:08.571034+00:00
Families: squirtle
Total entries: 9

---
## Squirtle (9 entries)

- `squirtle` — Squirtle
- `squirtle_stamp_rally_expo_2025_starters_background` — Squirtle (Stamp Rally EXPO 2025 Starters Background)
- `squirtle_stamp_rally_tokyo_koto_background` — Squirtle (Stamp Rally Tokyo Koto Background)
- `squirtle_go_fest_2025_dark_skies_background` — Dynamax Squirtle (GO Fest 2025 Dark Skies Background)
- `squirtle_dynamax` — Dynamax Squirtle
- `squirtle_yamask` — Yamask Squirtle
- `squirtle_party_hat` — Party Hat Squirtle
- `squirtle_visor` — Visor Squirtle
- `squirtle_sunglasses` — Sunglasses Squirtle

---
## Shiny Availability

- shinyAvailable=true: 8 entries
- shinyAvailable=false: 1 entries
- shinyAvailable=null: 0 entries

### Entries where shinyAvailable = false

- `squirtle_dynamax` — Dynamax Squirtle

---
## Background Entries

Total entries with backgrounds: 3

- `squirtle_stamp_rally_expo_2025_starters_background` — Squirtle (Stamp Rally EXPO 2025 Starters Background)
- `squirtle_stamp_rally_tokyo_koto_background` — Squirtle (Stamp Rally Tokyo Koto Background)
- `squirtle_go_fest_2025_dark_skies_background` — Dynamax Squirtle (GO Fest 2025 Dark Skies Background)

---
## Costume + Background Combinations

Total: 0


---
## Battle Forms

### Dynamax entries (2)

- `squirtle_go_fest_2025_dark_skies_background` — Dynamax Squirtle (GO Fest 2025 Dark Skies Background)
- `squirtle_dynamax` — Dynamax Squirtle

### Gigantamax entries (0)


---
## Data Quality Checks

- Cubone Cempasúchil Crown present: ✗ MISSING
- Baseball Shirt Pikachu NPB backgrounds: 0/11 found
  - MISSING: NPB Chiba Lotte Marines 2026
  - MISSING: NPB Chunichi Dragons 2026
  - MISSING: NPB Hanshin Tigers 2026
  - MISSING: NPB Hiroshima Carp 2026
  - MISSING: NPB Hokkaido Nippon Ham Fighters 2026
  - MISSING: NPB ORIX Buffaloes 2026
  - MISSING: NPB Rakuten Eagles 2026
  - MISSING: NPB Saitama Seibu Lions 2026
  - MISSING: NPB Softbank Hawks 2026
  - MISSING: NPB Yokohama DeNA BayStars 2026
  - MISSING: NPB Yomiuri Giants 2026
- Standard Pikachu Poké Lid Ehime: ✗ NOT FOUND
- Standard Pikachu Poké Lid Kagawa: ✗ NOT FOUND
- Standard Pikachu Poké Lid Kochi: ✗ NOT FOUND
- Standard Pikachu Poké Lid Okayama: ✗ NOT FOUND
- Standard Pikachu Poké Lid Shimane: ✗ NOT FOUND
- Standard Pikachu Poké Lid Tokushima: ✗ NOT FOUND

---
## Display Name Validation

- Duplicate display names found: 0
- Duplicate IDs found: 0
- Entries corrected by manual correction rules: 1
  - `squirtle_go_fest_2025_dark_skies_background` — Dynamax Squirtle (GO Fest 2025 Dark Skies Background) (Dark Skies correction: battleForm set to 'Dynamax')
- Entries whose display name changed because of correction rules: 1
  (same list as above — the only correction rule so far, GO Fest 2025 Dark Skies, changes battleForm, which changes the generated display name)
- Parsing warnings: 0
- Assumptions made:
  - Display name word order: the naming spec's numbered list ("1. Battle Form, 2. Regional Form, 3. Species, 4. Costume, 5. Background") would place Species before Costume if read as a literal concatenation order, which contradicts its own worked examples (e.g. "Santa Hat Pikachu", not "Pikachu Santa Hat"). This generator follows the worked examples: all modifiers (battle form, regional form, costume) are prefixed before the species name, and background is always a trailing "(X Background)" suffix. See naming.py for details.

---
## Warnings and Assumptions

- [squirtle] Applied Dark Skies correction: set battleForm='Dynamax' for background 'GO Fest 2025 Dark Skies'.
