# KP four-level significators

Open **Charts and periods → KP system → Significators** after calculating or reopening a chart. Compare house 10 with page 44 of the Saswad reference. Venus occupies the house and Mercury is in Venus’s star. The Sun owns the cusp and Venus, Saturn and Ketu are in the Sun’s star. The **All planets** column gives the five distinct names in the reference. Mercury’s **All houses** entry in the next table is 7, 8, 9, 10, 11, 12.

## How to read the four levels

| Level | For a house | For a planet |
| --- | --- | --- |
| 1 | Grahas whose star lord occupies the house | House occupied by the graha’s star lord |
| 2 | Grahas physically in the house | House occupied by the graha |
| 3 | Grahas whose star lord owns the cusp | Houses with cusps owned by the star lord |
| 4 | Owner of the sign on the cusp | Houses with cusps owned by the graha |

The versioned method `kp-four-level.v1` takes the unrounded KP New positions of the seven classical planets, Rahu and Ketu. A Placidus house starts at its numbered cusp and ends just before the next cusp in zodiac order, including across 0° Aries. A sign may contain two cusps or none. Each cusp has the classical sign ruler. The two nodes occupy houses and can be star lords. The self-significator marker follows master prompt §15.3. It applies when a graha is in its own star and none of the other eight has that graha as its star lord. [AstroSage’s four levels](https://kpastrology.astrosage.com/kp-learning-home/tutorial/chapter-2-fundamental-principles)

## Rahu and Ketu representatives

The supplementary table identifies each classical planet represented by a node and gives the planet’s occupied house and owned cusps. A conjunction includes the shorter ecliptic separation up to 3°20′. Count aspects from the planet’s KP sign to the node’s KP sign. All seven aspect the seventh sign. Mars adds the fourth and eighth, Jupiter the fifth and ninth, and Saturn the third and tenth. The node’s star lord and sign lord also qualify when they are classical planets. The table records every qualifying reason for each pair. These links support inspection alongside the direct table. [Published node convention and examples](https://astroreads.in/blog/kp-significators-four-levels/)

## Verification and scope

| Reference | Comparison |
| --- | --- |
| Saswad, supplied AstroSage report, page 44 | From the recorded birth and the pinned Swiss DE441 files, the 12 combined house rows and nine combined planet rows agree with the printed lists. The page publishes the combined lists. [Birth settings and cusp review](ASTROSAGE_COMPATIBILITY.md#astrologer-cusp-review) |
| Public KP New sample, pages 1–3 | Starting at its printed planetary and cusp degrees, the nine-graha subset matches all 36 planet levels and 48 house levels, including empty cells and repeated cusp owners. The sample omits the birth details needed for a replay from time and place. [Published tables](https://astro.manishverma.site/wp-content/uploads/sites/2/2023/07/Sample_KP_Calculations.pdf#page=3) |
| Published Pune and Lucknow examples | The six and five node-to-planet links respectively reproduce the examples’ listed reasons. The fixture records the city coordinates and mean-node setting used for replay. [Fixture and source](../tests/fixtures/kp_node_examples.json) |

`POST /v1/chart/kp/significators` and the JSON download include the source KP positions, chart identifier, backend, node model and row-level paths to the chart. Missing audited inputs or an invalid cusp circuit yields an omission. The PDF carries the chart identifier and calculation settings. Career and life interpretations stay subject to their existing evidence review. Event timing for the three disputed cusp sub-sub lords still awaits the astrologer’s independent check.

The feature starts at the local cusp-validation checkpoint `eaf404f` on top of accepted `main` at `8e1a1d2`. To replay the worksheet checks, use the pinned Swiss files from the compatibility walkthrough and run `ASTAI_PRIVATE_REFERENCE=1 python -m pytest -q tests/test_kp_significators.py`.
