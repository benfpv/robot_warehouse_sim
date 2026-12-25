# Goals

What this simulation must be, and where it is heading. Every change is weighed against these goals. The [README](README.md) says what is there today, and keeps the full list of ideas.

## What it is for

A warehouse that runs itself, and can be watched doing it: packages come in, are stored and go out, carried by robots that share the same floor, power and time. It is a place to try ways of running one (who carries what, by which route, when to charge, where things are kept) and to see which works better, and why.

It is not a physics engine, and it does not control real robots. Its speeds, batteries and deadlines are chosen, not measured, so what works best here is worth trying in a real warehouse, not proven for one.

## Goals

1. **Every number and every picture is true.** A figure on screen has one definition, comes from the simulation itself, and means the same wherever it is shown. A word means one thing everywhere, on screen, in these documents and in the code. What is drawn has the size and the place it has in the simulation, as closely as the pixels allow.
2. **Same seed, same run.** One simulated clock drives everything the simulation decides; the computer's clock only paces the window. Each source of chance (arrivals, items, robots, placement) draws from its own random stream, so changing one thing leaves the others as they were. What comes from outside during a run, such as a click or an AI's suggestion, is recorded with its simulated time, so that run can be repeated too.
3. **Strategies are compared, not assumed.** Two ways of doing something are run from the same seeds, so that the same packages come in the same order, without a window, and scored alike: packages on time a minute, the share that is on time, how late the others are, how many get through, distance travelled, turns made, energy used. The first of these decides which is better, because a warehouse is there to get packages out on time, and as many as it can. They are measured as the warehouse is used: with the settings and the arrivals of the window, on a fixed set of floors and not only the supplied one. The default is the one that measures best, where there is a clear difference. A figure in these documents says what it was measured on. What a method does worse is shown beside what it does better, and a result only holds for the floor and the load it was measured on. A deadline is the moment a package is collected, so a package is on time if it is already waiting in export when its deadline comes.
4. **New kinds are data; new methods are modules.** A type of robot, vehicle, package or charger is a set of numbers, not a special case in the code. Each job (assigning work, finding routes, charging, placing packages, building roads, sizing zones) sits behind one interface and is chosen by name, so a new method can stand beside the old one and be compared with it.
5. **Clean enough to keep growing.** Each part does one job, each fact is kept in one place, and each thing is changed in one way. The dashboard reads the simulation and never changes it except through its controls. A shortcut is replaced when it is found, or listed below with the reason.
6. **It can run for months.** Memory use and drawing time level off instead of growing, and nothing gets stuck for good: whatever the floor looks like, a robot that can reach its goal gets there. Too much work or too little power makes it slower, and it recovers when the load eases. Long runs show it.
7. **AI may propose; the simulation decides.** A language model, a vision model or a solver may suggest what to do. Its suggestion passes the same checks as any other, waiting for it never holds up the simulation, and everything works without it.
8. **Easy for anyone to run.** A supported Python and a few common packages, settings in one file, and no network connection unless the person asks for one. It writes only in its own folder, unless the person chooses another place. Windows comes first, and nothing new rules out Linux or macOS.
9. **Tested as it is used.** Tests run the real simulation from a seed. A fault is fixed at its cause, and leaves behind a test that fails without the fix.

## Where it is heading

The large directions, and what each asks of the design from now on. Smaller ideas are in the README under [Future Directions](README.md#future-directions).

### Areas that move

Import, storage and export do not have to be fixed parts of the floor. A truck can be an export area that arrives, is loaded and leaves. A flatbed can be storage that comes to where it is needed. Some areas may never stop moving. For that:

- **An area is a thing of its own**, with a purpose, a shape, a position and the packages in it. A zone painted on the floor is simply an area that never moves.
- **A package is always in something**, whether an area, a truck or a robot, at a place within it, and goes wherever that goes. Robots that carry several packages, conveyor belts, and one robot carrying another are all the same idea.
- **A robot heads for a place in an area**, not for a square of floor, so it can aim for where that area is going to be.
- **Vehicles bring the work and set the deadlines.** Packages arrive with the vehicle that carries them, and a departure is the deadline for everything meant to be on board.

The steps, each useful on its own:

1. Today's zones become areas that never move, with no change in behaviour.
2. Trucks dock, wait to be loaded or unloaded, and leave.
3. Areas move between stops, and are loaded only while they stand still.
4. Areas are loaded and unloaded while they move.

### Other directions

- **Movement that looks and feels real**: robots can drive in curves, with real positions between cells, and brake in time for what is ahead. Next, the load and the grip of the floor decide how fast each turn can be taken and what a trip costs. After that come uneven ground and small differences in how robots move and what they sense, drawn from the seed (goal 2). All of it by simple rules, and numbers for each type of robot and floor (goal 4), not by a physics engine.
- **Power and roads that earn their place**: smarter ways to charge, and roads that stay only where they measurably help (goal 3).
- **More kinds of robots and vehicles**, with their own speeds, sizes, loads and ways of moving (goal 4).
- **A floor with a shape**: walls, shelves, obstacles, several levels, and a size that can change.
- **Smarter management**: solvers and AI models that assign work and set priorities (goals 3 and 7).
- **Robots that sense for themselves.** What a robot believes is kept apart from what is true, so that limited sight and mistakes can be simulated. It decides by what it believes; the score goes by what is true. In the long run, real vision and robot software could be tried here on what a simulated robot would sense. That needs a floor with a shape first.
- **Things that go wrong, and what they cost**: faults, wear and repair, energy, late deliveries and money.

## What comes next

The order of work, one step at a time. A step is done when its tests pass, it has been measured as goal 3 says, and the README says what is there. The order can change; a change is written here first.

1. **Why curves lose on small, crowded floors.** Done when the cause is known, and is either fixed or listed below.
2. **Weight and grip.** The load and the floor decide how fast a turn can be taken and what a trip costs.
3. **Uneven ground and noise**, drawn from the seed.
4. **Packages larger than one cell.**
5. **Zones become areas that never move**, the first step of [Areas that move](#areas-that-move).

Managing traffic, by planning around where other robots are going to be, comes when measurements ask for it.

## Not met yet

As of December 2026. An entry goes when its gap is closed.

- **Goal 1:** how full a zone is means two things. On screen it counts the packages standing there; where zones resize and packages are planned, those on their way count as well. Robots that drive from cell to cell are drawn gliding into the cell they are already in, so up to one cell behind.
- **Goal 2:** what a person changes in the window is not recorded with its time, so only a run nobody touched can be repeated. Every change already goes through a few controls, which is the place to record it.
- **Goal 3:** nothing notices when the figures in the README grow old. One command measures them all, and a test checks that the [table there](README.md#what-was-measured) has the rows of that command, but not that the figures still hold.
- **Goal 3:** most measurements are of the first two simulated minutes, so they say little about what a warehouse does in the long run.
- **Goal 3:** how far a robot goes for a more urgent package (`planning.detour_per_second`) is one number for every floor, and none is best on all of them.
- **Goal 3:** roads grow by default, but as in the window they save next to no energy, and make trips longer. On the large floor more packages are on time with them, on the supplied one no clear difference was measured.
- **Goal 3:** driving in curves is the default, although on a small, crowded floor more packages are on time from cell to cell. That is a deliberate exception: robots that drive from cell to cell take some turns faster than they could.
- **Goal 4:** growing roads and resizing zones can only be switched on or off. Methods for charging, flow and routes can differ only in their numbers. A truly different way of doing any of these needs an interface like the one for assigning first. Who goes first where robots meet comes with the way of driving, and cannot be chosen by itself.
- **Goal 4:** how fast each kind of floor allows is fixed in the code and the same for every type of robot, and so is how much a turn slows one that drives from cell to cell. The size and weight of a package change nothing. The battery a trip takes is learned for all types together.
- **Goal 4:** robots that drive from cell to cell see a turn only one cell ahead, so a type with weak brakes takes it too fast. From full speed on a road, the standard type does too. In curves, the default, they brake in time.
- **Goal 5:** every default is both in the code and in `settings.toml`, so that the file shows them all. A test keeps the two the same.
- **Goal 6:** memory is tested over 6 simulated minutes and zones over 20, not over days. No test watches drawing time; it and memory stayed level when a run of 90 simulated minutes was measured by hand.
- **Goal 6:** nothing makes robots let one in that waits beside a narrow passage they keep using. In 132 short runs, on ordinary floors and overfull ones, none was blocked for longer than 1.5 seconds, and tests check every floor that is compared on, but that is no proof.
- **Goal 6:** while a queue waits outside, nearly every package is late, because those that have waited longest come in first. On the floor `overloaded`, with four times the work for two minutes, most were on time again two to five minutes after it eased. That was measured by hand, from four seeds; a test checks a smaller case.
- **Goal 7:** nothing proposes yet except the simulation's own methods. Only assigning checks what a method proposes, and the simulation stands still until the method has answered.
- **Goal 8:** only Windows with Python 3.12 and OpenCV 4 has been tried, so OpenCV 5 is not installed. No test checks that it writes only in its own folder, and the tests themselves use the system's temporary folder.
- **Goal 9:** the window itself and the look of the dashboard are checked by hand. A command measures how well the window keeps its speed, but a person has to run it and judge the result, because it depends on the computer and on what else that is doing.
