# Boss Generation with Evolutionary Computation

This course project uses a 2D top-down shooter to generate bosses with different attacks and movement styles at a target difficulty. A boss reaches that target when the same benchmark bot wins **70 of 100 fights** against it. The genetic algorithm returns a full population of bosses, which can be played directly in the game.

## Setup

Download and extract the project ZIP, or clone the repository. Open a terminal in the folder containing `main.py`. The project was tested with Python 3.11 and uses the Pygame version pinned in [requirements.txt](requirements.txt).

```text
python -m venv .venv
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Then install the dependency.

```text
python -m pip install -r requirements.txt
```

On systems that use `python3`, use that command to create the environment.

## Play or watch a fight

Move with **WASD**, aim with the **mouse**, and hold **left click** to fire. Defeat the boss in **60 seconds** before losing all three HP. The arena is 800 × 600 pixels and the engine runs at 60 ticks per simulated second. After a hit, the player gets two seconds of invulnerability, shown by a pulsing amber fill and a steady outline.

```text
python main.py
```

Use `--chromosome` to load a boss from a search result. The example below is an oval patrol with Aimed, Fan, and Burst attacks that scored 100 fitness in the final genetic run. Add `--bot` to watch the controller or `--headless` to simulate the fight without a window.

```text
python main.py --seed 42 --chromosome 10000100000111110010111011001011
python main.py --bot --seed 42 --chromosome 10000100000111110010111011001011
python main.py --headless --games 100 --workers 4 --seed 0 --chromosome 10000100000111110010111011001011
```

The batch uses combat seeds 0 through 99 and reports player wins and wall time. Omit `--games` for a single fight. The visual and headless modes call the same [game engine](src/game/engine.py). Given the same boss, model, and seed, the bot follows the same fight in either mode. Rendering and frame pacing are confined to the visual mode.

Two more bosses from the final genetic population also yielded 70 player wins out of 100.

| Attacks | Movement | Chromosome |
|---|---|---|
| Aimed, Burst, Cross | Vertical | `00010010101010111000101101001011` |
| Fan, Spiral, Burst | Vertical | `10000101100111110000101111001101` |

## Run the genetic algorithm

Start with a short run to verify setup. Each generation prints its best and mean fitness and the cumulative number of evaluated chromosomes. The final output lists the last generation's chromosomes, their fitness, and bot wins.

```text
python -m src.evolution.genetic_algorithm --population 8 --generations 3 --elite-count 2 --seed 42 --workers 4 --unique-population
```

Reproduce the final genetic run with the following command. The 30 generations include the initial random population.

```text
python -m src.evolution.genetic_algorithm --population 50 --generations 30 --elite-count 3 --seed 42 --workers 12 --unique-population --no-final-mutation
```

| Setting | Final run |
|---|---|
| Selection | Each parent wins a tournament of 3 candidates |
| Elitism | Copy the top 3 individuals directly into the next generation |
| Crossover | Every mating uses one uniformly selected boundary between genes |
| Mutation | Each offspring has a 5% chance of flipping 5 distinct random bits. The transition into generation 30 disables mutation. |
| Duplicates | Retry exact duplicate offspring. After 12 consecutive duplicates, fill the slot with a new valid random chromosome. |
| Fitness cache | Evaluate each distinct chromosome at most once per genetic run |
| Result | The 50 members of the final generation |

The experiments varied tournament size, elitism, and mutation. The final configuration uses small tournaments and few elites to limit how quickly one lineage takes over. Crossover was changed from independently swapping genes to making one cut between genes. Mutation moved from independent bit flips to one probability per offspring and a fixed number of flips. Exact chromosome uniqueness limits cloning while still allowing similar boss configurations.

### Fixed benchmark and fitness

Each candidate plays **one fight on each of the 100 permanent combat seeds (0–99)**. The same seeds, controller, and bundled weights apply to every generation, search run, and baseline. The search seed controls the search operations. Combat seeds control the boss's attack sequence and the bot's seeded decisions. A timeout counts as a boss win.

Let `w` be the number of bot wins out of 100. Fitness is `100 * w / 70` for `w <= 70` and `100 * (100 - w) / 30` for `w > 70`. The score peaks at 100 for exactly 70 bot wins and reaches zero at either extreme.

CPU workers run fights in parallel and load the model once per worker. Set `--workers 1` for serial evaluation or reduce the worker count to match your hardware. The final comparison took roughly 12–13 minutes per method with 12 workers on the development laptop.

## Hill-climbing baseline and results

The baseline uses 50 independent random starts. Each step samples a valid neighbor one bit away, evaluates all 100 fights, and keeps the change only if fitness improves. The budget includes the starting bosses and any repeated proposals, which the baseline evaluates again. The genetic run used 909 evaluations, so both methods played **90,900 fights**.

```text
python -m src.evolution.hill_climbing --runs 50 --budget 909 --seed 42 --workers 12
```

Add `--output results/hill-reproduction.json` to save the baseline's final results to a new file. The recorded [genetic run](results/ga-unique-50x30-3elites-k3-final-no-mutation-seed42.json) includes fitness by generation and the final population. The recorded [hill-climbing run](results/hill-vs-ga-50runs-90900fights-seed42.json) includes budget checkpoints and all 50 final bosses.

| Final population metric | Genetic algorithm | Hill climbing |
|---|---:|---:|
| Mean fitness | 83.87 | 63.33 |
| Best fitness | 100 | 100 |
| Individuals with 65–75 bot wins | 31 | 26 |
| Distinct configurations in that range | 28 | 26 |
| Attack-and-movement styles in that range | 7 | 24 |
| Distinct configurations with exactly 70 bot wins | 7 | 10 |

A style is an unordered set of three attacks combined with a movement pattern. Configuration counts also account for the numerical genes, ignoring projectile count when none of the selected attacks use it. The genetic algorithm had the higher final mean for search seed 42. Hill climbing found more styles near the target and more configurations at the exact target. These results describe one matched-budget comparison.

## Boss chromosome

The [decoder](src/evolution/chromosome.py) reads a 32-bit string in the order below. The values in each row start at binary zero.

| Field | Bits | Decoded values |
|---|---:|---|
| Attack slots 1, 2, and 3 | 3 each | Three distinct IDs from 0 to 7 |
| Projectile count | 4 | 1–16 |
| Projectile speed | 3 | 100, 140, 180, 220, 260, 300, 340, 380 px/s |
| Firing interval | 4 | 150, 132, 116, 102, 90, 78, 68, 60, 52, 45, 39, 34, 29, 25, 20, 15 ticks |
| Movement pattern | 2 | Zigzag, horizontal, vertical, oval |
| Movement speed | 3 | 40, 55, 70, 90, 105, 120, 135, 150 px/s |
| Boss projectile radius | 3 | 4, 4.5, 5, 5.5, 6, 6.5, 7, 8 px |
| Boss health | 4 | 40, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 105, 110, 115, 120 HP |

Attack IDs are **0 Aimed**, **1 Fan**, **2 Radial**, **3 Spiral**, **4 Burst**, **5 Cross**, **6 Wave**, and **7 Double Fan**. Aimed and Wave fire one projectile, Cross always fires four, and Double Fan fires the encoded count in each direction. The boss starts with a seeded attack choice and switches every ten seconds to one of the two other attacks. The firing interval controls both the first shot and the cadence throughout the fight.

Adding two more attacks expanded the original design to 38 bits. Removing spread, accuracy, and warning time made room for movement and a shared projectile-size gene within 32 bits. Every movement pattern uses the speed gene. The radius ranges from 4 to 8 pixels and the same radius controls collisions and on-screen size. The health cap is 120 HP, equivalent to about 30 seconds of continuous hits at the player's maximum fire rate.

Distinct attacks leave `8 × 7 × 6 × 2^23` valid encodings. The decoder rejects repeated attack IDs. Crossover repairs only the duplicated slots using unused IDs, and five-bit mutation resamples the bit positions if the result would repeat an attack.

## Hybrid player bot

The [controller](src/bot/controller.py) combines learned movement, short-range dodge assistance, and predictive aiming. Early scripted movement often dodged into another projectile or looked overly precise. Learned movement produced more human-like paths but needed help avoiding imminent hits.

- **Movement model.** A network trained from scratch on 1,157 samples from five fights by one player uses 25 inputs and a 16-unit hidden layer. Every six ticks it scores eight possible movement directions and standing still. Inputs include the player position, invulnerability, previous movement, and the four closest boss projectiles within 160 pixels. A seeded random generator samples from the scores. Two additional recorded fights were reserved for validation.
- **Dodge assistance.** The bot checks whether its proposed path risks a collision within 0.16 seconds. If needed, it considers standing still or moving in a cardinal direction.
- **Aiming.** The bot estimates the boss's velocity, leads the target partway according to projectile travel time, and adds seeded aim error. It fires at the same rate allowed for the human player.

The [bundled weights](src/bot/movement-v1.json) are sufficient to play, watch, and run every search. The bot provides a repeatable measure of difficulty for this controller. Estimating win rates for human players would require broader playtesting.

The project also includes the recording and training tools. To train another model, record separate human-controlled fights, use `--validate` for held-out recordings, and pass the new weights to `--movement-model` when watching or simulating a fight.

```text
python main.py --seed 42 --record results/demonstrations/example.jsonl
python -m src.bot.train_movement --help
```

## Tests

```text
python -m unittest discover -v
```
