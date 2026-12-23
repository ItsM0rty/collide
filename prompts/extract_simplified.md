Extract key well data from these oil and gas filings.

Return only JSON, no code fence:
{"facts": [{"field": "...", "value": 0, "unit": "...", "doc": "...", "page": "...", "quote": "..."}]}

Fields: w2_tvd, survey_tvd, fracfocus_tvd, interval_top, interval_bottom, water_volume, sand_mass, w2_casing_shoe, w15_casing_shoe.

Use standard oilfield units (ft, bbl, lb). Quote the source line for each value and give its doc and page labels. Skip fields that are not present.
