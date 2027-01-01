---
name: gridtrace-charts
description: Gridtrace design for every chart that shows Gridtrace data. Load before drawing any chart in the chat: bars, line, ranking, key figures, radar chart, heatmap, scatter plot, area chart, histogram, waterfall, treemap, Sankey diagram or timeline.
---

# Charts in the Gridtrace Design

## Which Way to Draw

1. **Draw every chart yourself, directly in the chat,** with the visual tool of the app and the rules below. Draw the form the user names. If the user names none:
   - over time: a line, up to 24 values bars;
   - a ranking or comparison of names: horizontal bars, largest first, the value at the end of the bar;
   - one to four key figures of one plant or park: the numbers side by side, label above, 20px;
   - two measures per plant: a scatter plot; day by hour: a heatmap.
2. **The app only has a built-in chart with a fixed look** (possible in phone apps): use it with the same title, unit and number of digits, and set the series colours below where it accepts colours. If it lacks the requested form, use the closest one and say so in one sentence.
3. **The app cannot draw at all** (for example a terminal): give the values as a short table.

Decide this before you retrieve data, and retrieve only the resolution that form can show, for example daily instead of hourly prices for bars. Do not work out hundreds of values by hand.

Keep the drawing small so that it appears quickly: plain HTML or one static SVG, no chart library, no animation.

Do not build a file, a web page or an artifact unless the user asks for one. Use only values from tool results or calculated from them.

If the requested form would hide the values (for example a radar chart whose axes differ by a factor of 100), still draw it, scale each axis to its own maximum, print the real values at the axes and say so in the subtitle.

## Card

- One card: background `#ffffff`, border `1px solid #e1e4ea`, radius 12px, padding 18px 20px. No shadow, no gradient, no second frame around the chart.
- Header: title on the left, logo on the right, both on one line. Subtitle below the title. Then the chart. Legend below the chart, only with two or more series.
- Title: what is shown, as a noun phrase, up to 70 characters. Subtitle: place, period, date of the data.
- Nothing else in the card: no explanations, no conclusions, no icons, no emoji. The interpretation belongs in the text of the answer, in one to three sentences.
- Width 100 %, legible from 340px: every label keeps its size there. Text never overlaps; leave out every second label instead of rotating labels, for twelve months already below 400px.

## Type

- Title: `"Space Grotesk", system-ui, sans-serif`, 600, 17px. Labels and subtitle: `Inter, system-ui, sans-serif`, 12 to 13px. Every number and axis label: `"JetBrains Mono", ui-monospace, Menlo, monospace`, 11px; key figures 20px, 600.
- Sentence case. No capitals for emphasis.

## Colours

| Use | Light | Dark |
|---|---|---|
| Card | `#ffffff` | `#111318` |
| Text | `#15171e` | `#f1f3f8` |
| Labels, axes | `#6b7280` | `#8e96a8` |
| Border | `#e1e4ea` | `#292f3d` |
| Grid lines | `#eef0f4` | `#222735` |
| 1st series, highlight | `#0000ff` | `#5472ff` |
| 2nd series | `#15171e` | `#f1f3f8` |
| 3rd series | `#9aa2ee` | `#9aa2ee` |
| 4th series | `#b4bac5` | `#687185` |

Every chart needs both columns: define the colours as CSS variables with the light values and override them with the dark values in `@media (prefers-color-scheme: dark)`. Never write a colour directly into a mark or a text.

- **One series:** blue only. Never one colour per bar or point.
- **Technologies as series:** solar `#ffc53d`, wind onshore `#2ec4ff`, wind offshore `#025a85` (dark `#0461d9`), biomass `#3dffa2`, storage `#7c5cff`, natural gas `#ff4d8d`, lignite `#950241` (dark `#db009a`), hard coal `#c87587` (dark `#b1442c`), hydro `#898f9c`, other `#505561` (dark `#606672`).
- **Heatmap, map, density:** one blue ramp from `#eef0f4` (lowest) to `#0000ff` (highest); dark from `#222735` to `#5472ff`. With values below zero: from `#ff4d8d` (lowest) over `#eef0f4` (exactly zero) to `#0000ff`. Show the scale with its lowest and highest value.
- Areas: the colour of the series at 12 % opacity with a 2px line. No other transparency.

## Marks

- Horizontal grid lines 1px, zero line 1px in the text colour, no vertical grid lines, no axis lines besides. Square corners on bars and cells, 1px gap between cells. Lines 2px without points. Points 7px, without outline.
- Axes start at zero for bars and areas. Unit once, above the axis, not at each value.
- Show the exact value on hover.

## Numbers

- German: `1.234,5 MWh`, `01.06.2026`. English: `1,234.5 MWh`, `1 Jun 2026`.
- A missing value is "–" or an empty cell, never 0.
- Modelled values are labelled "modellierte Schätzung" (German) or "model estimate" (English) next to the unit.

## Template

Start every chart from this template. Keep the style block unchanged and replace only title, labels and values. It is tested in light, dark and at 340px.

- `--v` and `--y` are percent of the top of the axis: value / axis maximum * 100. Round the axis maximum up to an even step.
- `many` on the labels below hides every second label on phones: use it from seven labels.
- The colours of technologies go into the `background` of the bars and the legend.

```html
<style>
.gt{--card:#fff;--text:#15171e;--label:#6b7280;--border:#e1e4ea;--grid:#eef0f4;--s1:#0000ff;--s2:#15171e;--s3:#9aa2ee;--s4:#b4bac5;box-sizing:border-box;width:100%;padding:18px 20px;border:1px solid var(--border);border-radius:12px;background:var(--card);color:var(--text);font:13px/1.4 Inter,system-ui,sans-serif}
@media (prefers-color-scheme:dark){.gt{--card:#111318;--text:#f1f3f8;--label:#8e96a8;--border:#292f3d;--grid:#222735;--s1:#5472ff;--s2:#f1f3f8;--s4:#687185}}
.gt header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
.gt h3{margin:0;font:600 17px/1.25 "Space Grotesk",system-ui,sans-serif}
.gt p{margin:4px 0 16px;font-size:12px;color:var(--label)}
.gt .n{font:11px/1 "JetBrains Mono",ui-monospace,Menlo,monospace;color:var(--label)}
.gt .plot{position:relative;height:200px;margin:12px 0 0 36px}
.gt .plot hr{position:absolute;left:0;right:0;bottom:calc(var(--y)*1%);margin:0;border:0;border-top:1px solid var(--grid)}
.gt .plot hr.zero{border-color:var(--text)}
.gt .plot .n{position:absolute;right:calc(100% + 8px);bottom:calc(var(--y)*1%);transform:translateY(50%)}
.gt .cols{position:absolute;inset:0;display:flex}
.gt .cols div{flex:1 1 0;margin:0 2px;min-width:0;height:100%;display:flex;align-items:flex-end;justify-content:center;gap:1px}
.gt .cols i{flex:0 1 18px;height:calc(var(--v)*1%)}
.gt .x{display:flex;margin:8px 0 0 36px}
.gt .x span{flex:1 1 0;min-width:0;display:flex;justify-content:center;white-space:nowrap}
.gt .legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:14px;font-size:12px;color:var(--label)}
.gt .legend span{display:flex;align-items:center;gap:6px}.gt .legend i{width:10px;height:10px}
.gt .x.dates{justify-content:space-between}.gt .x.dates span{flex:none}
.gt .rank{margin-top:12px}.gt .rank div{display:flex;align-items:center;gap:8px;margin:4px 0 12px}
.gt .rank i{height:18px;width:calc(var(--v)*.85%);background:var(--s1)}.gt .rank .n{color:var(--text)}
@media (max-width:420px){.gt .x.many span:nth-child(even){visibility:hidden}}
</style>
<div class="gt">
<header><div><h3>Title</h3></div><!-- logo, see below --></header>
<p>Place, period, date of the data</p>
<div class="n">EUR/MWh</div>
<div class="plot">
<hr class="zero" style="--y:0"><hr style="--y:50"><hr style="--y:100">
<span class="n" style="--y:0">0</span><span class="n" style="--y:50">50</span><span class="n" style="--y:100">100</span>
<div class="cols">
<div><i style="--v:62;background:var(--s1)" title="Jan 2026: 62,0"></i><i style="--v:80;background:var(--s2)" title="Jan 2026: 80,0"></i></div>
<div><i style="--v:45;background:var(--s1)" title="Feb 2026: 45,0"></i><i style="--v:71;background:var(--s2)" title="Feb 2026: 71,0"></i></div>
</div></div>
<div class="x n many"><span>Jan</span><span>Feb</span></div>
<div class="legend"><span><i style="background:var(--s1)"></i>First series</span><span><i style="background:var(--s2)"></i>Second series</span></div>
</div>
```

**Ranking:** replace everything from `plot` to `legend` with this; `--v` is percent of the largest value.

```html
<div class="rank">
<span>Name of the plant</span><div><i style="--v:100"></i><span class="n">66,0</span></div>
<span>Name of the plant</span><div><i style="--v:49"></i><span class="n">32,2</span></div>
</div>
```

**Line:** replace `cols` with this; x and y are percent, y counted from the top (100 minus `--v`). Give the labels below the class `dates` and use four to five evenly spaced dates, the first and the last day included. With negative values use the line and place the zero line and the axis labels at their percent.

```html
<svg viewBox="0 0 100 100" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%;overflow:visible"><polyline points="0,40 50,25 100,60" fill="none" stroke="var(--s1)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>
```

**Other forms:** keep the card, the header and the legend of the template and draw the form in between. An SVG that scales down shrinks its text: give a radar chart or another square form a fixed size of 300px, and build heatmaps from HTML cells.

## Logo

Use exactly this markup, unchanged, with the text colour of the card:

```html
<span style="display:flex;align-items:center;gap:6px;font:700 13px/1 'Space Grotesk',system-ui,sans-serif;letter-spacing:-.03em"><svg viewBox="25.75 27.15 130 130" width="20" height="20" aria-hidden="true"><path fill="#FF4D8D" d="M91.9 33.9h4.3v4.3h-4.3zM91.5 49.5h5v5h-5zM107.2 49.2h5.6v5.6h-5.6zM99.2 57.2h5.6v5.6h-5.6zM114.9 56.9h6.2v6.2h-6.2zM106.9 64.9h6.3v6.3h-6.3zM114.7 64.7h6.5v6.5h-6.5zM114.6 72.6h6.9v6.9h-6.9zM122.4 72.4h7.2v7.2h-7.2zM122.2 80.2h7.5v7.5h-7.5zM130.2 80.2h7.6v7.6h-7.6z"/><path fill="#FFC53D" d="M59.6 49.6h4.7v4.7h-4.7zM59.5 65.5h5v5h-5zM75.2 65.2h5.6v5.6h-5.6zM90.9 64.9h6.2v6.2h-6.2zM83 73h6v6h-6zM98.7 72.7h6.6v6.6h-6.6zM90.8 80.8h6.5v6.5h-6.5zM98.6 80.6h6.8v6.8h-6.8zM106.5 80.5h7v7h-7zM114.3 80.3h7.3v7.3h-7.3zM122.2 88.2h7.6v7.6h-7.6z"/><path fill="#3DFFA2" d="M51.3 89.3h5.4v5.4h-5.4zM67.1 89.1h5.9v5.9h-5.9zM82.8 88.8h6.4v6.4h-6.4zM98.5 88.5h7v7h-7zM106.4 88.4h7.3v7.3h-7.3zM114.2 88.2h7.5v7.5h-7.5zM27.7 97.7h4.5v4.5h-4.5zM43.5 97.5h5.1v5.1h-5.1zM59.2 97.2h5.6v5.6h-5.6zM67 97h5.9v5.9h-5.9zM74.9 96.9h6.2v6.2h-6.2zM82.8 96.8h6.4v6.4h-6.4zM90.6 96.6h6.7v6.7h-6.7zM98.5 96.5h7v7h-7zM106.4 96.4h7.3v7.3h-7.3zM114.2 96.2h7.5v7.5h-7.5zM122.2 96.2h7.6v7.6h-7.6z"/><path fill="currentColor" d="M130.2 88.2h7.6v7.6h-7.6zM138.2 88.2h7.6v7.6h-7.6zM130.2 96.2h7.6v7.6h-7.6zM138.2 96.2h7.6v7.6h-7.6zM146.2 96.2h7.6v7.6h-7.6zM130.2 104.2h7.6v7.6h-7.6zM138.2 104.2h7.6v7.6h-7.6z"/><path fill="#2EC4FF" d="M98.6 104.6h6.9v6.9h-6.9zM106.4 104.4h7.2v7.2h-7.2zM114.3 104.3h7.5v7.5h-7.5zM82.9 112.9h6.1v6.1h-6.1zM90.8 112.8h6.4v6.4h-6.4zM98.6 112.6h6.7v6.7h-6.7zM106.5 112.5h7v7h-7zM114.3 112.3h7.3v7.3h-7.3zM83 121h6v6h-6zM98.7 120.7h6.6v6.6h-6.6zM59.5 129.5h5v5h-5zM75.2 129.2h5.6v5.6h-5.6z"/><path fill="#7C5CFF" d="M122.2 104.2h7.6v7.6h-7.6zM122.2 112.2h7.5v7.5h-7.5zM130.2 112.2h7.6v7.6h-7.6zM114.6 120.6h6.9v6.9h-6.9zM99 129h5.9v5.9h-5.9zM106.9 128.9h6.2v6.2h-6.2zM114.7 128.7h6.5v6.5h-6.5zM99.2 137.2h5.6v5.6h-5.6zM91.5 145.5h4.9v4.9h-4.9z"/></svg>gridtrace</span>
```
