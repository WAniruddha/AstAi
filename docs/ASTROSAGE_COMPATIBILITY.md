# AstroSage compatibility and benchmark policy

AstAi uses external astrology software as a **compatibility reference**, not as astronomical ground truth. The deterministic source of chart data remains the declared ephemeris and the frozen AstAi methodology.

## Saswad 2000 benchmark

The supplied AstroSage PDF gives 27 August 2000, 13:37:00 IST (08:07:00 UTC), Saswad, at **18°32′ N, 74°00′ E** on page 2. Use **18.5333333333, 74.0** in a decimal coordinate form. Page 3 is the traditional Lahiri chart. At these coordinates the Lahiri ascendant is within 24 arcseconds of the printed 231°01′23″. Typing 18.32 decimal increases the first cusp longitude by 319.88″ (5′19.88″). Geocentric planetary positions use the birth instant independently of this latitude.

Page 44 is the KP New reference. It prints 23°46′32″ and local sidereal time 11:26:27. The mean-node positions agree with the report. The native natal Lagna chart and its traditional positions use Lahiri. The KP worksheet uses the AstroSage standalone calculator's published date convention, apparent geocentric tropical longitudes, Placidus cusps, and unrounded Vimshottari subdivisions. New Swiss calculations include the identities of the planetary and lunar files in the audit and KP JSON when both files can be identified. Older saved charts retain their recorded astronomy when reopened. [Sources and vendor methods](EPHEMERIS_SOURCES.md)

### Measured agreement with page 44

| Field | Swiss file-backed calculation |
| --- | --- |
| Date-based KP New ayanamsa | 23°46′32″ to the printed precision |
| Planetary lord chains, Sun through Pluto including the nodes | 12/12 agree in all four columns |
| Cuspal lord chains | RASH, NAK and SUB agree on all 12. SS agrees on 10/12. |
| Cusps 3 and 9 | Printed 293°35′41″ and 113°35′41″, SS Jupiter. Computed 293°36′04″ and 113°36′04″, SS Saturn. |
| Longitude differences, AstAI minus printed | Cusps +8.8″ to +23.2″. Sun through Saturn −74.5″ to +49.3″. Nodes +2.2″. Outer planets −316.9″ to +268.2″. |
| Lord lookup at the 24 printed longitudes | All 96 printed sign, star, sub and sub-sub lords reproduced |

At these paired cusps the Jupiter-to-Saturn sub-sub boundary falls at 35′56.67″ within the displayed degree. Their independently calculated local sidereal time is 11:26:28.09. Supplying the printed 11:26:27 to Placidus as a diagnostic produces 293°35′47″ and 113°35′47″ and restores Jupiter on both. The production worksheet always derives sidereal time from the confirmed birth instant. The sensitivity test does not establish which algorithm generated the PDF.

Holding all settings fixed, switching between the pinned files and Moshier moves the non-node planetary longitudes by at most 1.42″ on this date. That accounts for only a small fraction of the observed differences in Mercury and the outer planets. AstroSage's PDF planetary ephemeris and exact cusp implementation remain unidentified. Event timing for the two disputed cusps remains unverified.

### Reproduce the reference sheet

The worksheet and the career and life report annexes embed Hind and use HarfBuzz to shape Devanagari birthplace names. [Hind font and license](https://github.com/google/fonts/tree/ae83d01507fdd7827fb654f3760c4906e3f0abe0/ofl/hind)

The fixture `tests/fixtures/astrosage_kp_saswad_2000.json` records the PDF hash, pages, inputs, all 24 printed rows and the two Swiss reference file identities. The evaluation produces a one-page AstAI worksheet and a two-page comparison. This private benchmark requires POSIX file ownership, directory-relative opens and exclusive creation. Run it from the repository on a POSIX system with the project installed on Python 3.11.

```bash
set -eu
mkdir -p .local/swiss-kp
base_url=https://raw.githubusercontent.com/aloistr/swisseph/255717a309b3f14d1c7610baa1810b1d74510437/ephe
curl --fail --location "$base_url/sepl_18.se1" -o .local/swiss-kp/sepl_18.se1
curl --fail --location "$base_url/semo_18.se1" -o .local/swiss-kp/semo_18.se1
sha256sum --check <<'HASHES'
9f057b316b1890a7f9340d0bf92db96edbab4939dbcc54762b62f6a70a059eb0  .local/swiss-kp/sepl_18.se1
1ca07bd67c24374d77226180c20a4f9996cba013697894810518e7eb582ca4f7  .local/swiss-kp/semo_18.se1
HASHES
export ASTAI_EPHE_PATH="$PWD/.local/swiss-kp"
ASTAI_PRIVATE_REFERENCE=1 python -m pytest -q tests/test_astrosage_saswad_2000.py tests/test_kp_positions.py tests/test_chart_snapshot.py
output=$(mktemp -d)
SE_EPHE_PATH="$ASTAI_EPHE_PATH" python evaluation/kp_reference.py "$output"
printf 'Private benchmark PDFs in %s\n' "$output"
```

The default test run imports the fictional Pune PDF. Setting `ASTAI_PRIVATE_REFERENCE=1` also exercises the original Saswad import and the page 44 comparison locally.

The comparison checks the `swiss` return flag and the names, DE441 releases and SHA-256 digests of both files actually opened. The recorded run used Swiss Ephemeris 2.10.03. Ordinary charts record their own backend and available file identities. Each benchmark run needs two unused filenames in an owner-private directory. Both PDFs are created with owner-only permissions. [Official data revision](https://github.com/aloistr/swisseph/tree/255717a309b3f14d1c7610baa1810b1d74510437/ephe)

## Mean versus True Rahu/Ketu

Mean and True nodes are different astronomical models. They are not display aliases.

For the Saswad date/time, Mean Rahu lies in late Gemini while True Rahu lies in early Cancer. Changing the node model therefore requires recalculation and can change sign, Nakshatra, house and divisional placements.

The Streamlit UI stores the last calculated chart. When a calculation-driving setting changes, it marks the existing result as stale and asks the user to **Recalculate Kundali**.

## What the AstroSage compatibility profile means

`astrosage_reference_compat_v1` is **not an AstroSage astronomy mode**.

It is a narrow D7/Saptamsa compatibility profile based on behavior observed in two public AstroSage Shodashavarga tables. It changes D7 amsa selection only.

It does not change:

- planetary astronomy
- Ascendant calculation
- D1
- D2
- D9
- D10
- other Vargas
- Rahu/Ketu model
- Panchanga
- Vimshottari

The product UI therefore calls this setting **AstroSage D7 published-table compatibility** instead of the broader label “AstroSage compatibility”.

## Why AstAi does not call AstroSage as its calculator

AstAi should remain reproducible and auditable without depending on a third-party web calculator. Vendor outputs are used as compatibility fixtures and discrepancy reports.

A future vendor-compatibility layer may reproduce additional AstroSage conventions, but each convention must be isolated, named and tested. AstAi will not silently distort Swiss/JPL-derived astronomy merely to make one vendor table match.
