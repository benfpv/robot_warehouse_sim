# Robot Warehouse Sim

A real-time autonomous warehouse simulation. Robots pick up, carry and deliver packages across import, storage and export zones while managing battery, charging and deadlines, all drawn in one live dashboard window.

https://github.com/user-attachments/assets/5e9a1aa5-320e-4aa3-a2d9-9d493e5cc5b6

---

## Quick Start

Needs Python 3.11 or newer. Clone or download this repository, then in its folder:

```
pip install -r requirements.txt
python main.py
```

On Windows, once the packages are installed, double-clicking `run.bat` starts it too.

Press **ESC** in the window, or **Ctrl-C** in the terminal, to exit. On Windows the window has no frame, so there is no close button. A log is written to `warehouse.log` in the project folder (at most four files of 5 MB).

It also runs without a window, and compares ways of running the warehouse, see [Comparing Methods](#comparing-methods).

## Controls

| Where | Control | What it does |
|-------|---------|--------------|
| Keyboard | `ESC` | Exit |
| Keyboard | `l` | Load the three maps again, see [Custom Maps](#custom-maps) |
| WAREHOUSE | `15` `30` `60` | Most redraws a second |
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
- **Zones that resize themselves** — when one zone is over 80 % full and another under 40 %, counting packages on their way, cells on their shared border change from the emptier zone to the fuller one. Neutral floor is never taken, and no zone shrinks below 50 cells. This makes up for a zone that was painted too small; with the supplied map it is rarely needed.
- **Packages** — each has a number, an item, a deadline 10–90 s after it arrives, and a colour showing its status and urgency. With more than 30 s left a package goes to storage first, and from there to export as soon as there is room. With less it goes straight to export.
- **Robots** — 18 at the start, up to 60. Each carries one package, follows the route that takes the least time, slows down for corners, and drains its battery according to what it is doing.
- **Chargers** — 10 of them. A robot goes and charges when its battery is below a threshold and there is no work it still has the battery for. The threshold rises as the chargers get busier. What a trip to a charger takes is learned from the trips robots have made. A charger is kept for one robot at a time, and when several wait, the emptiest gets the next one.
- **Flow control** — the number of packages let in follows the fleet: a few for each robot, more when robots are idle, fewer when many packages are late.
- **Task scheduler** — the most urgent package is served first, by the nearest robot that has the battery for it. When export is full, an urgent package gets the cell promised to another one that is still on its way there, the one with the most time left.
- **Road network** — roads grow where robots drive, in three tiers, with plazas at busy spots and around groups of chargers.
- **Repeatable runs** — the same seed gives the same run. Without one each run is different, and its seed is shown, so it can be seen again, unless something was changed in the window while it ran.
- **Steady drawing** — the simulation runs at 40 ticks a second and the window is redrawn between ticks. The charts keep the last 30 minutes, so drawing does not slow down in a long run. A computer that is too slow runs the simulation slower, never differently.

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
| Cyan dots | Packages being carried (hidden under the robot in the main view); in storage the cyan fades for a second after they are put down |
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
- *Fleet Batt* — the robots' batteries, lowest first, as many as there is room for, with the charging threshold as a dashed line and a mark for charging (`C`), on the way to a charger (`E`), too low for new work (`S`) or carrying a package (`P`). The figures above the bars have letters of their own: the threshold (`T`, now/heading for), the share of the chargers taken (`P`, smoothed/now), power saved (`E-`), robots below the threshold (`N`) and chargers taken (`C`). A charger is taken from the moment a robot is sent to it
- *Flow Ctrl* — the limit against the highest it can be, the packages against the limit, packages for each robot, packages waiting outside (and those refused because too many were), idle robots, late packages, packages collected in the last minute, and the average time from arrival to export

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

Each job is done by a method that can be exchanged. The ones in bold are the defaults: where a comparison showed a clear difference, the one that did best. Those with a button can be changed there while it runs, and all of them in [`settings.toml`](#configuration).

| Job | Button | Method | What it does |
|-----|--------|--------|--------------|
| `charging` | `ECO` | `eco` | Charges earlier: threshold 40–55 % |
| | `BAL` | **`balanced`** | Threshold 35–55 % |
| | `PERF` | `performance` | Charges later: threshold 32–45 % |
| `flow` | `STDY` | `steady` | Aims for 3 packages for each robot |
| | `BAL` | `balanced` | Aims for 4 |
| | `THRU` | **`throughput`** | Aims for 6 |
| `placing` | `RND` | `random` | Any free cell in the zone, which spreads packages out |
| | `NEAR` | **`nearest`** | The free cell closest to the package |
| | `EDGE` | `zone_edge` | The closest free cell on the edge of the zone |
| `zones` | `AUTO` on | **`rebalance`** | Full zones take cells from empty ones |
| | `AUTO` off | `fixed` | Zones stay as painted |
| `assigning` | | **`nearest`** | The most urgent package gets the nearest robot |
| | | `shortest` | The shortest trip to a package comes first, however urgent it is |
| | | `any` | The most urgent package gets the first free robot, wherever it is |
| `routes` | | **`fastest`** | The route that takes the least time |
| | | `roads` | Prefers roads, and stays further out of heavy traffic |
| | | `shortest` | The shortest route around other robots |
| `roads` | | **`grow`** | Roads grow where robots drive |
| | | `none` | No roads |
| `arrivals` | | **`on_demand`** | A package comes whenever there is room for one |
| | | `steady` | Packages come at random moments, on average so many a minute |

### Comparing Methods

```
python -m warehouse_sim run --minutes 10 --seed 1
python -m warehouse_sim compare flow
python -m warehouse_sim compare charging=eco,balanced routes --seeds 10
```

`run` simulates without a window and prints the score. `compare` runs every combination of the methods named, on the same packages and over several seeds, and lists the best first: packages on time, how late the others were, and the distance and energy for each package. A difference that may be chance is marked `not clear`; more seeds (`--seeds 10`) can make it clear. Packages arrive steadily in a comparison, 60 a minute; `--set arrivals.per_minute=130` makes it harder. How packages arrive cannot be compared. `python -m warehouse_sim compare --help` lists the options.

A package is on time if it is already waiting in export when its deadline comes. One that was turned away, because too many were waiting outside, is not.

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
├── run.bat                      # The same, with a double click on Windows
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
│   │   ├── planning.py, placing.py      # Which packages move, and to which cell
│   │   ├── assigning.py                 # Which robot fetches which package
│   │   ├── handling.py                  # Picking up, putting down, docking, parking
│   │   ├── routes.py, motion.py         # Finding a way, and driving it
│   │   ├── roads.py, zones.py           # Roads that grow, zones that resize
│   │   └── collection.py, tally.py      # Packages leaving, and the score
│   └── dashboard/               # The window; only reads the simulation, except in controls.py
│       ├── window.py, screen.py         # The loop that keeps the speed, and the window itself
│       ├── dashboard.py, scene.py       # The picture as a whole, and what panels draw it from
│       ├── controls.py                  # Buttons, painting and keys
│       ├── frame.py, history.py         # The figures of one moment, and of the last 30 minutes
│       ├── layout.py, theme.py          # Where everything is, colours and names
│       ├── widgets.py, words.py         # Text, bars, buttons and charts; numbers in few characters
│       └── panels/                      # One file for each panel, or for a few that are alike
└── tests/
```

---

## How It Works

### Removing Robots

`-` retires the least busy robots. Each finishes the delivery or the charging it is on, drives back to the cell where it came in, and is removed. Robots still on their way out are kept when more are wanted again.

### Idle Robots

A robot with nothing to do waits on the nearest neutral cell that is free and has no road on it, so that it does not block packages or other robots. It moves on when another robot has to pass, to a cell that is on no robot's route, in a zone if no neutral one is left. While few chargers are in use, idle robots below 70 % charge.

### Low Battery

Below 20 % a robot takes no new package, and drives slower as its battery runs down, to a quarter of its top speed, but it never stops for lack of power. When it falls to 8 % it puts down the package it carries, for another robot to take. With `eco` the two levels are 25 % and 10 %, with `performance` 15 % and 6 %.

While more than half of the chargers are in use, all robots use less power: 16 % less when every charger is (22 % with `eco`, 12 % with `performance`).

### Planning

At most three moves are planned ahead for each robot that can work, or six if that is more, so that plans do not get old. The cell a package goes to is promised to it. Only an urgent package can take that cell over, when export is full. When the floor changes under a plan, the package gets another cell. A package that has just been put down is left alone for 2 seconds.

### Avoiding Collisions

Two robots are never in the same cell. Routes treat cells with another robot as expensive, so they usually go around. When two robots meet head-on, the one with the lower number steps aside, or backs up where there is no room for that, and robots queueing behind it back up with it. If it cannot, as at the end of a dead end, it goes first from then on. A robot that stays blocked first looks for a new route, then steps around what is in its way.

### Routes and Speed

Routes use A* in 8 directions. With `fastest`, a cell costs the time it takes to cross it, so a detour over a road is taken when it is quicker:

| Cell | Speed |
|------|-------|
| Arterial or collector road | 100 % |
| Branch road | 85 % |
| Neutral floor | 70 % |
| Inside a zone | 35 % |

Busy cells and turns cost a little extra. Robots slow down for corners (to 52 % of top speed for a 45° turn, 28 % for 90°, 20 % for sharper ones), for the last cells before their goal, and when carrying a package (to 92 %).

### Road Network

A road builder inspired by *Physarum* (slime mould) starts once every robot has charged, and waits for new robots to have done so too. It builds the roads again after 1 minute, then less and less often, down to every 5 minutes:

1. **Traffic** — the time robots spend driving in each cell is counted, over the whole run and lately (halved every 60 s). Robots that have not carried a package yet do not count.
2. **Busy spots** — up to 10 of the busiest places are found, further apart on a larger floor.
3. **Connections** — the spots are joined by a minimum spanning tree. Its links are routed with A*, a few in each tick, and straightened.
4. **Tiers** — cells become branch, collector or arterial roads above the 50th, 70th and 90th percentile of the flow through them.
5. **Width** — roads one cell wide become two cells wide, and loose ends go.
6. **Plazas** — compact busy areas, and the surroundings of grouped chargers, become plazas.
7. **Zones** — roads and plazas are cut back to a quarter of each zone, where they are used least. Packages under them are moved, except in export, where they wait to be collected. When a road goes, its cells are part of the painted zone again.

Roads save the most driving time and energy on a large floor, where trips are long.

---

## Development

```
pip install pytest ruff
python -m pytest -q
python -m ruff check .
python -m ruff format .
```

Add `-m "not slow"` to pytest to leave out the long runs. The tests run the real simulation from a seed, and `tests/consistency.py` says what must be true after every tick. They check the dashboard's figures, places and controls, but not its looks, so look at the window after changing those.

**A new method** for assigning, placing, routes or arrivals is a function, class or set of costs added to the table in its file (`ASSIGNING`, `PLACING`, `ROUTES`, `ARRIVALS`). From then on it can be chosen by name, and compared (except for arrivals). A new panel is a file in `dashboard/panels/`, a line in the table there, and a place in `layout.py`.

To pack the committed files without caches and logs:

```
git archive --format=zip -o robot_warehouse_sim.zip HEAD
```

## Limitations

What is still missing from the goals is listed in [GOALS.md](GOALS.md#not-met-yet).

- Only tried on Windows, with Python 3.12. On Linux and macOS it opens an ordinary window with a frame.
- It runs from its own folder. Installed as a package (`pip install .`) it would not find its maps and lists.
- No obstacles: apart from the chargers, robots can drive over every cell.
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
- Individual robot navigation and sensory/vision system simulation.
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
