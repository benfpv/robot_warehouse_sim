# Goals

What this simulation must be, and where it is heading. Every change is weighed against these goals. The [README](README.md) says what is there today, and keeps the full list of ideas.

## What it is for

A warehouse that runs itself, and can be watched doing it: packages come in, are stored and go out, carried by robots that share the same floor, power and time. It is a place to try ways of running one (who carries what, by which route, when to charge, where things are kept) and to see which works better, and why.

It is not a physics engine, and it does not control real robots. Its speeds, batteries and deadlines are chosen, not measured, so what works best here is worth trying in a real warehouse, not proven for one.

## Goals

1. **Every number is true.** A figure on screen has one definition, comes from the simulation itself, and means the same wherever it is shown.
2. **Same seed, same run.** One simulated clock drives everything the simulation decides; the computer's clock only paces the window. Each source of chance (arrivals, items, robots, placement) draws from its own random stream, so changing one thing leaves the others as they were. What comes from outside during a run, such as a click or an AI's suggestion, is recorded with its simulated time, so that run can be repeated too.
3. **Strategies are compared, not assumed.** Two ways of doing something are run on the same packages, over several seeds, without a window, and scored alike: packages on time, how late the others are, distance travelled, energy used. The default is the one that measures best, where there is a clear difference. What a method does worse is shown beside what it does better, and a result only holds for the floor and the load it was measured on. A deadline is the moment a package is collected, so a package is on time if it is already waiting in export when its deadline comes.
4. **New kinds are data; new methods are modules.** A type of robot, vehicle, package or charger is a set of numbers, not a special case in the code. Each job (assigning work, finding routes, charging, placing packages, building roads, sizing zones) sits behind one interface and is chosen by name, so a new method can stand beside the old one and be compared with it.
5. **Clean enough to keep growing.** Each part does one job, each fact is kept in one place, and each thing is changed in one way. The dashboard reads the simulation and never changes it except through its controls. A shortcut is replaced when it is found, or listed below with the reason.
6. **It can run for months.** Memory use and drawing time level off instead of growing, and nothing gets stuck for good: whatever the floor looks like, a robot that can reach its goal gets there. Long runs show it.
7. **AI may propose; the simulation decides.** A language model, a vision model or a solver may suggest what to do. Its suggestion passes the same checks as any other, waiting for it never holds up the simulation, and everything works without it.
8. **Easy for anyone to run.** A supported Python and a few common packages, settings in one file, and no network connection unless the person asks for one. Windows comes first, and nothing new rules out Linux or macOS.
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

- **More kinds of robots and vehicles**, with their own speeds, sizes, loads and ways of moving (goal 4).
- **A floor with a shape**: walls, shelves, obstacles, several levels, and a size that can change.
- **Smarter management**: solvers and AI models that assign work and set priorities (goals 3 and 7).
- **Robots that sense for themselves.** What a robot believes is kept apart from what is true, so that limited sight and mistakes can be simulated. It decides by what it believes; the score goes by what is true.
- **Things that go wrong, and what they cost**: faults, wear and repair, energy, late deliveries and money.

## Not met yet

As of December 2026. An entry goes when its gap is closed.

- **Goal 2:** what a person changes in the window is not recorded with its time, so only a run nobody touched can be repeated. Every change already goes through a few controls, which is the place to record it.
- **Goal 3:** a comparison covers one floor and one load at a time, and its result names only the load.
- **Goal 4:** growing roads and resizing zones can only be switched on or off. Methods for charging, flow and routes can differ only in their numbers. A truly different way of doing any of these needs an interface like the one for assigning first.
- **Goal 5:** every default is both in the code and in `settings.toml`, so that the file shows them all. A test keeps the two the same.
- **Goal 6:** memory is tested over 6 simulated minutes and zones over 20, not over days. Drawing time is only measured by hand; it and memory stayed level for 90 simulated minutes. Getting stuck is tested in narrow passages, dead ends and queues, not on random floors.
- **Goal 7:** nothing proposes yet except the simulation's own methods. Only assigning checks what a method proposes, and the simulation stands still until the method has answered.
- **Goal 8:** only Windows with Python 3.12 has been tried.
- **Goal 9:** the window itself and the look of the dashboard are checked by hand.
