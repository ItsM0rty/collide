# Well filing check

I built this to check whether public records about the same Texas well tell the same story. It pulls out the numbers each filing gives, puts them side by side, and links back to the exact page or record so you can see where they came from.

Moonshine was the one that jumped out. The water and sand figures in FracFocus work out to **about 40 pounds of sand for every gallon of water**. Most other Moonshine wells in the same group are around **one pound per gallon**. The ratio also comes out around one if you read the water figure as barrels. The water weight in the same filing still lines up w/ gallons, so I'd ask someone to confirm the unit before using that number.

On three Dark Helmet wells, the Texas filings and a survey agree on true vertical depth (TVD, around 8,220 ft), while FracFocus lists 9,213 ft for each. I also checked Silvertip, where the depth, water volume and casing checks all passed.

![Sand per gallon of water for 14 Moonshine wells. Three were around 40 pounds per gallon and the rest were around one.](docs/report-preview.png)

**Live report link pending GitHub Pages setup.** To open the full report locally, run the report command below and open `report.html`.

## Where the numbers came from

- **Moonshine 37 25 E 5WB.** FracFocus lists 639,528 gallons of water and 25.7 million lb of sand. Reading the same volume as barrels brings the ratio to 0.96 lb of sand per gallon. Three of the 14 Moonshine 37 25 wells are near 40 lb per gallon as filed. The other 11 are near one. The Texas W-2 and the regulator's staff notes agree on the fractured interval (9,517 to 22,084 ft, 12,567 ft total). The full length along the drilled path is 22,144 ft. [Texas W-2, pages 3–4](https://webapps.rrc.texas.gov/CMPL/viewPdfReportFormAction.do?method=cmplW2FormPdf&packetSummaryId=300631) · [FracFocus data and field definitions](https://fracfocus.org/data-download)
- **Dark Helmet A 1DN, B 2DN and C 3DN.** I compared the straight-down depth (true vertical depth, or TVD) in all three sources. The W-2 uses the `Total depth TVD` box, the survey uses `TVD` in its final row, and FracFocus uses `TVD` in `DisclosureList`. The W-2 and survey also list measured depth separately (the length along the drilled path). The rig floor is 26 ft above ground, too small to account for a gap of about 990 ft. Where 9,213 ft came from is still open. The report has the page references for each well.

## Run it

Use Python 3.13 from the project folder. You can replay the saved answers, build the report and run the tests w/o installing packages or setting up an API key.

```bash
python -m wellcheck replay
python -m wellcheck report
python -m unittest discover -s tests
```

`python -m wellcheck record` asks the model again through the Claude Code CLI.

## How I checked it

1. The model pulls out each value, its unit, the page and the exact quote from the filing.
2. The verifier checks that the quote appears on the cited page. It drops facts it can't verify.
3. The checker compares the remaining numbers w/ simple rules and arithmetic. If a needed fact is missing, it marks that check `not_run` so you can see what still needs checking.
4. Evalgate compares the output w/ the expected result for each well. Replay checks the prompt and input hashes before it uses the saved answers. [Evalgate](https://github.com/ItsM0rty/evalgate)

One early run flagged a casing problem on Silvertip. The quote was on the right page, but the model had picked the cement depth from the wrong column. The expected result caught it. I put the headers back in the saved excerpt and made the prompt clearer about which field to read. The prompt was tuned on these same five wells, so the results describe this demo.

### See the shorter prompt miss Moonshine

I also tried a shorter prompt that says “use standard oilfield units.” With that prompt, the model converted the volume before the checker saw the original number. The Moonshine flag disappeared. On the recorded answers, the main prompt matched the expected result for all five wells in Evalgate. The shorter one matched two.

```bash
python -m wellcheck replay --prompt prompts/extract_simplified.md --recording evals/recorded_simplified.jsonl
evalgate run evals/suite.yaml
```

## Data

The examples come from the Texas Railroad Commission's well filings and the FracFocus download. I kept only the technical lines, crops of the cited rows, source links and file hashes in `fixtures/`. `scripts/fetch_fixtures.py` rebuilds them. The ranges in `wellcheck/checks.py` flag numbers for a closer look. An engineering review would decide what explains each difference.
