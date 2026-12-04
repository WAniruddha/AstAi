# Vimshottari Methodology

## Frozen v0.5 method

AstAi uses `vimshottari_120_v1`.

The lord sequence is:

`Ketu → Venus → Sun → Moon → Mars → Rahu → Jupiter → Saturn → Mercury`

with year weights:

`7, 20, 6, 10, 7, 18, 16, 19, 17`

for a total 120-year cycle.

## Birth balance

The Moon's exact position inside its Nakshatra determines the elapsed and remaining fraction of the birth Mahadasha.

For the traditional displayed balance:

- 1 dasha year = 360 days
- 1 dasha month = 30 days

This is used only for the displayed Y/M/D balance.

## Calendar timeline convention

Actual datetime boundaries use the explicit input:

`dasha_year_days`

Default: `365.25`.

This convention is stored in the response and audit metadata so calendar-date differences between software packages are not hidden.

## Nested periods

Each child period duration is:

`parent duration × child lord years / 120`

and each child sequence starts from the parent lord.

v0.5 outputs:

- full Mahadasha timeline
- full Antardasha timeline
- full Pratyantardasha timeline
- the exact birth-time path through:
  - Mahadasha
  - Antardasha
  - Pratyantardasha
  - Sookshma
  - Prana

Parent intervals are forced to close exactly at the final child boundary to prevent accumulated floating-point drift.

## Coverage

The generated timeline covers at least 120 dasha years after birth. If birth occurs partway through the first Mahadasha, the sequence repeats the starting lord as needed to preserve that post-birth coverage.

## Validation

Tests assert:

- child periods are contiguous and non-overlapping
- first child starts at the parent start
- last child ends exactly at the parent end
- partial-at-birth periods preserve their theoretical start
- the five-level birth path is internally consistent
- the post-birth coverage is at least the configured 120-year cycle

External vendor date compatibility for PD/SD/Prana is not yet claimed; it will require fixtures that state the vendor's calendar-year convention.

### Worked five-level reference

The F7 reference uses the repository's *Kundali Master Prompt V3.1* §§13.1, 13.3 and K2. The fictional instant is 2000-01-01 00:00 UTC, with an assigned sidereal Moon longitude of 5° in Ashwini. This isolates period arithmetic from astronomy. Use the proleptic Gregorian calendar, 86,400 seconds per day and exactly 365.25 days per year.

The elapsed fraction of Ashwini is 5 ÷ (40/3) = 3/8. Ketu's seven-year interval therefore starts 3/8 × 7 × 365.25 days before the instant. At each subsequent level, take the parent's entire theoretical duration. Add the fraction of the 120 weights preceding the selected lord for the start, then include its own weight for the exclusive end. The following cumulative weights were calculated independently of the engine, carrying exact fractions of a day until the final conversion to UTC.

| Selected interval | Preceding weights | Selected weight | UTC end |
|---|---:|---:|---|
| Ketu → Mars | 7 + 20 + 6 + 10 = 43 | 7 | 2000-04-16 12:45:00 |
| Mars → Jupiter | 7 + 18 = 25 | 16 | 2000-01-09 08:16:43.500 |
| Jupiter → Venus | 16 + 19 + 17 + 7 = 59 | 20 | 2000-01-02 13:12:53.700 |
| Venus → Jupiter | 20 + 6 + 10 + 7 + 18 = 61 | 16 | 2000-01-01 08:42:42.800 |

The regression checks the five lords and all ten exact timestamps at Python datetime precision (one microsecond). It also checks the clipped start and theoretical start of the first published MD, AD and PD. [Reference test](../tests/test_v05_core.py)
