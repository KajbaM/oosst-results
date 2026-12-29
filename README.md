# Results for the OOSST comparisons

This folder holds results of international shooting competitions in one small file, `comparisons.json`.
OOSST can import the file and compare a training session with these results on the share image.

## Content

- Records: the present world and Olympic records of the qualification with 60 shots.
- More than 670 lists of more than 80 competitions since 2016, with more than 37 000 scores.
- Competitions: Olympic Games, World Championships, World Cups, World Cup Finals, European Championships and Junior World Championships.
- Disciplines: 10 m air pistol and air rifle, 25 m pistol, rapid fire pistol, standard pistol and centre fire pistol, 50 m pistol, 50 m rifle prone and 3 positions.

The file holds no names of athletes and no PDF files.

## Limits

- A list holds only the athletes with a complete score. An athlete who did not start, did not finish or was disqualified is not in the list.
- A score is in the list only when its series add up to the total on the page.
- An event with a relay system can have a qualification for each relay. The file then holds all athletes of the page in one list.
- The file holds no national records and no results of single athletes over time.

## Import into OOSST

1. Open a session in History and select **Share image**.
2. Click **Import results** and select `comparisons.json`.
3. Select a result in the **Comparison** list.

OOSST needs no internet connection for the import.

## Format

The format is `oosst.comparisons.v1`. Each result is on one line.

| Field | Content |
|---|---|
| `id` | A fixed name of the result. A new file replaces a result with the same `id`. |
| `kind` | `record` (one score) or `field` (all scores of a list) |
| `discipline_id`, `target_id` | The discipline and the target in OOSST |
| `name`, `year` | The text on the image |
| `shots` | The number of shots of one score |
| `scoring` | `integer` or `decimal` |
| `scores_tenths` | The scores in tenths of a ring, the best first |
| `source` | The page with the original list |

## Updates

A GitHub workflow looks for new results each Monday and commits them to `comparisons.json`.
It reads only new competitions and competitions that ended less than 60 days ago. Older results stay as they are.
To do the same on your computer, use an empty folder `work`:

```
python3 -I tools/collect.py work update comparisons.json
python3 -I tools/check.py comparisons.json
```

## Make the file again

```
python3 -I tools/collect.py work 2016 2026 comparisons.json
```

The script needs Python 3.9 or newer and no packages. It sends one request each second.
It keeps the pages in the folder `work`. Delete this folder before a run that must find new results.
The pages in `work` contain names of athletes. Do not commit them.

## Source

The scores come from the public result pages of the ISSF (<https://www.issf-sports.org>). Each result has the address of its page.
This project is not connected to the ISSF.
