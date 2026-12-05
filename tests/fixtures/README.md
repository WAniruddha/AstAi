# Golden reference fixtures

This directory is reserved for independently verified chart fixtures.

Preferred sources:

1. Raw exports from trusted astrology software using explicitly documented settings.
2. Trusted generated chart PDFs whose displayed values can be transcribed with provenance.
3. Independently calculated astronomical reference values.

Each fixture should record:

- source/software and version if known
- birth input exactly as entered
- timezone/DST convention
- ayanamsa
- node model
- house methodology
- expected planetary longitudes
- expected Ascendant/cusps
- expected Nakshatra/Pada
- tolerance used for numerical comparison
- notes about any methodology-dependent values

Do not add guessed expected values merely to make a test pass.

Future fixture groups should separately cover astronomy, D1/house frameworks, Vargas, Vimshottari, KP cusps/subdivisions, Jaimini and other deterministic modules.

`fictional_pune_f6.json.gz` is a saved-format compatibility fixture from F6 commit `cc34d4ad3dbfa83a4703c8a87955034d2c06114a`. It contains the owned snapshot and the career and life report bodies exported from F6’s private store for the fictional Pilot PDF replay in the private pilot walkthrough. The calculation used Moshier and city-reference coordinates. Its original IDs, times, readings and omissions are the oracle for reopening that revision.
