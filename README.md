# Robot Warehouse Sim

A real-time autonomous warehouse simulation. Robots pick up, carry and deliver packages across import, storage and export zones while managing battery, charging and deadlines, all drawn in one live dashboard window.

https://github.com/user-attachments/assets/5e9a1aa5-320e-4aa3-a2d9-9d493e5cc5b6

---

## Quick Start

Needs Python 3.11 or newer. Clone or download this repository.

**On Windows**, double-click `run.bat`. If the two packages it needs are missing, it asks before it downloads them (about 50 MB), and puts them in the folder `.venv` beside it. In a terminal, `run.bat` takes everything that `python main.py` and `python -m warehouse_sim` take below, and uses those packages.

**Anywhere**, in its folder:

```
pip install -r requirements.txt
python main.py
```

Press **ESC** in the window, or **Ctrl-C** in the terminal, to exit. On Windows the window has no frame, so there is no close button. A log is written to `warehouse.log` in the project folder (at most four files of 5 MB).

It also runs without a window, and compares ways of running the warehouse, see [Comparing Methods](#comparing-methods).

## Controls

| Where | Control | What it does |
|-------|---------|--------------|
| Keyboard | `ESC` | Exit |
| Keyboard | `l` | Load the three maps again, see [Custom Maps](#custom-maps) |
| WAREHOUSE | `15` `30` `60` | Most redraws a second; more look smoother and cost more |
| ZONE MAP | left-drag, right-drag | Paint the chosen zone, erase to neutral floor |
| ZONE MAP | `CLR` `IMP` `STO` `EXP` | Choose what to paint: neutral floor, import, storage, export |
| ZONE MAP | `1` `3` `5` | Brush size in cells |
| ZONE MAP | `AUTO` | Zones resize themselves, or stay as painted |
| TRAFFIC HEATMAP | `HM` `RD` `PLZ` | Show or hide the heatmap, roads and plazas (the last two in the main view as well) |
| ROBOTS | `-` `+` | One robot fewer or more, from 1 to 60. The number between them is how many there should be |
| CHARGERS | `ECO` `BAL` `PERF` | When robots charge |
| SIM STATS | `STDY` `BAL` `THRU` | How many packages are let in |
| PKGS | `RND` `NEAR` `EDGE` | Where packages are put inside a zone |

The last three rows are explained under [Methods](#methods).

---

## Features

- **Zones** — import, storage and export zones on an 80×70 grid. Packages enter via import and are collected from export when their deadline comes. Zones can be painted while it runs or loaded from an image.
- **Zones that resize themselves** — when one zone is over 80 % full and another under 40 %, counting packages on their way, cells on their shared border change from the emptier zone to the fuller one. Import only grows while packages wait outside. Neutral floor is never taken, and no zone shrinks below 50 cells. This makes up for a zone that was painted too small; with the supplied map it is rarely needed.
- **Packages** — each has a number, an item, a deadline 10–90 s after it arrives, and a colour showing its status and urgency. With more than 30 s left a package goes to storage first, and from there to export as soon as there is room. With less it goes straight to export. Robots drive around packages, see [Packages in the Way](#packages-in-the-way).
- **Robots** — 18 at the start, up to 60. Each carries one package, follows the route that takes the least time, slows down for corners, and drains its battery according to what it is doing.
- **Chargers** — 10 of them. A robot goes and charges when its battery is below a threshold and there is no work it still has the battery for. The threshold rises as the chargers get busier. What a trip to a charger takes is learned from the trips robots have made. A charger is kept for one robot at a time, and when several wait, the emptiest gets the next one.
- **Flow control** — the number of packages let in follows the fleet: a few for each robot, more when robots are spare, fewer when many packages are late, and no more than the robots and chargers can handle, see [Packages Coming In](#packages-coming-in).
- **Task scheduler** — robots weigh how far a package is against how soon its deadline comes, among the packages they have the battery for. When export is full, an urgent package gets the cell promised to another one that is still on its way there, the one with the most time left.
- **Road network** — roads grow where robots drive, in three tiers, with plazas at busy spots and around groups of chargers.
- **Repeatable runs** — the same seed gives the same run. Without one each run is different, and its seed is shown, so it can be seen again, unless something was changed in the window while it ran.
- **Smooth, steady drawing** — the simulation runs at 40 ticks a second and the window is redrawn between ticks. Robots are drawn where they are. Only if they drive from cell to cell, a whole one at a time, they are drawn gliding into the cell they are in, so at most one cell behind. In the main view, robots, packages and chargers are as large as they are to each other: about 0.7 cells across. The charts keep the last 30 minutes, so drawing does not slow down in a long run. A computer that is too slow runs the simulation slower, never differently.

## Dashboard Layout (960 × 680 px)

```
┌──────────────────────┬─────────┬─────────┬─────────┬──────────┐
│                      │Chargers │Packages │Zone Map │Deadlines │  ← small views (160×140)
│   Main view          │         │         │         │Fleet Batt│
│   (320×280, 4× zoom) ├─────────┼─────────┼─────────┼──────────┤
│                      │ Robots  │Pkg Tgts │Heatmap  │Flow Ctrl │
├───────────────┬──────┴────────┬┴─────────┴────┬────┴──────────┤
│  ROBOTS       │  CHARGERS     │  SIM STATS    │  PKGS         │  ← lists (4 × 240 px)
├───────────────┼───────────────┼───────────────┼───────────────┤
│  Imports,     │  Flow         │  Zone         │  Fleet        │  ← charts (4 × 240 px)
│  Exports &    │  Control      │  Capacity     │  Health       │
│  Late         │               │               │               │
└───────────────┴───────────────┴───────────────┴───────────────┘
```

**Main view colours** (package numbers in the PKGS list have the same colours):

| Colour | Meaning |
|--------|---------|
| Dark green area | Import zone |
| Dark blue area | Storage zone |
| Dark red area | Export zone |
| Amber dots | Chargers |
| White dots | Robots |
| Slate-blue dots | Packages waiting, on time |
| Lime-green dots | Packages with a move planned |
| Cyan dots | Packages just put down in storage; the cyan fades within a second. In the PKGS list also those being carried, which are under their robot in the main view |
| Magenta dots | Late packages with no move planned |
| Pink dots | Late packages with a move planned |
| Lavender dots | Packages in export, more than 10 s before their deadline |
| Bright lavender dots | Packages in export, about to be collected |
| Faint white tint | Roads, brighter for higher tiers |
| Faint blue tint | Plazas |

**Small views:**
- *Chargers*, *Packages* — where each of them is
- *Robots* — each robot and its route, coloured by how fast it can drive there
- *Pkg Tgts* — arrows from each package to where it is going
- *Zone Map* — the zones as painted, how full each one is (packages standing there, not those on their way), and the painting controls
- *Heatmap* — recent robot traffic in colour, the whole run's in grey, with roads and plazas on top, and dots for the busy spots the roads join
- *Deadlines* — packages by time left: late (`OVR`), under 10 s (`CRIT`), under 30 s (`URG`), under 60 s (`NRML`), longer (`CMFT`)
- *Fleet Batt* — the robots' batteries, lowest first, as many as there is room for, with the charging threshold as a dashed line and a mark for charging (`C`), on the way to a charger (`E`), too low for new work (`S`) or carrying a package (`P`). The figures above the bars have letters of their own: the threshold (`T`, now/heading for), the share of the chargers taken (`P`, smoothed/now), power saved (`E-`), robots below the threshold (`N`) and chargers taken (`C`). A charger is taken from the moment a robot is sent to it until that robot is ready to drive off
- *Flow Ctrl* — the limit against the highest it can be, the packages against the limit, packages for each robot, packages waiting outside (and those refused because too many were), spare robots, late packages, packages collected in the last minute, and the average time from arrival to export

**Lists:**
- **ROBOTS** — robots sorted by what they are doing, then the 11 with the lowest battery
- **CHARGERS** — each charger and its robot, then the fleet: battery, drain, power saved, chargers in use, charging threshold, and what the robots are doing
- **SIM STATS** — time, ticks, seed, packages exported, on time and late, how full each zone is, the last change of the zones, and the method used for each job
- **PKGS** — the 22 most urgent packages: time left, age, zone, target zone, robot, state, weight, item and destination

**Charts:**
- *Imports, Exports & Late* — packages imported, exported and late, as lines since the left edge of the chart and as totals in numbers, and packages late now
- *Flow Control* — the limit, packages collected in the last minute, average delivery time, and share of packages late now
- *Zone Capacity* — how full each zone and the whole warehouse are, robots and cells in each zone, and how much of the floor is road
- *Fleet Health* — average battery, and how many robots are working, charging and idle

In the lists, the place of a robot or package is `impo`, `stor`, `expo`, `road` (robots only), or `open` for anywhere else, and `>` is where it is going.

---

## Methods

Each job is done by a method that can be exchanged. The ones in bold are the defaults: where a [comparison](#what-was-measured) showed a clear difference in packages on time a minute, the one that did best, with one exception: [driving in curves](#driving-in-curves) is more real, but on small, crowded floors it gets fewer packages out on time. Those with a button can be changed there while it runs, and all of them in [`settings.toml`](#configuration).

| Job | Button | Method | What it does |
|-----|--------|--------|--------------|
| `charging` | `ECO` | `eco` | Charges earlier: threshold 40–55 % |
| | `BAL` | **`balanced`** | Threshold 35–55 % |
| | `PERF` | `performance` | Charges later: threshold 32–45 % |
| `flow` | `STDY` | `steady` | Aims for 3 packages for each robot, or as many as can be handled if that is fewer |
| | `BAL` | `balanced` | Aims for 4 |
| | `THRU` | **`throughput`** | Aims for 6 |
| `placing` | `RND` | `random` | Any free cell in the zone, which spreads packages out |
| | `NEAR` | **`nearest`** | The free cell closest to the package |
| | `EDGE` | `zone_edge` | The closest free cell on the edge of the zone |
| `zones` | `AUTO` on | **`rebalance`** | Full zones take cells from empty ones; import only while packages wait outside |
| | `AUTO` off | `fixed` | Zones stay as painted |
| `assigning` | | **`weighed`** | The trip to a package is weighed against its deadline: a robot goes 2 cells further for a package with a second less left (`planning.detour_per_second`). A late package counts for more the later it is, so none is left behind for good |
| | | `nearest` | The most urgent package gets the nearest robot |
| | | `shortest` | The shortest trip to a package comes first, however urgent it is |
| | | `any` | The most urgent package gets the first free robot, wherever it is |
| `routes` | | **`fastest`** | The route that takes the least time |
| | | `smooth` | Nearly as fast, with fewer turns on the way |
| | | `roads` | Prefers roads, and stays further out of heavy traffic |
| | | `shortest` | The shortest route around other robots |
| `driving` | | **`curves`** | Straight at any angle, and in curves, see [Driving in Curves](#driving-in-curves) |
| | | `cells` | From cell to cell, in 8 directions |
| `roads` | | **`grow`** | Roads grow where robots drive |
| | | `none` | No roads |
| `arrivals` | | **`on_demand`** | A package comes whenever there is room for one |
| | | `steady` | Packages come at random moments, on average so many a minute |

### Comparing Methods

```
python -m warehouse_sim run --minutes 10 --seed 1
python -m warehouse_sim compare flow
python -m warehouse_sim compare charging=eco,balanced routes --seeds 10
python -m warehouse_sim compare packages.longest_row=2,3,5 --floors supplied,small
```

`run` simulates without a window and prints the score. `compare` runs every combination of what is named, over several seeds, and lists the best first, which is the one with the most packages on time a minute. Beside that it gives the share on time, how late the others were, how many were collected a minute, and the distance, turns and energy for each package. A job stands for all of its methods, and any other setting needs the values to try. A difference that may be chance is marked `not clear`; more seeds (`--seeds 10`) can make it clear.

It runs on the floor of the settings, or on those named with `--floors`, which are [listed below](#what-was-measured); `--floors all` takes every one. Those bring their own size, maps, robots and chargers, whatever the settings say; to change one of these on them, compare it, as in `robots.count=20,30`. Packages arrive as in the window, whenever there is room, so a method that gets them out faster also gets more to do. To compare on exactly the same packages at the same moments, let them come steadily: `--set methods.arrivals=steady --set arrivals.per_minute=130`. How packages arrive cannot be compared itself. `python -m warehouse_sim compare --help` lists the options.

A package is on time if it is already waiting in export when its deadline comes. One that was turned away, because too many were waiting outside, is not.

### What Was Measured

Every figure about how well something works is in this section. Elsewhere this text only says in words what they show. They hold for these floors and loads only, and were measured in December 2026, on seeds 1 and up and with the settings as supplied, by

```
python -m warehouse_sim measure
```

which prints the second table again. The same version gives the same figures. It takes a while: about 30 simulated hours. The floors are those that `compare --floors` knows:

| Floor | Size | Robots | Chargers | What it is |
|-------|------|--------|----------|------------|
| `supplied` | 80 by 70 | 18 | 10 | The supplied maps, as the window opens |
| `small` | 40 by 36 | 30 | 10 | Three plain bands: little room, robots everywhere, and import often full |
| `scattered` | 40 by 36 | 30 | 6 | The supplied maps squeezed to half the size, so zones are in many small pieces, and there is no place for more chargers |
| `large` | 160 by 140 | 40 | 20 | The supplied maps stretched to twice the size, for long trips |
| `overloaded` | 80 by 70 | 60 | 10 | Three plain bands, and more robots than the chargers can keep going |

What it shows, in short:

- No default method is clearly behind on any floor, except `curves`: on the small and the scattered one, `cells` gets more packages out on time.
- `throughput` gets the most packages out on time on every floor but the overloaded one. There all three flow methods let in as many as can be handled, and make no clear difference. With `steady` or `balanced` a larger share is on time on crowded floors, but of far fewer packages.
- `weighed` assigning does best on every floor, though not always clearly, and robots drive less than when the most urgent package always goes first. How many cells further it lets a robot go for each second is a compromise: 1 does better than 2 on the scattered floor, but far worse on the large one, where 4 does best.
- `eco`, `balanced` and `performance` charging make no clear difference on either floor.
- Roads do little when packages come as in the window, see [Road Network](#road-network).
- With more robots than the chargers can keep going, about nine in ten packages are on time, because no more are let in than those chargers allow.

In the results, the best comes first in each comparison. *Late by* is the average of the packages that were late, and the other figures are explained under [What the Words Mean](#what-the-words-mean). *Behind the best* is in packages on time a minute; `not clear` means it may be chance. Most runs are only the first two minutes of a warehouse that starts empty. Over a longer time more packages are on time a minute, as the runs of 10 minutes show, and another method could turn out best. Rows of 99 packages are longer than fit, so there is no limit.

<details>
<summary>Everything that was measured</summary>

| Compared | Floor | Packages arrive | Seeds, minutes | On time a minute | On time | Late by | Collected a minute | Distance | Turns | Energy | Behind the best |
|---|---|---|---|---|---|---|---|---|---|---|---|
| charging eco | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.4 | 9.3 | 27.4 |  |
| charging balanced | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 | 0.0 ± 0.0, not clear |
| charging performance | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.4 | 9.4 | 27.5 | 0.0 ± 0.0, not clear |
| charging performance | small | when there is room | 8, 2 | 152.4 | 97.7% | 1.5 s | 156 | 51.9 | 15.3 | 39.2 |  |
| charging balanced | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 | 0.4 ± 1.3, not clear |
| charging eco | small | when there is room | 8, 2 | 150.6 | 97.1% | 1.9 s | 155 | 52.8 | 15.5 | 38.5 | 1.8 ± 0.8, not clear |
| placing nearest | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 |  |
| placing zone_edge | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.5 | 0.0 ± 0.0, not clear |
| placing random | supplied | when there is room | 8, 2 | 77.1 | 79.5% | 4.1 s | 96 | 57.8 | 10.4 | 43.2 | 29.5 ± 3.5 |
| placing nearest | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 |  |
| placing zone_edge | small | when there is room | 8, 2 | 149.3 | 96.6% | 1.6 s | 154 | 54.6 | 15.1 | 39.9 | 2.7 ± 1.1, not clear |
| placing random | small | when there is room | 8, 2 | 114.6 | 81.2% | 2.3 s | 140 | 61.5 | 15.9 | 45.2 | 37.4 ± 1.7 |
| routes fastest | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 |  |
| routes smooth | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 37.6 | 7.5 | 27.6 | 0.0 ± 0.0, not clear |
| routes shortest | supplied | when there is room | 8, 2 | 106.5 | 99.8% | 0.2 s | 107 | 36.1 | 6.9 | 27.9 | 0.1 ± 0.1, not clear |
| routes roads | supplied | when there is room | 8, 2 | 106.4 | 99.7% | 0.3 s | 107 | 36.5 | 8.6 | 27.8 | 0.2 ± 0.2, not clear |
| routes smooth | small | when there is room | 8, 2 | 153.8 | 97.8% | 2.0 s | 157 | 51.5 | 13.2 | 38.5 |  |
| routes fastest | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 | 1.8 ± 1.0, not clear |
| routes roads | small | when there is room | 8, 2 | 143.7 | 94.6% | 1.8 s | 152 | 49.4 | 15.8 | 39.7 | 10.1 ± 1.8 |
| routes shortest | small | when there is room | 8, 2 | 142.8 | 94.3% | 1.9 s | 151 | 48.7 | 14.9 | 40.0 | 11.0 ± 1.6 |
| zones rebalance | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 |  |
| zones fixed | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 | 0.0 ± 0.0, not clear |
| zones rebalance | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 |  |
| zones fixed | small | when there is room | 8, 2 | 148.2 | 95.3% | 1.6 s | 155 | 52.9 | 15.2 | 39.1 | 3.8 ± 2.8, not clear |
| flow throughput | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 |  |
| flow balanced | supplied | when there is room | 8, 2 | 76.8 | 99.9% | 0.2 s | 77 | 58.3 | 12.8 | 39.4 | 29.8 ± 1.2 |
| flow steady | supplied | when there is room | 8, 2 | 68.3 | 99.8% | 0.2 s | 68 | 57.5 | 13.1 | 40.4 | 38.3 ± 1.3 |
| flow throughput | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 |  |
| flow balanced | small | when there is room | 8, 2 | 116.4 | 98.8% | 1.6 s | 118 | 64.0 | 18.8 | 48.8 | 35.6 ± 1.9 |
| flow steady | small | when there is room | 8, 2 | 91.8 | 98.8% | 1.2 s | 93 | 80.9 | 22.5 | 60.2 | 60.2 ± 2.3 |
| flow throughput | scattered | when there is room | 8, 2 | 143.6 | 88.0% | 2.3 s | 163 | 37.4 | 16.6 | 30.4 |  |
| flow balanced | scattered | when there is room | 8, 2 | 119.9 | 99.7% | 2.0 s | 120 | 49.0 | 20.2 | 38.7 | 23.7 ± 3.4 |
| flow steady | scattered | when there is room | 8, 2 | 107.0 | 99.9% | 0.1 s | 107 | 44.2 | 18.8 | 37.1 | 36.6 ± 2.7 |
| flow throughput | large | when there is room | 8, 2 | 228.2 | 98.2% | 1.8 s | 232 | 50.7 | 9.6 | 32.3 |  |
| flow balanced | large | when there is room | 8, 2 | 154.3 | 98.9% | 1.7 s | 156 | 78.8 | 13.8 | 49.1 | 73.9 ± 1.0 |
| flow steady | large | when there is room | 8, 2 | 117.6 | 99.0% | 1.6 s | 119 | 110.0 | 18.3 | 65.5 | 110.7 ± 1.2 |
| flow steady | overloaded | when there is room | 8, 2 | 97.4 | 92.2% | 3.1 s | 105 | 136.7 | 16.2 | 86.3 |  |
| flow balanced | overloaded | when there is room | 8, 2 | 96.7 | 91.3% | 3.0 s | 106 | 136.7 | 16.2 | 86.3 | 0.7 ± 0.8, not clear |
| flow throughput | overloaded | when there is room | 8, 2 | 95.1 | 90.4% | 2.8 s | 105 | 136.0 | 16.1 | 86.0 | 2.2 ± 1.4, not clear |
| assigning weighed | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 |  |
| assigning nearest | supplied | when there is room | 8, 2 | 106.0 | 99.4% | 0.9 s | 107 | 44.7 | 9.5 | 29.5 | 0.6 ± 0.3, not clear |
| assigning any | supplied | when there is room | 8, 2 | 105.6 | 99.0% | 1.4 s | 107 | 45.6 | 9.4 | 29.7 | 1.1 ± 0.3 |
| assigning shortest | supplied | when there is room | 8, 2 | 98.8 | 94.2% | 10.2 s | 105 | 34.5 | 9.3 | 26.3 | 7.9 ± 0.6 |
| assigning weighed | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 |  |
| assigning nearest | small | when there is room | 8, 2 | 147.8 | 96.9% | 1.8 s | 153 | 55.4 | 15.5 | 39.9 | 4.2 ± 1.0 |
| assigning any | small | when there is room | 8, 2 | 146.1 | 96.1% | 2.2 s | 152 | 55.9 | 15.5 | 40.1 | 5.9 ± 1.3 |
| assigning shortest | small | when there is room | 8, 2 | 98.2 | 76.3% | 31.0 s | 117 | 60.4 | 19.0 | 48.1 | 53.8 ± 1.5 |
| assigning weighed | scattered | when there is room | 8, 2 | 143.6 | 88.0% | 2.3 s | 163 | 37.4 | 16.6 | 30.4 |  |
| assigning any | scattered | when there is room | 8, 2 | 129.4 | 83.7% | 2.6 s | 154 | 42.1 | 18.0 | 32.7 | 14.1 ± 4.7, not clear |
| assigning shortest | scattered | when there is room | 8, 2 | 126.7 | 79.7% | 6.9 s | 156 | 36.7 | 16.7 | 31.7 | 16.9 ± 2.2 |
| assigning nearest | scattered | when there is room | 8, 2 | 124.2 | 79.8% | 3.2 s | 155 | 41.5 | 18.0 | 32.4 | 19.4 ± 5.0 |
| assigning weighed | large | when there is room | 8, 2 | 228.2 | 98.2% | 1.8 s | 232 | 50.7 | 9.6 | 32.3 |  |
| assigning nearest | large | when there is room | 8, 2 | 226.8 | 97.6% | 1.7 s | 232 | 55.7 | 9.7 | 34.0 | 1.5 ± 0.6, not clear |
| assigning any | large | when there is room | 8, 2 | 212.6 | 94.7% | 1.9 s | 224 | 58.7 | 10.1 | 35.3 | 15.7 ± 3.6 |
| assigning shortest | large | when there is room | 8, 2 | 155.3 | 81.2% | 25.3 s | 178 | 63.0 | 12.0 | 40.6 | 72.9 ± 2.1 |
| assigning weighed | overloaded | when there is room | 8, 2 | 95.1 | 90.4% | 2.8 s | 105 | 136.0 | 16.1 | 86.0 |  |
| assigning nearest | overloaded | when there is room | 8, 2 | 93.2 | 88.4% | 2.7 s | 105 | 141.5 | 16.0 | 86.7 | 1.9 ± 1.5, not clear |
| assigning any | overloaded | when there is room | 8, 2 | 84.0 | 83.4% | 3.0 s | 100 | 147.1 | 16.3 | 89.4 | 11.1 ± 3.4, not clear |
| assigning shortest | overloaded | when there is room | 8, 2 | 70.4 | 77.6% | 16.5 s | 88 | 155.9 | 18.4 | 99.5 | 24.8 ± 2.5 |
| driving curves | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 38.3 | 9.4 | 27.4 |  |
| driving cells | supplied | when there is room | 8, 2 | 106.6 | 99.9% | 0.2 s | 107 | 39.3 | 12.1 | 28.4 | 0.0 ± 0.0, not clear |
| driving cells | small | when there is room | 8, 2 | 159.8 | 98.9% | 1.4 s | 162 | 55.0 | 16.0 | 39.4 |  |
| driving curves | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 | 7.8 ± 1.2 |
| driving cells | scattered | when there is room | 8, 2 | 160.2 | 95.1% | 2.0 s | 168 | 40.0 | 17.1 | 31.7 |  |
| driving curves | scattered | when there is room | 8, 2 | 143.6 | 88.0% | 2.3 s | 163 | 37.4 | 16.6 | 30.4 | 16.7 ± 2.0 |
| driving curves | large | when there is room | 8, 2 | 228.2 | 98.2% | 1.8 s | 232 | 50.7 | 9.6 | 32.3 |  |
| driving cells | large | when there is room | 8, 2 | 228.1 | 98.2% | 2.3 s | 232 | 53.1 | 13.6 | 33.1 | 0.1 ± 0.3, not clear |
| driving cells | overloaded | when there is room | 8, 2 | 97.8 | 91.4% | 2.7 s | 107 | 138.2 | 18.7 | 85.5 |  |
| driving curves | overloaded | when there is room | 8, 2 | 95.1 | 90.4% | 2.8 s | 105 | 136.0 | 16.1 | 86.0 | 2.7 ± 2.4, not clear |
| planning.detour_per_second 1 | scattered | when there is room | 8, 2 | 148.6 | 89.8% | 2.4 s | 165 | 35.8 | 16.2 | 29.8 |  |
| planning.detour_per_second 2 | scattered | when there is room | 8, 2 | 143.6 | 88.0% | 2.3 s | 163 | 37.4 | 16.6 | 30.4 | 5.1 ± 1.5 |
| planning.detour_per_second 4 | scattered | when there is room | 8, 2 | 139.6 | 86.9% | 2.9 s | 161 | 38.4 | 17.1 | 30.9 | 9.1 ± 2.6 |
| planning.detour_per_second 4 | large | when there is room | 8, 2 | 229.7 | 98.7% | 1.6 s | 233 | 52.2 | 9.7 | 32.8 |  |
| planning.detour_per_second 2 | large | when there is room | 8, 2 | 228.2 | 98.2% | 1.8 s | 232 | 50.7 | 9.6 | 32.3 | 1.4 ± 0.4 |
| planning.detour_per_second 1 | large | when there is room | 8, 2 | 219.3 | 94.8% | 4.5 s | 231 | 49.4 | 9.5 | 32.0 | 10.4 ± 1.6 |
| driving cells, placing random | small | when there is room | 8, 2 | 147.6 | 95.0% | 2.0 s | 155 | 61.7 | 15.9 | 42.6 |  |
| driving curves, placing random | small | when there is room | 8, 2 | 114.6 | 81.2% | 2.3 s | 140 | 61.5 | 15.9 | 45.2 | 33.0 ± 2.6 |
| driving cells | small | steadily, 200 a minute | 8, 2 | 115.4 | 99.7% | 0.4 s | 116 | 69.9 | 20.0 | 51.6 |  |
| driving curves | small | steadily, 200 a minute | 8, 2 | 114.6 | 99.0% | 1.2 s | 116 | 65.5 | 18.6 | 49.4 | 0.8 ± 0.2 |
| roads grow | supplied | when there is room | 6, 10 | 125.6 | 100.0% | 0.3 s | 126 | 34.7 | 8.3 | 23.3 |  |
| roads none | supplied | when there is room | 6, 10 | 125.6 | 100.0% | 0.2 s | 126 | 31.3 | 7.7 | 23.4 | 0.0 ± 0.0, not clear |
| roads grow | large | when there is room | 6, 10 | 276.9 | 99.3% | 1.4 s | 279 | 41.9 | 8.0 | 26.8 |  |
| roads none | large | when there is room | 6, 10 | 272.3 | 97.8% | 1.9 s | 278 | 39.7 | 7.4 | 27.3 | 4.6 ± 1.2 |
| roads grow | supplied | steadily, 60 a minute | 6, 10 | 55.9 | 100.0% | 0.0 s | 56 | 42.3 | 10.6 | 33.5 |  |
| roads none | supplied | steadily, 60 a minute | 6, 10 | 55.9 | 100.0% | 0.0 s | 56 | 41.5 | 10.7 | 35.7 | 0.0 ± 0.0, not clear |
| packages.longest_row 3 | small | when there is room | 8, 2 | 152.0 | 97.3% | 1.5 s | 156 | 52.2 | 15.2 | 38.7 |  |
| packages.longest_row 2 | small | when there is room | 8, 2 | 143.9 | 97.6% | 1.5 s | 147 | 55.8 | 16.0 | 41.2 | 8.1 ± 1.4 |
| packages.longest_row 5 | small | when there is room | 8, 2 | 130.6 | 82.7% | 2.1 s | 157 | 51.6 | 15.0 | 38.5 | 21.4 ± 3.8 |
| packages.longest_row 99 | small | when there is room | 8, 2 | 87.5 | 67.9% | 5.1 s | 128 | 62.2 | 18.4 | 46.6 | 64.5 ± 5.7 |

</details>

## Custom Maps

Three images in `resources/` set the layout. They can be any size: each is stretched over the grid.

| File | Sets | Colours |
|------|------|---------|
| `zone_map.png` | Zones | Green is import, blue or cyan is storage, red is export |
| `charger_map.png` | Where chargers may appear | Any strong colour |
| `robot_map.png` | Where robots may appear | Any strong colour |

Black, white, grey and very pale or very dark shades are neutral, or not used. In the zone map, stay with plain green, blue and red: yellow, olive and turquoise are neutral, but pink, brown and some oranges count as red, and bluish purples as blue.

To make a zone map, copy `zone_map_default.png` over `zone_map.png` and paint it in any image editor. Keep a copy of the supplied `zone_map.png` if you may want it back. The `*_example.png` images only explain the colours. Do not paint on those: their labels and legend would be read as part of the map.

`l` applies the maps again while it runs. Zones change at once, chargers move, and new robots appear in the new places. Without the files, the zones are three bands and robots and chargers appear around the edge.

## Configuration

[`settings.toml`](settings.toml) holds every setting with its default and what it means: the size of the floor, the number of robots and chargers, the methods, the seed, how fast it runs, and more. Change a value there and start it again. A mistake is reported by name.

To try something without changing the file, set it on the command line, with or without a window:

```
python main.py --set robots.count=30 --set methods.routes=shortest --seed 7
python main.py --settings my_settings.toml
```

A settings file of your own only needs what differs from the defaults. Paths in it start from the folder it is in, and those given with `--set` from the folder you are in.

**New kinds** of robot, charger and package, and new charging and flow methods, are only numbers. In a file of your own, this adds a slow, strong robot, one for every three standard ones (in `settings.toml` itself, change the `mix` that is there under `[robots]`):

```toml
[robot_types.heavy]
max_speed = 10.0
loaded_speed = 1.0
loaded_drain = 1.1

[robots]
mix = { standard = 3.0, heavy = 1.0 }
```

---

## Project Structure

```
robot_warehouse_sim/
├── GOALS.md                     # What the simulation must be, and where it is heading
├── LICENSE
├── main.py                      # Starts the dashboard
├── run.bat                      # The same on Windows, and installs what is missing if you agree
├── settings.toml                # Every setting
├── requirements.txt
├── pyproject.toml               # Package details, test and lint configuration
├── resources/
│   ├── list_items.csv           # Items a package can hold
│   ├── list_addresses.csv       # Addresses packages come from and go to
│   ├── zone_map.png             # The zones
│   ├── zone_map_default.png     # Three plain bands, a clean start for a new map
│   ├── zone_map_round.png       # Another layout to try
│   ├── zone_map_example.png     # Explains the zone colours
│   ├── charger_map.png          # Where chargers may appear (centre)
│   ├── charger_map_default.png  # The same, around the edge
│   ├── charger_map_example.png  # Explains the charger map
│   ├── robot_map.png            # Where robots may appear (edge)
│   └── robot_map_example.png    # Explains the robot map
├── warehouse_sim/
│   ├── __main__.py              # The commands
│   ├── settings.py              # Every setting, its default and its limits
│   ├── compare.py               # Runs without a window, and comparisons
│   ├── floors.py                # The floors that are compared on
│   ├── measure.py               # What the README says was measured
│   ├── log.py                   # The log file
│   ├── engine/                  # The simulation; knows nothing of the dashboard
│   │   ├── warehouse.py         # Everything put together, the order it acts in, and the controls
│   │   ├── clock.py, chance.py  # Simulated time, and a random stream for each purpose
│   │   ├── floor.py, maps.py    # What each cell is for, and reading that from images
│   │   ├── catalogue.py         # Items and addresses
│   │   ├── packages.py          # Packages, and who has each one
│   │   ├── robots.py            # Robots and the fleet
│   │   ├── chargers.py, power.py        # Chargers, batteries, and when to charge
│   │   ├── arrivals.py, flow.py         # Packages coming in, and how many
│   │   ├── capacity.py                  # How many the robots and chargers can handle
│   │   ├── planning.py, placing.py      # Which packages move, and to which cell
│   │   ├── assigning.py                 # Which robot fetches which package
│   │   ├── handling.py                  # Picking up, putting down, docking, parking
│   │   ├── routes.py, navigation.py     # Finding a way, and the route each robot follows
│   │   ├── obstacles.py, access.py      # What robots drive around, and keeping it all in reach
│   │   ├── paths.py                     # The lines and curves made from a route
│   │   ├── limits.py, right_of_way.py   # How fast a robot may go, and who goes first
│   │   ├── motion.py                    # Driving within those ...
│   │   ├── by_cells.py, by_curves.py    # ... in one of two ways
│   │   ├── roads.py, zones.py           # Roads that grow, zones that resize
│   │   └── collection.py, tally.py      # Packages leaving, and the score
│   └── dashboard/               # The window; only reads the simulation, except in controls.py
│       ├── window.py, screen.py         # The loop that keeps the speed, and the window itself
│       ├── speed.py                     # How well a computer keeps up with that loop
│       ├── dashboard.py, scene.py       # The picture as a whole, and what panels draw it from
│       ├── controls.py                  # Buttons, painting and keys
│       ├── frame.py, history.py         # The figures of one moment, and of the last 30 minutes
│       ├── glide.py                     # Where robots are drawn between cells
│       ├── layout.py, theme.py          # Where everything is, colours and names
│       ├── widgets.py, words.py         # Text, bars, buttons and charts; numbers in few characters
│       └── panels/                      # One file for each panel, or for a few that are alike
└── tests/
```

---

## How It Works

### What the Words Mean

Each of these means one thing, on screen, in this text and in the code.

| Word | Meaning |
|------|---------|
| On time | A package that is waiting in export when its deadline comes |
| Late | A package whose deadline came before it was waiting in export. It stays late when it gets there. One that was turned away is not on time, and not counted as late either: it never came in |
| Urgent | A package with 30 seconds or less to its deadline (`packages.urgent_time`) |
| Collected | A package leaves from export at its deadline, or 2 seconds after it was put down there if that is later |
| Waiting, planned, assigned, carried | What is happening to a package: it stands with no move planned, a cell is promised to it, a robot is on its way to it, or it is on a robot |
| Promised | A cell kept for one package, from the moment its move is planned until it is put down there. No other package is put on it |
| Full | A zone in which no more packages fit. Some of its cells always stay free, as ways between the packages |
| How full | The packages standing in a zone, as a share of what it can hold. Where zones resize, those on their way there count as well, which is listed in [GOALS.md](GOALS.md#not-met-yet) |
| Idle | A robot with no package to fetch or carry and no charger to go to. It waits, or is on its way to a place to wait |
| Limit | The most packages in the building at once. While there are that many, others wait outside, see [Packages Coming In](#packages-coming-in) |
| Spare | An idle robot that could take work. One whose battery is too low for the packages that wait is idle, but not spare. The limit rises with the spare robots, up to what can be handled |
| Taken, in use | A charger, from the moment a robot is sent to it until that robot is ready to drive off |
| On time a minute | In a score, the packages that were on time, averaged over the whole run, with the start, when none are ready yet. What is compared is ranked by this: it counts neither packages that are late nor work that was never let in |
| Collected a minute | The same for all packages collected, on time or late. On screen, `out/min` is those of the last minute only |
| Distance, turns, energy | In a score, for each package collected: the cells all robots drove, the times one changed direction, and the % of a full battery they used |

### Packages Coming In

Packages are let in up to a limit. The flow method aims for so many for each robot. While robots are spare that can be up to half as many more, and while many packages are late up to 60 % fewer.

It is never more than can be delivered in the time that packages have. Each one takes some time of a robot and some time of a charger, and whichever there is less of sets the pace: with 60 robots and 10 chargers, the chargers. At the start both times are worked out from distances, speeds and batteries. Later they are learned from the packages delivered while every robot is busy.

### Removing Robots

`-` retires the least busy robots. Each finishes the delivery or the charging it is on, charges first if it might not get home, drives back to the cell where it came in, or beside it if something is there, and is removed. Robots still on their way out are kept when more are wanted again.

### Idle Robots

A robot with nothing to do waits on the nearest neutral cell that is free and has no road on it, so that it does not block packages or other robots. It moves on when another robot has to pass, to a cell that is on no robot's route, in a zone if no neutral one is left. While few chargers are in use, idle robots below 70 % charge.

### Low Battery

Below 20 % a robot takes no new package, and drives slower as its battery runs down, to a quarter of its top speed, but it never stops for lack of power. When it falls to 8 % it puts down the package it carries, for another robot to take. With `eco` the two levels are 25 % and 10 %, with `performance` 15 % and 6 %.

A robot goes to the nearest free charger. If its battery may not last until there, and a nearer one is taken, it waits for that one, unless another robot already does. Then it drives to the free one all the same, however slowly.

While more than half of the chargers are in use, all robots use less power: 16 % less when every charger is (22 % with `eco`, 12 % with `performance`).

### Planning

At most three moves are planned ahead for each robot that can work, or six if that is more, so that plans do not get old. The cell a package goes to is promised to it, until a robot brings it there. A package on its way to storage is sent to export instead once it is urgent, unless a robot is already coming for it. Only an urgent package can take the cell of another one over, when export is full. When the floor changes under a plan, the package gets another cell. A package that has just been put down is left alone for 2 seconds.

### Packages in the Way

Every robot drives around the packages on the floor, and only over the one it picks up or has just put down. If it is sent elsewhere when it is already too close to stop before its package, it drives on over that one.

So no package or charger is put where it would cut the floor in two, or where no robot could get to it or to another one. Places promised to packages on their way count as well. Robots fit between two packages in cells that only touch at a corner.

Nor do more than three packages stand side by side, across or down, or the way around them would get long (`packages.longest_row`; longer rows hold more packages, but on a small, crowded floor fewer are on time, [as measured](#what-was-measured)). That leaves about a third of the cells of a full zone free. A zone is full when no more fit.

### Avoiding Collisions

Two robots never touch, and are never over the same cell, except that one driving in curves may pass over the corner of a cell where another stands at a charger or a package. Routes treat cells with another robot as expensive, so they usually go around. When two robots meet head-on, the one with the lower number steps aside, or backs up where there is no room for that, and robots queueing behind it back up with it. If it cannot, as at the end of a dead end, it goes first from then on. A robot that stays blocked first looks for a new route, then steps around what is in its way.

### Routes and Speed

Routes use A* in 8 directions. With `fastest`, a cell costs the time it takes to cross it, so a detour over a road is taken when it is quicker:

| Cell | Speed |
|------|-------|
| Arterial or collector road | 100 % |
| Branch road | 85 % |
| Neutral floor | 70 % |
| Inside a zone | 35 % |

Busy cells and turns cost a little extra. With `smooth`, a turn costs four times as much, which saves turns for nearly the same time and energy ([measured](#what-was-measured)). Carrying a package, a robot drives at 92 % of these speeds.

### Driving in Curves

A route is made into a path. It is pulled straight, at any angle, where that costs no more than the cells it leaves out. The corners that remain become curves, as wide as is of use and as there is room for. In a curve a robot drives as fast as it keeps its grip (`cornering` in its type), and it brakes in time for every curve, every slower floor and every robot ahead.

It has the way it needs to stop promised to it before it drives there. Robots that need the same cell take turns, in the order it was promised to them, so they never all wait for each other.

With `methods.driving=cells`, robots drive from the middle of one cell to that of the next instead. They slow down for turns (to 52 % of top speed for one of 45°, 28 % for 90°, 20 % for sharper ones) and for the last cells before their goal, but begin to brake only one cell ahead, which is too late from full speed on a road.

Compared with that, trips in curves on the supplied map are shorter, with fewer turns and less energy, and as many packages are on time. On a small, crowded floor fewer are, most of all where zones are scattered or packages are placed at random ([measured](#what-was-measured)). Curves are the default all the same, because with `cells` robots take some turns faster than they could.

### Road Network

A road builder inspired by *Physarum* (slime mould) starts once every robot has charged, and waits for new robots to have done so too. It builds the roads again after 1 minute, then less and less often, down to every 5 minutes:

1. **Traffic** — the time robots spend driving in each cell is counted, over the whole run and lately (halved every 60 s). Robots that have not carried a package yet do not count.
2. **Busy spots** — up to 10 of the busiest places are found, further apart on a larger floor.
3. **Connections** — the spots are joined by a minimum spanning tree. Its links are routed with A*, a few in each tick, and straightened.
4. **Tiers** — cells become branch, collector or arterial roads above the 50th, 70th and 90th percentile of the flow through them.
5. **Width** — roads one cell wide become two cells wide, and loose ends go.
6. **Plazas** — compact busy areas, and the surroundings of grouped chargers, become plazas.
7. **Zones** — roads and plazas are cut back to a quarter of each zone, where they are used least. Packages under them are moved, except in export, where they wait to be collected. When a road goes, its cells are part of the painted zone again.

Whether roads help depends on the load ([measured](#what-was-measured)). When packages come steadily and robots have time to spare, roads save energy for trips that are hardly longer. As in the window, with as much work as fits, they save next to none and make trips longer, but on a large floor more packages are on time.

---

## Development

```
pip install pytest ruff
python -m pytest -q
python -m ruff check .
python -m ruff format .
```

Add `-m "not slow"` to pytest to leave out the long runs. The tests run the real simulation from a seed, and `tests/consistency.py` says what must be true after every tick. They check the dashboard's figures, places and controls, but not its looks, so look at the window after changing those.

**Before a checkpoint**, such as a commit that others will build on:

1. Every test, the long runs too, and both `ruff` commands.
2. If something behaves differently: `python -m warehouse_sim measure`, and put the table it prints under [What Was Measured](#what-was-measured), with what it changes in the text.
3. `python -m warehouse_sim speed`, and again with `--set robots.count=60`, while the computer has little else to do. The simulation should keep its 40 ticks a second.
4. Start it with a double click on `run.bat`, and look at the window, on the supplied map and on a small floor, with 18 and with 60 robots.
5. In [GOALS.md](GOALS.md), take out of "Not met yet" what was closed, and add what was found.

**A new floor** to compare on is an entry in `floors.py`. From then on it is measured, and tested for robots that get stuck.

**A new method** for assigning, placing, routes, driving or arrivals is a function, class or set of costs added to the table in its file (`ASSIGNING`, `PLACING`, `ROUTES`, `DRIVING`, `ARRIVALS`). From then on it can be chosen by name, and compared (except for arrivals). A new panel is a file in `dashboard/panels/`, a line in the table there, and a place in `layout.py`.

To pack the committed files without caches and logs:

```
git archive --format=zip -o robot_warehouse_sim.zip HEAD
```

## Limitations

What is still missing from the goals is listed in [GOALS.md](GOALS.md#not-met-yet).

- Only tried on Windows, with Python 3.12. On Linux and macOS it opens an ordinary window with a frame.
- It runs from its own folder. Installed as a package (`pip install .`) it would not find its maps and lists.
- No walls or shelves: only chargers and packages stand in the way of robots.
- Every package takes up one cell. The dimensions and weight in `list_items.csv` change nothing.
- One flat, rectangular grid. Zones on it can have any shape, but there are no levels.
- `dashboard.main_view` makes the pictures larger, but not the text.

## Future Directions

The full list of ideas. [GOALS.md](GOALS.md) says what the simulation must be, and what the largest of these ask of its design.

### Scheduling & Capacity Optimisation
- Optimisation calculations for managing zone capacities, fleet sizes, and time-based throughput targets.
- Zones that change shape by themselves beyond today's cell swaps, and layouts with several levels. In real life, a 3D helical layout could exploit gravity to move packages passively from import → storage → export.
- Allow swapping lower-priority packages out of export to unblock higher-priority ones.
- **Package location swap** — operator-initiated or scheduler-driven swap of two packages' grid positions (e.g. re-slot a high-urgency package into a more accessible cell), dispatching the minimum robot pair needed to exchange them atomically.

### Traffic & Fleet Navigation
- Planning around where other robots are going to be, not only where they are now.
- Roads that stay only where they measurably save time or energy.
- Smarter charging, such as booking a charger ahead or charging before a rush.
- 3rd-party fleet navigation/traffic/planning management integration.
- Dynamic real-time optimisation solver for fleet assignment.
- AI / LLM / VLM-powered real-time warehouse management layer.
- Power-saving mode (reduce tick rate when throughput demand is low).
- Human-hybrid mode (human operators co-exist with autonomous robots).
- Additional vehicle types (forklifts, conveyor belts, drones, etc.).

### Fleet Characteristics
- Robot health, defects, wear, scheduled maintenance, repair, and recovery simulation.
- Robot-carries-robot recovery for dead/stranded units.
- Robot types that differ in more than numbers: movement styles, carrying capacities, and navigation systems.
- Per-robot cost model (purchase, energy, maintenance).
- Movement type/style simulation: wheeled, legged, aerial.
- Lifelike movement: speed, braking and curves that depend on the load and on the grip of the floor, and curves of other shapes where those save time.
- Uneven or slippery ground, and small differences in how robots move and what their sensors report, drawn from the seed so that a run can still be repeated.
- Individual robot navigation and sensory/vision system simulation, and in the long run trying real vision and robot software on it.
- Several packages planned for one robot, in an order that can change (now it has one at a time).
- AI / LLM / VLM-based individual robot decision-making.

### Package Characteristics
- Package defects, damage states, untracked/lost packages.
- Illegal or flagged items, scanning and classification systems.
- Weight, size, and volume constraints affecting robot assignment.
- Package classes/types with different handling requirements.

### Warehouse Infrastructure
- Warehouse infrastructure health, defects, and repair simulation.
- Dynamic upsizing and downsizing of the warehouse footprint.
- Renovation and construction events (temporary zone closures, new sections).
- Destruction/incident simulation and recovery.

### Dynamic Zones & Mobile Infrastructure
- **Moving zones** — dynamically repositionable import/storage/export zones (e.g., robots loading packages onto moving trucks or mobile flatbeds). Zones that move bring their contents along; this requires entity-level tracking of which packages belong to which zone and logic to update zone membership dynamically.
- **New mobile entity types** — trucks, flatbeds, or other container vehicles that can assume import/storage/export zone roles and carry packages as they move. Zone-to-entity binding and collision avoidance between mobile zones and stationary infrastructure.

### Interfaces & Display
- Dark mode, light mode, and high-contrast accessibility modes.
- Text that grows with the window.
- Graphics/display optimisation for local system (async rendering, GPU acceleration).

### Simulation Fidelity
- Finances simulation (operating costs, revenue per export, penalty for late deliveries).
- Self-healing systems: automatic fault detection, workaround routing, and recovery.
- Robot and charger random fault simulation.

## License

MIT, see [LICENSE](LICENSE).
