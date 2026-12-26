> Historical plan: retained for rationale and earlier implementation detail. For current status and release obligations, use [current state](current-state.md), [release scope](release-scope.md) and the [completion checklist](product-completion-checklist.md). Old checkmarks and counts are not current acceptance evidence.

**BIG BROTHER SIMULATION**

Step-by-Step Implementation Game Plan

*From Empty Folder to Complete Simulation*

For use with VSCode + Codex

**Starting point: An empty folder named bb-sim/**

Every file. Every command. Every validation.

Version 1.0 | March 2026

Table of Contents

**Section 0: Prerequisites & Environment Setup (DONE)**

**Section 1: Code Architecture & Extensibility Conventions (DONE)**

**Section 2: Project Scaffolding & Folder Structure (DONE)**

**Section 3: SQLite Database Schema & Migrations (DONE)**

**Section 4: Core Data Models (Python Classes) (DONE)**

**Section 5: Houseguest Generation System (DONE)**

**Section 6: The Probability Engine (DONE)**

**Section 7: Attribute System Implementation (DONE)**

**Section 8: 3-Scale Relationship Engine (DONE)**

**Section 9: Hidden Similarity Bonus System (DONE)**

**Section 10: Alliance Formation & Management (DONE)**

**Section 11: Competition System & Resolution (DONE)**

**Section 12: Nomination & Veto Logic (DONE)**

**Section 13: Voting Engine (Probability-Based) (DONE)**

**Section 14: Temporary Modifier System (DONE)**

**Section 15: Daily Social Simulation (DONE)**

**Section 16: Weekly Game Loop (Orchestrator) (DONE)**

**Section 17: Template Narrative Engine (DONE)**

**Section 18: Season Manager & Configuration (DONE)**

**Section 19: Terminal Interface (CLI Runner) (DONE)**

**Section 20: Full Season Integration Test (DONE)**

**Section 21: FastAPI Backend Setup (DONE)**

**Section 22: REST API Endpoints (DONE)**

**Section 23: WebSocket Event Stream (DONE)**

**Section 24: React Project Scaffolding (DONE)**

**Section 25: Spinning Wheel Component (DONE)**

**Section 26: Dashboard Layout & Core Panels (DONE)**

**Section 27: Relationship Web Visualization (DONE)**

**Section 28: Producer Mode Panel (DONE)**

**Section 29: Simulation Pacing Controls (DONE)**

**Section 30: Twist System Implementation (DONE)**

**Section 31: End-to-End Integration Test (DONE)**

**Section 32: LLM Narrative Integration — Intentionally Omitted** *(AI-driven narration was evaluated and removed from scope. Template-based narrative in Section 17 is the final approach.)*

**Section 33: Final Polish & Deployment (DONE)**

**Section 34: Global Houseguest Pool & Persistent Roster (DONE)**

**Section 35: Veteran Returnee Reputation & Threat System (DONE)**

**Section 36: Between-Season Relationship Decay & Showmance Resolution (DONE)**

**Section 37: Mortality System (DONE)**

**Section 38: Updated Season Creation Flow & Archive UI (DONE)**

**Section 39: Reliability, Reproducibility & Hardening (DONE)**

**SECTION 0 --- Prerequisites & Environment Setup**

*Install everything before writing a single line of code*

Before touching the bb-sim/ folder, ensure your development environment has all required tools installed and configured.

0.1 Required Software

- [x] 1. **Python 3.11 or higher:** The simulation engine runs on Python. Verify with: python --version or python3 --version. If not installed, download from python.org or use pyenv.

- [x] 2. **Node.js 18+ and npm:** Required for the React frontend. Verify with: node --version and npm --version. Install via nvm (recommended) or nodejs.org.

- [x] 3. **SQLite3:** Usually pre-installed on macOS/Linux. Verify with: sqlite3 --version. On Windows, download from sqlite.org.

- [x] 4. **VSCode:** Your primary IDE. Install the Python extension, ESLint, Prettier, and Tailwind CSS IntelliSense.

- [x] 5. **Codex CLI:** Install Codex per OpenAI's documentation. This will be your AI pair programmer for implementation.

- [x] 6. **Git:** Version control. Verify with: git --version.

0.2 Python Package Manager

We will use pip with a virtual environment. Alternatively, you can use Poetry or uv if you prefer. This guide assumes pip + venv.

0.3 API Keys

-   **OpenAI API Key:** Required for Phase 6 (LLM integration). Not needed until then, but obtain one now from platform.openai.com so you are not blocked later.

+-----------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                          |
|                                                                       |
| *Do not proceed to the next section until ALL of the following pass:* |
|                                                                       |
| > [x] python --version returns 3.11+                                   |
| >                                                                     |
| > [x] node --version returns 18+                                       |
| >                                                                     |
| > [x] npm --version returns a valid version                            |
| >                                                                     |
| > [x] sqlite3 --version returns a valid version                        |
| >                                                                     |
| > [x] git --version returns a valid version                            |
| >                                                                     |
| > [x] VSCode opens with Python extension installed                      |
| >                                                                     |
| > [x] Codex is installed and accessible                                 |
+-----------------------------------------------------------------------+

**SECTION 1 --- Code Architecture & Extensibility Conventions**

*The rules that make this codebase easy to expand for years to come*

> This section does not produce any code files. It establishes the architectural patterns and conventions that EVERY subsequent section must follow. Read this before writing a single line. When in doubt about how to structure something, return to this section. These conventions exist so that adding a new competition type, a new archetype, a new twist, a new relationship mechanic, or an entirely new game system never requires rewriting existing code -- only adding new code alongside it.

1.1 The Core Principle: Open for Extension, Closed for Modification

Every system in this project should be built so that new features are added by writing new code, not by editing existing code. When you want to add a 7th competition category, you should be adding a new entry to a configuration dict -- not rewriting the competition resolver. When you want a new twist, you write a new class that implements an interface -- not modifying the weekly loop.

This principle applies everywhere: competition types, archetypes, twists, event types, narrative templates, relationship modifiers, mortality tiers, and UI panels.

1.2 Pattern: Registry / Config-Driven Design

The most important pattern in this codebase. Instead of hardcoding options inside functions, define them in configuration structures (dicts, enums, JSON files) that the functions read from.

**Example -- Competition categories:** Don't write `if category == "endurance": weights = {...} elif category == "physical": weights = {...}`. Instead, define a `COMPETITION_CONFIGS` dict that maps each category to its attribute weights, and write the resolver to read from that dict generically. Adding a new competition type means adding one entry to the dict.

**Example -- Archetypes:** Don't hardcode archetype attribute ranges inside the generator function. Define each archetype as a data structure (dict or dataclass) in `archetypes.py`. The generator reads from the archetype definition generically. Adding a new archetype means adding one definition.

**Example -- Twists:** Don't write twist logic inside the weekly loop with if/else branches. Define a Twist base class with an interface (`activate`, `resolve`, `get_description`). Each twist is its own class implementing that interface. The weekly loop checks for active twists and delegates to them. Adding a new twist means creating one new file.

**Example -- Event types:** Don't write separate handlers for each event type inline. Define an `EVENT_TYPE` enum and a `MODIFIER_TRIGGERS` dict that maps event types to their modifier effects. The modifier system reads from this dict. Adding a new event type that triggers modifiers means adding one entry.

**Apply this pattern to every system.** If you find yourself writing an if/elif chain with more than 2-3 branches for different "types" of something, that's a signal to refactor into a registry/config pattern.

1.3 Pattern: Separation of Concerns by Layer

The codebase has four distinct layers. Code in each layer should only depend on layers below it, never above.

**Layer 1 -- Data Models (backend/app/models/):** Pure data structures. No business logic, no database calls, no API awareness. These define WHAT things are.

**Layer 2 -- Engine (backend/app/engine/):** Business logic and simulation rules. Depends on Models. No database calls directly -- receives data and returns results. No awareness of FastAPI, HTTP, or WebSockets. These define HOW things work.

**Layer 3 -- Database (backend/db/):** Persistence. Reads from and writes to SQLite. Translates between database rows and Model objects. No business logic -- just store and retrieve.

**Layer 4 -- API (backend/app/api/):** HTTP endpoints and WebSocket handlers. Orchestrates calls between Engine and Database layers. No business logic of its own -- it's a thin translation layer between the frontend and the engine.

**Why this matters for extensibility:** When you add a new feature (say, a "Luxury Competition" type), you only touch Layer 2 (add the config entry in the engine) and maybe Layer 1 (if it needs a new model field). The database and API layers don't change at all. If you need a new API endpoint, you add it in Layer 4 without touching the engine.

1.4 Pattern: Consistent Function Signatures

Every major engine function should follow a predictable pattern so that Codex and future-you can work with them without re-reading their internals every time.

**Probability-driven functions** always return a result object containing: the outcome, the full probability distribution, and the roll value. Never just return the winner -- always return the math that led to the decision.

**Relationship-modifying functions** always accept the current relationship state and return the delta (change), not the new absolute value. The caller applies the delta. This makes it easy to log changes, apply caps, and stack multiple effects.

**Event-generating functions** always return a list of Event objects. The caller persists them. Never persist events inside engine functions -- that couples the engine to the database layer.

**Configuration-accepting functions** always accept their options as a dict or config object, not as individual parameters. When the config grows (and it will), the function signature doesn't change.

1.5 Pattern: Everything is Logged and Traceable

Every probability roll, every relationship change, every modifier application, every decision point should produce a traceable log entry. This means:

-   Every competition stores its full probability distribution, not just the winner
-   Every vote stores the voter's probability of voting each way, not just their final vote
-   Every relationship change stores the delta and the source event that caused it
-   Every modifier stores the event that created it

This is not just for debugging -- it's what powers the Season Archive, the key moments detector, and the "why did this happen" explanations in the UI. It also makes it easy to add new analytics features later, because the data is already captured.

1.6 Pattern: Enums and Constants Over Magic Strings

Never use raw strings like `"endurance"` or `"evicted"` in business logic. Always use enums (`CompetitionCategory.ENDURANCE`, `HouseguestStatus.EVICTED`). This gives you autocomplete, catches typos at import time instead of runtime, and makes renaming safe.

Define all enums in the Models layer. Define all numeric constants (modifier magnitudes, decay rates, probability floors, age thresholds) as named constants in a `constants.py` file in the engine layer. Never hardcode numbers inside functions.

1.7 Pattern: JSON Data Files for Content, Python for Logic

Anything that is "content" -- names, hometowns, occupations, narrative templates, archetype definitions, competition flavor text -- lives in JSON files in the `data/` directory. Anything that is "logic" -- probability calculations, relationship drift formulas, modifier decay -- lives in Python.

This separation means you can expand the content (add 50 more narrative templates, add 20 new occupations, add 3 new archetypes) by editing JSON files without touching any Python. And you can tune the logic (adjust probability floors, change decay rates) by editing Python constants without touching any content.

1.8 Pattern: Defensive Coding for Probability Systems

Because everything is probability-driven, edge cases are inevitable. Build defensively:

-   Always clamp attribute values to 1-100 after applying modifiers
-   Always verify probability distributions sum to 1.0 before rolling
-   Always enforce the minimum probability floor -- no participant should ever have 0% chance
-   Always handle the case where a probability roll produces a tie or lands exactly on a boundary
-   Always seed random number generators explicitly -- never use the global random state

1.9 File Naming and Organization Convention

Follow these consistently across the entire project:

-   **One concern per file.** `competitions.py` handles competition resolution. `voting.py` handles vote calculation. Don't combine them.
-   **Engine files mirror the game systems.** If the roadmap has a section for it, the engine has a file for it.
-   **Test files mirror source files.** `test_probability.py` tests `probability.py`. `test_competitions.py` tests `competitions.py`.
-   **Data files are named by content type.** `names.json`, `hometowns.json`, `templates/competition.json`.
-   **No file should exceed ~400 lines.** If it does, it's doing too much -- split it.

1.10 Documentation Convention

Every engine function gets a docstring with:

-   One sentence describing what it does
-   The parameters and their types
-   What it returns
-   Any side effects (if it creates events, modifies relationships, etc.)

This is not bureaucratic overhead -- it's what allows Codex to understand the function's purpose when working on a different part of the codebase months later.

---

**THE FOLLOWING SUBSECTIONS (1.11-1.25) ARE DIRECT INSTRUCTIONS FOR THE CODING AI. Follow these when writing every file in this project.**

---

1.11 Type Hints on Everything

Every function signature must include full Python type hints -- parameter types, return types, and generic types where applicable. This is non-negotiable. Type hints serve as living documentation, catch bugs before runtime, and allow mypy to verify correctness across the entire codebase.

Rules:
-   Every function parameter has a type annotation
-   Every function has a return type annotation (use `-> None` explicitly when nothing is returned)
-   Use `Optional[X]` when a value can be None, never leave it implicit
-   Use `list[X]`, `dict[X, Y]`, `tuple[X, Y]` with specific inner types -- never bare `list` or `dict`
-   For complex types used in multiple places, define type aliases at the top of the file (e.g., `ProbabilityDistribution = list[tuple[int, float]]`)
-   Pydantic models handle their own validation, but engine functions that accept raw data should validate inputs at the boundary

On the frontend (TypeScript): Define interfaces for every API response shape in `frontend/src/types/`. Never use `any` -- always type the data. Component props must have explicit interfaces.

1.12 Error Handling Strategy

Do not use bare try/except. Do not silently swallow errors. Every error should be either handled specifically or allowed to propagate with context.

Rules:
-   **Engine layer:** Raise custom exception classes (define in `backend/app/engine/exceptions.py`). Examples: `InvalidAttributeError`, `SeasonNotActiveError`, `ProbabilityDistributionError`, `InsufficientHouseguestsError`. These carry context about what went wrong and why.
-   **Database layer:** Catch `sqlite3` exceptions and re-raise as custom DB exceptions with the query context attached. Never let raw SQL errors leak to the API layer.
-   **API layer:** Catch custom exceptions and translate them to appropriate HTTP status codes with clear error messages. Use FastAPI exception handlers. 400 for bad input, 404 for not found, 409 for state conflicts (e.g., advancing a completed season), 500 for unexpected failures.
-   **Frontend:** Every API call should have error handling. Display user-friendly error messages. Never show raw stack traces.
-   **Probability engine specifically:** If a probability distribution does not sum to 1.0 (within tolerance), raise `ProbabilityDistributionError` immediately -- do not silently proceed with bad math. If any participant has a negative raw score, raise immediately. These are critical invariant violations.

1.13 Immutability and Side-Effect Discipline

Functions should be predictable. Given the same inputs, they should produce the same outputs without secretly changing things.

Rules:
-   **Engine functions must not modify their input arguments.** If a function receives a Houseguest object and needs to compute something, it should read from it and return a new result -- not mutate the object in place. If modification is the explicit purpose of the function (like `apply_modifier`), that must be stated in the function name and docstring.
-   **Never modify a list or dict that was passed as a parameter** unless the function's explicit purpose is mutation. Create copies when needed.
-   **Separate query functions from command functions.** A function named `get_X` or `calculate_X` should never write to the database or change state. A function named `apply_X`, `update_X`, or `create_X` is expected to change state. Never mix reading and writing in a single function unless clearly named (e.g., `process_eviction` which both calculates and persists).
-   **The probability engine must be completely pure** -- it takes numbers in and returns numbers out. No database access, no state mutation, no side effects whatsoever. This makes it trivially testable and fully deterministic when seeded.

1.14 Dependency Injection Over Global State

Functions should receive their dependencies as parameters, not reach out to global variables or singletons.

Rules:
-   **The database connection is never imported directly by engine functions.** Instead, the API layer (or CLI runner) fetches data from the database, passes it to the engine function as parameters, receives the result, and writes it back to the database. The engine never knows the database exists.
-   **The RNG (random number generator) is always passed in** -- never use Python's global `random` module in the engine. Always accept a `random.Random` instance as a parameter (or use the season's seeded RNG). This is what makes reproducibility work.
-   **Configuration values are passed in, not imported from a global config.** If a function needs to know the minimum probability floor, it receives it as a parameter with a default value -- it does not import it from a config file.
-   **On the frontend:** API service functions are injected into components via hooks or stores, never imported directly inside component logic.

1.15 The Single Responsibility Rule for Functions

Every function does exactly one thing. If a function name needs the word "and" to describe it, it's doing too much.

Rules:
-   `calculate_vote_probability` calculates the probability. It does not cast the vote, log the event, or update the relationship.
-   `cast_vote` uses the probability to make the roll. It does not calculate the probability -- it receives it.
-   `log_vote_event` persists the vote to the database. It does not calculate or cast anything.
-   The orchestrator (weekly loop) calls them in sequence. Each function is independently testable.
-   **Maximum function length: ~40 lines.** If a function exceeds this, it's likely doing too much. Extract sub-steps into helper functions with clear names.

1.16 Naming Conventions

Naming is not cosmetic -- it is the primary documentation layer. Code should read like a sentence.

Rules:
-   **Functions:** verb_noun pattern. `calculate_vote_probability`, `resolve_competition`, `apply_modifier`, `check_alliance_secrecy`. Never vague names like `process`, `handle`, `do_stuff`, `run`.
-   **Variables:** descriptive nouns. `nominee_a_threat_score`, not `x` or `score1`. `active_houseguests`, not `hgs`. Avoid abbreviations except universally understood ones (id, url, db).
-   **Booleans:** always phrased as a yes/no question. `is_active`, `has_veto`, `was_blindsided`, `can_compete`. Never `active` (ambiguous -- is it a flag or a count).
-   **Constants:** UPPER_SNAKE_CASE. `MIN_PROBABILITY_FLOOR`, `MAX_ATTRIBUTE_VALUE`, `DEFAULT_HOUSEGUEST_COUNT`.
-   **Enums:** PascalCase class, UPPER_SNAKE_CASE members. `CompetitionCategory.ENDURANCE`.
-   **Files:** snake_case. `probability.py`, `weekly_loop.py`, `routes_season.py`.
-   **React components:** PascalCase files and component names. `SpinningWheel.tsx`, `HouseguestCard.tsx`.
-   **CSS classes:** Tailwind utilities only -- no custom class names unless absolutely necessary.

1.17 Testing Strategy and Conventions

Every engine module gets a corresponding test file. Tests are not an afterthought -- they are written alongside the implementation code, not after.

Rules:
-   **Test file naming:** `test_<module_name>.py` in `backend/tests/`.
-   **Test function naming:** `test_<what_it_tests>_<expected_behavior>`. Example: `test_resolve_competition_winner_has_highest_probability`, `test_vote_probability_sums_to_one`, `test_modifier_decays_to_zero_after_duration`.
-   **Every probability function gets a statistical test:** Run the function 10,000 times with fixed inputs and verify the outcome distribution matches the expected probabilities within a 2-3% tolerance. This is critical -- it validates that the math works at scale, not just for one roll.
-   **Every relationship function gets a boundary test:** Test at the extremes (-100, 0, +100), verify clamping works, verify asymmetry is maintained.
-   **Every engine function gets at least:** One happy-path test, one edge-case test, one test with extreme/boundary inputs.
-   **Test isolation:** Each test creates its own data. Tests must not depend on each other or on database state from a previous test. Use fresh in-memory data for unit tests.
-   **Integration tests** (like test_season.py) can use a temporary SQLite database that is created and destroyed per test run.
-   **Frontend:** Component tests with React Testing Library for critical UI components (SpinningWheel, HouseguestCard, SimulationControls). No need to test every component -- focus on interactive and stateful ones.

1.18 Constants and Magic Numbers

No raw numbers inside function bodies. Every numeric value that controls game behavior must be a named constant.

Rules:
-   Create `backend/app/engine/constants.py` as the single source of truth for all game balance values.
-   Categories of constants to define: attribute bounds (MIN_ATTRIBUTE = 1, MAX_ATTRIBUTE = 100), probability floors (MIN_COMPETITION_FLOOR = 0.03), modifier magnitudes (BLINDSIDE_COMPOSURE_PENALTY_MIN = -10, BLINDSIDE_COMPOSURE_PENALTY_MAX = -20), decay rates (BASE_RELATIONSHIP_DECAY_PER_YEAR = 0.20), age thresholds (AGE_DECLINE_START = 30, AGE_DECLINE_MODERATE = 40), mortality rates, reputation modifiers, etc.
-   When a value appears in a calculation, it must reference a constant, not a literal number. This means that tuning the game balance is a matter of editing one file -- not hunting through dozens of functions for hardcoded numbers.
-   On the frontend: UI timing constants (wheel spin duration, animation delays, auto-advance interval) go in a `frontend/src/utils/constants.ts` file.

1.19 Data Validation at Boundaries

Validate data when it crosses a boundary (API -> Engine, Database -> Engine, User Input -> API). Never validate in the middle of a calculation -- that means the boundary let bad data through.

Rules:
-   **API layer:** Use Pydantic models for all request/response schemas. Pydantic validates automatically on deserialization. If a request has `houseguest_count: -5`, Pydantic rejects it before the engine ever sees it.
-   **Database -> Engine:** When loading data from SQLite, validate it conforms to expected types and ranges before passing to engine functions. Use a lightweight validation step in the queries layer.
-   **Engine functions:** By the time data reaches an engine function, it should already be validated. Engine functions can assert invariants (e.g., `assert 0 <= probability <= 1`) as a safety net, but these should never trigger in normal operation -- they are bug detectors, not validators.
-   **Frontend -> API:** Validate form inputs before sending to the API. Show inline validation errors. But never trust frontend validation alone -- the API validates independently.

1.20 Async Awareness

The FastAPI backend is async. The simulation engine is synchronous. These must coexist cleanly.

Rules:
-   **Engine functions are all synchronous.** No `async def` in the engine layer. The engine is pure computation -- it doesn't wait for I/O.
-   **Database functions use aiosqlite** for async database access in the API layer. When the API needs to call the engine, it: (1) async-fetches data from the database, (2) synchronously calls the engine function, (3) async-writes the result back to the database.
-   **For long-running operations** (like simulating a full season), use `asyncio.to_thread()` to run the synchronous engine code in a thread pool without blocking the event loop. This keeps the WebSocket responsive while a simulation runs.
-   **WebSocket handlers are async.** Event callbacks from the engine are queued and dispatched asynchronously to connected clients.
-   **Frontend:** All API calls are async (Axios returns promises). Use React hooks (`useEffect`, custom hooks) for data fetching. Never block the render thread.

1.21 Git Workflow and Commit Discipline

Every section in this game plan ends with "git commit this section." Follow a consistent commit practice.

Rules:
-   **Commit messages:** Use conventional format: `feat: add probability engine`, `fix: clamp attribute values at boundaries`, `test: add statistical validation for competition resolver`, `refactor: extract archetype config to JSON`.
-   **Commit granularity:** One commit per logical unit of work. Not one giant commit per section -- break sections into 2-5 commits. Example for Section 6 (Probability Engine): commit 1 = `feat: add probability distribution calculator`, commit 2 = `feat: add weighted random selector`, commit 3 = `test: add statistical distribution tests`, commit 4 = `feat: add context weight configurations`.
-   **Never commit broken code.** Every commit should pass all existing tests. If you're mid-feature and tests fail, stash or continue -- don't commit a broken state.
-   **Branch strategy:** Work on `main` for now (single developer). If experimenting with something risky (e.g., alternative probability formula), create a branch, test it, merge or discard.

1.22 Performance Awareness

This simulation will process thousands of probability rolls per season. Write efficient code from the start rather than optimizing later.

Rules:
-   **Avoid N+1 patterns in database queries.** When loading houseguests for a competition, fetch all their attributes in one query (JOIN), not one query per houseguest. The queries layer should offer batch-fetch functions.
-   **Cache expensive computations within a single function call.** If you calculate the same houseguest's effective attributes twice in the same function, calculate once and store the result.
-   **Avoid creating unnecessary objects in tight loops.** The probability engine's resolve_outcome may be called thousands of times in a fast-sim. Do not allocate new lists or dicts inside it if you can reuse them.
-   **Prefer list comprehensions and generator expressions** over for-loops with `.append()` for building result lists.
-   **SQLite performance:** Use transactions (BEGIN/COMMIT) when writing multiple rows. Use indexes on frequently queried columns (houseguest_id, season_id, week_id). Use WAL journal mode for concurrent read/write.
-   **Frontend:** Virtualize long lists (use react-window or similar) for the Diary Room feed and roster browser when they exceed ~100 items. Memoize expensive D3 calculations in the relationship web.

1.23 Logging Strategy

Structured logging throughout the backend for debugging and operational visibility.

Rules:
-   Use Python's built-in `logging` module. Create a logger per module: `logger = logging.getLogger(__name__)`.
-   **Log levels:** DEBUG for detailed calculation traces (probability distributions, relationship deltas). INFO for major game events (competition resolved, houseguest evicted, alliance formed). WARNING for recoverable issues (LLM API timeout, falling back to template). ERROR for failures that affect correctness.
-   **Never use print() for debugging.** Always use the logger. Print statements get left in; log statements can be filtered by level.
-   **Log the probability context for every major decision.** When an HoH makes nominations, log the probability distribution over all possible nominees. When a vote is cast, log the voter's probability of each option. This is invaluable for debugging "why did the simulation do that" questions.
-   **On the frontend:** Use `console.error` for actual errors, `console.warn` for unexpected states. Remove or guard `console.log` before committing.

1.24 Environment-Specific Configuration

The application should behave differently in development, testing, and production without code changes.

Rules:
-   **All environment-specific values live in .env** and are loaded via python-dotenv. Never hardcode hostnames, ports, API keys, or file paths.
-   **Define a config class** in `backend/app/config.py` that reads from .env and provides typed attributes with sensible defaults. Every module imports from this config, never from os.environ directly.
-   **Testing uses an in-memory SQLite database** (`:memory:`) or a temporary file, never the real database. The config class should support a `TESTING=true` override that swaps the database path.
-   **Frontend:** API base URL comes from an environment variable (REACT_APP_API_URL or VITE_API_URL), not a hardcoded string.

1.25 Code Review Checklist for Every File

Before considering any file complete, verify it passes this checklist:

-   All functions have type hints on parameters and return types
-   All functions have a docstring
-   No magic numbers -- all numeric values reference named constants
-   No bare try/except -- all error handling is specific
-   No global state mutation -- dependencies are passed in as parameters
-   No raw strings for types/categories -- enums are used
-   The file does one thing (single responsibility)
-   The file is under 400 lines
-   Corresponding test file exists with at least happy-path and edge-case tests
-   All tests pass after the changes

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *This section has no code to test. Instead, verify understanding:*                                         |
|                                                                                                            |
| > [x] You can explain the registry/config pattern and give an example of where it applies                    |
| >                                                                                                          |
| > [x] You understand the 4-layer dependency rule (Models <- Engine <- Database <- API)                         |
| >                                                                                                          |
| > [x] You understand why engine functions return deltas and result objects, not just outcomes                 |
| >                                                                                                          |
| > [x] You understand why content (JSON) and logic (Python) are separated                                     |
| >                                                                                                          |
| > [x] You understand that the probability engine must be pure - no side effects, no database, no global state |
| >                                                                                                          |
| > [x] You understand the error handling strategy: custom exceptions in Engine, HTTP codes in API              |
| >                                                                                                          |
| > [x] You understand that the RNG is always injected, never global - this enables reproducibility             |
| >                                                                                                          |
| > [x] You understand the testing requirement: statistical tests for probability, boundary tests for relationships |
| >                                                                                                          |
| > [x] You will apply the Code Review Checklist (1.25) to every file before committing                        |
| >                                                                                                          |
| > [x] When using Codex, include Section 1 in full as context for every coding session                        |
+------------------------------------------------------------------------------------------------------------+
**SECTION 1 STATUS:** [x] Complete - all Section 1 validation checklist items were reviewed and confirmed.


**SECTION 2 --- Project Scaffolding & Folder Structure**

*Create the skeleton that everything attaches to*

> *Starting point: You have an empty folder called bb-sim/ and nothing else.*

2.1 Initialize the Repository

- [x] 1. **Navigate into your project folder:** cd bb-sim

- [x] 2. **Initialize git:** git init

- [x] 3. **Create the Python virtual environment:** python -m venv venv

- [x] 4. **Activate the virtual environment:** On macOS/Linux: source venv/bin/activate. On Windows: venv\\Scripts\\activate

- [x] 5. **Create .gitignore:** Add entries for venv/, \_\_pycache\_\_/, \*.pyc, .env, \*.db, node_modules/, dist/, .DS_Store

2.2 Create the Full Directory Structure

Create every directory now, even ones that will be empty initially. This gives you and Codex the full map of where everything lives.

> bb-sim/
>
> |-- backend/
>
> | |-- app/
>
> | | |-- \_\_init\_\_.py
>
> | | |-- main.py \# FastAPI entry point
>
> | | |-- config.py \# App configuration
>
> | | |-- database.py \# SQLite connection manager
>
> | | |-- models/ \# Pydantic models & data classes
>
> | | | |-- \_\_init\_\_.py
>
> | | | |-- houseguest.py
>
> | | | |-- attributes.py
>
> | | | |-- relationship.py
>
> | | | |-- alliance.py
>
> | | | |-- competition.py
>
> | | | |-- week.py
>
> | | | |-- modifier.py
>
> | | | |-- season.py
>
> | | | |-- event.py
>
> | | |-- engine/ \# Core simulation logic
>
> | | | |-- \_\_init\_\_.py
>
> | | | |-- probability.py \# THE probability engine
>
> | | | |-- attributes.py \# Attribute calculations
>
> | | | |-- relationships.py \# 3-scale relationship logic
>
> | | | |-- similarity.py \# Hidden similarity bonuses
>
> | | | |-- alliances.py \# Alliance formation/management
>
> | | | |-- competitions.py \# Competition resolution
>
> | | | |-- nominations.py \# Nomination & veto logic
>
> | | | |-- voting.py \# Vote calculation
>
> | | | |-- modifiers.py \# Temporary modifier system
>
> | | | |-- social.py \# Daily social simulation
>
> | | | |-- weekly_loop.py \# Week orchestrator
>
> | | | |-- season_manager.py \# Season lifecycle
>
> | | | |-- narrative.py \# Template narrative engine
>
> | | |-- generation/ \# Houseguest generation
>
> | | | |-- \_\_init\_\_.py
>
> | | | |-- archetypes.py \# Archetype definitions
>
> | | | |-- demographics.py \# Name, hometown, age, job gen
>
> | | | |-- generator.py \# Main HG generator
>
> | | |-- api/ \# FastAPI routes
>
> | | | |-- \_\_init\_\_.py
>
> | | | |-- routes_season.py
>
> | | | |-- routes_houseguest.py
>
> | | | |-- routes_competition.py
>
> | | | |-- routes_relationship.py
>
> | | | |-- routes_producer.py
>
> | | | |-- websocket.py \# WebSocket event stream
>
> | | |-- llm/ \# LLM integration (Phase 6)
>
> | | | |-- \_\_init\_\_.py
>
> | | | |-- client.py \# OpenAI API client
>
> | | | |-- prompts.py \# Prompt templates
>
> | | | |-- narrative_llm.py \# LLM narrative generator
>
> | | |-- db/ \# Database layer
>
> | | |-- \_\_init\_\_.py
>
> | | |-- schema.sql \# Full DDL
>
> | | |-- migrations.py \# Schema setup & migrations
>
> | | |-- queries.py \# DB read/write functions
>
> | |-- tests/
>
> | | |-- \_\_init\_\_.py
>
> | | |-- test_probability.py
>
> | | |-- test_attributes.py
>
> | | |-- test_relationships.py
>
> | | |-- test_competitions.py
>
> | | |-- test_voting.py
>
> | | |-- test_weekly_loop.py
>
> | | |-- test_season.py
>
> | |-- requirements.txt
>
> | |-- run.py \# CLI entry point
>
> |-- frontend/
>
> | |-- (React project --- created in Section 23)
>
> |-- data/
>
> | |-- names.json \# Name pools
>
> | |-- hometowns.json \# City/state data
>
> | |-- occupations.json \# Job categories
>
> | |-- templates/ \# Narrative templates
>
> | |-- competition.json
>
> | |-- nomination.json
>
> | |-- eviction.json
>
> | |-- diary_room.json
>
> | |-- social.json
>
> |-- .env \# Environment variables
>
> |-- .gitignore
>
> |-- README.md

2.3 Create requirements.txt

Install core Python dependencies:

> \# backend/requirements.txt
>
> fastapi\>=0.104.0
>
> uvicorn\[standard\]\>=0.24.0
>
> pydantic\>=2.5.0
>
> python-dotenv\>=1.0.0
>
> aiosqlite\>=0.19.0
>
> websockets\>=12.0
>
> pytest\>=7.4.0
>
> pytest-asyncio\>=0.21.0
>
> httpx\>=0.25.0
>
> openai\>=1.0.0

**Run: pip install -r backend/requirements.txt**

2.4 Create Placeholder \_\_init\_\_.py Files

Create an empty \_\_init\_\_.py in every Python package directory listed above. This makes them importable. You can do this quickly with a shell command:

> find backend -type d -exec touch {}/\_\_init\_\_.py \\;

2.5 Create .env File

> \# .env
>
> DATABASE_PATH=data/bb_sim.db
>
> OPENAI_API_KEY=your-key-here \# Not needed until Phase 6
>
> LOG_LEVEL=INFO

2.6 Initial Git Commit

> git add .
>
> git commit -m \"Initial project scaffolding\"

+----------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                           |
|                                                                                        |
| *Do not proceed to the next section until ALL of the following pass:*                  |
|                                                                                        |
| > [x] The full directory tree from 1.2 exists with all folders created                   |
| >                                                                                      |
| > [x] python -c "import fastapi; print(fastapi.__version__)" runs without error    |
| >                                                                                      |
| > [x] All __init__.py files exist in every Python package directory                  |
| >                                                                                      |
| > [x] .gitignore exists and includes venv/, __pycache__/, *.db, node_modules/       |
| >                                                                                      |
| > [x] .env file exists with DATABASE_PATH set                                            |
| >                                                                                      |
| > [x] git log shows one commit                                                           |
| >                                                                                      |
| > [x] Running 'tree backend' (or equivalent) shows the full structure matches the plan |
+----------------------------------------------------------------------------------------+
**SECTION 2 STATUS:** [x] Complete - all Section 2 scaffolding and validation items were implemented and verified.


**SECTION 3 --- SQLite Database Schema & Migrations**

*The persistent memory of the entire simulation*

3.1 Create schema.sql

Write the full DDL in backend/db/schema.sql. This is the single source of truth for the database structure. Every table must be created in dependency order (tables that are referenced by foreign keys must be created first).

Tables to Create (in order)

- [x] 1. **seasons:** id (INTEGER PRIMARY KEY), name (TEXT), status (TEXT: setup/active/complete), houseguest_count (INTEGER), current_week (INTEGER DEFAULT 0), config_json (TEXT for storing season parameters as JSON), created_at (TIMESTAMP), updated_at (TIMESTAMP).

- [x] 2. **houseguests:** id (INTEGER PK), season_id (FK -> seasons), name (TEXT), age (INTEGER), hometown (TEXT), occupation (TEXT), archetype (TEXT), status (TEXT: active/evicted/jury), eviction_week (INTEGER NULL), finish_position (INTEGER NULL), created_at (TIMESTAMP).

- [x] 3. **attributes:** id (INTEGER PK), houseguest_id (FK -> houseguests), stat_name (TEXT), base_value (INTEGER), current_value (REAL). Add a UNIQUE constraint on (houseguest_id, stat_name). All 18 stats from the roadmap: strength, endurance, agility, stamina, intelligence, memory, creativity, focus, charisma, persuasion, deceptiveness, perceptiveness, empathy, game_awareness, adaptability, risk_tolerance, loyalty, composure.

- [x] 4. **relationships:** id (INTEGER PK), season_id (FK), houseguest_a_id (FK), houseguest_b_id (FK), personal_affinity (REAL DEFAULT 0), strategic_assessment (REAL DEFAULT 0), trust (REAL DEFAULT 0), updated_at (TIMESTAMP). UNIQUE on (houseguest_a_id, houseguest_b_id). These are ASYMMETRIC---A's view of B is a different row from B's view of A.

- [x] 5. **similarity_bonuses:** id (INTEGER PK), houseguest_a_id (FK), houseguest_b_id (FK), hometown_bonus (REAL DEFAULT 0), age_bonus (REAL DEFAULT 0), occupation_bonus (REAL DEFAULT 0), interest_bonus (REAL DEFAULT 0), total_bonus (REAL DEFAULT 0). UNIQUE on (houseguest_a_id, houseguest_b_id). These are SYMMETRIC---only store one row per pair, always with smaller ID first.

- [x] 6. **alliances:** id (INTEGER PK), season_id (FK), name (TEXT), formation_week (INTEGER), strength (REAL), secrecy (REAL), status (TEXT: active/dissolved), dissolved_week (INTEGER NULL).

- [x] 7. **alliance_members:** id (INTEGER PK), alliance_id (FK -> alliances), houseguest_id (FK), joined_week (INTEGER), left_week (INTEGER NULL), role (TEXT: member/leader).

- [x] 8. **weeks:** id (INTEGER PK), season_id (FK), week_number (INTEGER), hoh_id (FK -> houseguests NULL), nominee_1_id (FK NULL), nominee_2_id (FK NULL), veto_winner_id (FK NULL), veto_used (BOOLEAN DEFAULT FALSE), replacement_nominee_id (FK NULL), evicted_id (FK NULL), is_double_eviction (BOOLEAN DEFAULT FALSE), status (TEXT: pending/active/complete).

- [x] 9. **competitions:** id (INTEGER PK), week_id (FK -> weeks), comp_type (TEXT: hoh/veto/special), category (TEXT: pure_strength/endurance/physical/obstacle/mental/skill/endurance_mental/physical_mental/social/full_blend/crapshoot), winner_id (FK -> houseguests), probability_distribution_json (TEXT), roll_value (REAL), created_at (TIMESTAMP).

- [x] 10. **competition_entries:** id (INTEGER PK), competition_id (FK), houseguest_id (FK), raw_score (REAL), probability (REAL), final_rank (INTEGER).

- [x] 11. **votes:** id (INTEGER PK), week_id (FK), voter_id (FK -> houseguests), voted_to_evict_id (FK -> houseguests), probability_evict_a (REAL), probability_evict_b (REAL), roll_value (REAL).

- [x] 12. **events:** id (INTEGER PK), season_id (FK), week_id (FK NULL), day_number (INTEGER), event_type (TEXT), description (TEXT), involved_houseguests_json (TEXT), data_json (TEXT for arbitrary event metadata), created_at (TIMESTAMP).

- [x] 13. **modifiers:** id (INTEGER PK), houseguest_id (FK), source_event_id (FK -> events NULL), stat_name (TEXT), magnitude (REAL), duration_days (INTEGER), days_remaining (INTEGER), decay_per_day (REAL), created_at (TIMESTAMP).

- [x] 14. **narrative_log:** id (INTEGER PK), event_id (FK -> events NULL), week_id (FK NULL), houseguest_id (FK NULL), narrative_type (TEXT: confessional/speech/dialogue/commentary), content (TEXT), source (TEXT: template/llm), created_at (TIMESTAMP).

- [x] 15. **jury_votes:** id (INTEGER PK), season_id (FK), juror_id (FK -> houseguests), voted_for_id (FK -> houseguests), probability_distribution_json (TEXT), roll_value (REAL).

- [x] 16. **snapshots:** id (INTEGER PK), season_id (FK), week_number (INTEGER), snapshot_blob (BLOB for serialized state), created_at (TIMESTAMP).

3.2 Create migrations.py

Write backend/db/migrations.py with a function that reads schema.sql and executes it against the SQLite database. Include:

-   **init_database(db_path):** Creates the database file if it doesn't exist. Executes all CREATE TABLE IF NOT EXISTS statements from schema.sql. Creates necessary indexes.

-   **reset_database(db_path):** Drops all tables and re-runs init. For development use only.

-   **Index creation:** Add indexes on: houseguests(season_id), attributes(houseguest_id), relationships(houseguest_a_id), relationships(houseguest_b_id), events(season_id, week_id), modifiers(houseguest_id), competitions(week_id).

3.3 Create database.py

Write backend/app/database.py with:

-   **get_db_path():** Reads DATABASE_PATH from .env. Returns the resolved path.

-   **get_connection():** Returns a sqlite3 connection with row_factory = sqlite3.Row, foreign_keys = ON, and WAL journal mode.

-   **A context manager:** For safe transaction handling (commit on success, rollback on failure).

3.4 Create queries.py

Write backend/db/queries.py with basic CRUD functions for each table. Start with insert, get_by_id, get_all_by_season, update, and delete for each table. These will be expanded as we build each engine module. For now, implement at minimum:

-   insert_season(), get_season()

-   insert_houseguest(), get_houseguest(), get_houseguests_by_season()

-   insert_attribute(), get_attributes_by_houseguest(), update_attribute()

-   insert_relationship(), get_relationship(), get_relationships_by_houseguest(), update_relationship()

-   insert_event(), get_events_by_week()

3.5 Write a Setup Script

Create a small script (or add to run.py) that initializes the database when run:

> python -c \"from backend.db.migrations import init_database; init_database(\'data/bb_sim.db\')\"

+-----------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                          |
|                                                                                                                       |
| *Do not proceed to the next section until ALL of the following pass:*                                                 |
|                                                                                                                       |
| > [x] Running the init script creates data/bb_sim.db without errors                                                     |
| >                                                                                                                     |
| > [x] sqlite3 data/bb_sim.db ".tables" shows all 16 tables listed above                                               |
| >                                                                                                                     |
| > [x] sqlite3 data/bb_sim.db ".schema houseguests" shows correct column definitions                                   |
| >                                                                                                                     |
| > [x] sqlite3 data/bb_sim.db ".schema relationships" shows personal_affinity, strategic_assessment, and trust columns |
| >                                                                                                                     |
| > [x] sqlite3 data/bb_sim.db ".schema similarity_bonuses" shows all four bonus columns                                |
| >                                                                                                                     |
| > [x] Foreign key constraints are active: PRAGMA foreign_keys returns 1                                                 |
| >                                                                                                                     |
| > [x] Running reset_database() followed by init_database() completes without errors                                     |
| >                                                                                                                     |
| > [x] insert_season() and get_season() round-trip correctly (insert, retrieve, verify fields match)                     |
| >                                                                                                                     |
| > [x] git commit this section                                                                                           |
+-----------------------------------------------------------------------------------------------------------------------+
**SECTION 3 STATUS:** [x] Complete - schema, migrations, database helpers, queries, and validation checks are all complete.

**SECTION 4 --- Core Data Models (Python Classes)**

*The in-memory representations of every game entity*

These are Pydantic models (or dataclasses) that represent game entities in Python memory. They mirror the database schema but add computed properties and validation logic.

4.1 backend/app/models/attributes.py

- [x] **Define AttributeName enum:** All 18 attribute names as an enum (STRENGTH, ENDURANCE, AGILITY, STAMINA, INTELLIGENCE, MEMORY, CREATIVITY, FOCUS, CHARISMA, PERSUASION, DECEPTIVENESS, PERCEPTIVENESS, EMPATHY, GAME_AWARENESS, ADAPTABILITY, RISK_TOLERANCE, LOYALTY, COMPOSURE).

- [x] **Define AttributeCategory enum:** PHYSICAL, MENTAL, SOCIAL, STRATEGIC.

- [x] **Define ATTRIBUTE_CATEGORIES dict:** Maps each AttributeName to its category.

- [x] **Define Attribute model:** Fields: houseguest_id, stat_name (AttributeName), base_value (int, 1-100), current_value (float). Property: effective_value that returns current_value clamped between 1 and 100.

- [x] **Define AttributeSet model:** A container holding all 18 Attribute objects for a single houseguest. Methods: get(stat_name), set_base(stat_name, value), get_physical_avg(), get_mental_avg(), get_social_avg(), get_strategic_avg().

4.2 backend/app/models/houseguest.py

- [x] **Define Houseguest model:** Fields: id, season_id, name, age, hometown, occupation, archetype, status (active/evicted/jury), eviction_week, finish_position, attributes (AttributeSet).

- [x] **Computed properties:** is_active, is_evicted, is_jury, physical_average, mental_average, social_average, strategic_average.

4.3 backend/app/models/relationship.py

- [x] **Define Relationship model:** Fields: houseguest_a_id, houseguest_b_id, personal_affinity (float, -100 to 100), strategic_assessment (float, -100 to 100), trust (float, -100 to 100).

- [x] **Computed properties:** overall_sentiment (weighted average of all three scales), is_allied (strategic_assessment \> 50), is_rival (strategic_assessment \< -50), is_trusted (trust \> 40).

- [x] **Define RelationshipNetwork model:** Holds all Relationship objects for a season. Methods: get_relationship(a_id, b_id), get_all_for_houseguest(hg_id), get_mutual_trust(a_id, b_id) which returns the average of A's trust in B and B's trust in A.

4.4 backend/app/models/alliance.py

- [x] **Define Alliance model:** Fields: id, season_id, name, formation_week, member_ids (list), strength, secrecy, integrity, fracture_risk, status.

- [x] **Computed properties:** size, is_active, is_exposed (secrecy \< threshold).

4.5 backend/app/models/competition.py

- [x] **Define CompetitionCategory enum:** PURE_STRENGTH, ENDURANCE, PHYSICAL, OBSTACLE, MENTAL, SKILL, ENDURANCE_MENTAL, PHYSICAL_MENTAL, SOCIAL, FULL_BLEND, CRAPSHOOT.

- [x] **Define CompetitionType enum:** HOH, VETO, SPECIAL.

- [x] **Define CompetitionEntry model:** Fields: houseguest_id, raw_score, probability, final_rank.

- [x] **Define Competition model:** Fields: id, week_id, comp_type, category, entries (list of CompetitionEntry), winner_id, roll_value.

4.6 Remaining Models

- [x] **week.py:** Week model with all ceremony fields, list of events, status.

- [x] **modifier.py:** Modifier model with source_event_id, stat_name, magnitude, duration, days_remaining, decay_per_day.

- [x] **event.py:** Event model with event_type enum (COMPETITION, NOMINATION, VETO_CEREMONY, EVICTION, ARGUMENT, BONDING, ALLIANCE_FORMED, ALLIANCE_DISSOLVED, BETRAYAL, DIARY_ROOM, TWIST, HAVE_NOT_SELECTION), involved_houseguests, data dict.

- [x] **season.py:** Season model with config, houseguest list, current_week, status.

+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                                                                                                 |
|                                                                                                                                                                                              |
| *Do not proceed to the next section until ALL of the following pass:*                                                                                                                        |
|                                                                                                                                                                                              |
| > [x] All model files exist and import without errors: python -c \"from backend.app.models import houseguest, attributes, relationship, alliance, competition, week, modifier, event, season\" |
| >                                                                                                                                                                                            |
| > [x] AttributeName enum has exactly 18 members                                                                                                                                                |
| >                                                                                                                                                                                            |
| > [x] Creating a Houseguest with an AttributeSet works and .physical_average returns the correct value                                                                                         |
| >                                                                                                                                                                                            |
| > [x] Creating a Relationship with personal_affinity=50, strategic_assessment=-30, trust=70 works and .overall_sentiment returns a sensible weighted average                                   |
| >                                                                                                                                                                                            |
| > [x] CompetitionCategory enum has 11 members                                                                                                                                                  |
| >                                                                                                                                                                                            |
| > [x] All enums serialize to strings correctly                                                                                                                                                 |
| >                                                                                                                                                                                            |
| > [x] git commit this section                                                                                                                                                                  |
+----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
**SECTION 4 STATUS:** [x] Complete - all core model files, behaviors, and validation checks are complete.

**SECTION 5 --- Houseguest Generation System**

*Create the cast of characters for each season*

5.1 Create Demographic Data Files

- [x] 1. **data/names.json:** Create a JSON file with two arrays: male_first_names (minimum 100 names) and female_first_names (minimum 100 names), plus last_names (minimum 200). Use diverse, realistic North American names.

- [x] 2. **data/hometowns.json:** Array of objects with fields: city, state, region (e.g., "Northeast", "West Coast", "Midwest", "South", "Canada"). Minimum 50 cities with good geographic spread.

- [x] 3. **data/occupations.json:** Array of objects with fields: title, category (e.g., "healthcare", "tech", "education", "entertainment", "blue_collar", "business", "creative", "service"). Minimum 60 occupations.

5.2 Create backend/generation/archetypes.py

Define each archetype as a Python dataclass or dict with attribute ranges:

- [x] **For each of the 6+ archetypes:** Define a dict mapping each of the 18 AttributeName enums to a tuple of (min_value, max_value). Example: CompBeast has STRENGTH: (75, 95), ENDURANCE: (70, 90), CHARISMA: (35, 55), etc.

- [x] **Add at minimum:** COMP_BEAST, MANIPULATOR, FLOATER, STRATEGIST, SOCIAL_BUTTERFLY, WILDCARD. Consider adding: SHOWMANCE (high empathy, moderate everything), UNDERDOG (lower stats but very high adaptability and composure), VILLAIN (high deceptiveness, high risk tolerance, low empathy).

- [x] **Create get_archetype(name) function:** Returns the archetype definition.

- [x] **Create get_random_archetype() function:** Returns a randomly selected archetype, optionally weighted to ensure cast diversity.

5.3 Create backend/generation/demographics.py

- [x] **generate_name():** Randomly selects a first name and last name from the JSON pools. Tracks used names to prevent duplicates within a season.

- [x] **generate_age():** Random age between 21 and 45, with a weighted distribution favoring the 24--35 range.

- [x] **generate_hometown():** Randomly selects from hometowns.json.

- [x] **generate_occupation():** Randomly selects from occupations.json.

- [x] **generate_interests():** Generate 3--5 hobby/interest tags from a predefined pool (e.g., "fitness", "cooking", "music", "travel", "gaming", "reading", "sports", "art", "technology", "nature", etc.).

5.4 Create backend/generation/generator.py

- [x] **generate_attributes(archetype):** For each of the 18 stats, generate a value using a normal distribution centered on the midpoint of the archetype's (min, max) range, with standard deviation of approximately 15% of the range. Clamp all values to 1--100.

- [x] **generate_houseguest(season_id, archetype=None):** If no archetype specified, pick randomly. Generate demographics, generate attributes, create and return a Houseguest model. Write to database.

- [x] **generate_cast(season_id, count):** Generate count houseguests with diverse archetypes. Ensure no more than 2 of the same archetype in a cast. Return list of Houseguest models. Write all to database.

+--------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                     |
|                                                                                                  |
| *Do not proceed to the next section until ALL of the following pass:*                            |
|                                                                                                  |
| > [x] generate_cast(season_id=1, count=14) produces 14 unique houseguests with no duplicate names  |
| >                                                                                                |
| > [x] Each houseguest has exactly 18 attributes, all between 1 and 100                             |
| >                                                                                                |
| > [x] Archetype constraints are respected: a COMP_BEAST's Strength is between 75--95               |
| >                                                                                                |
| > [x] No more than 2 houseguests share the same archetype in a cast of 14                          |
| >                                                                                                |
| > [x] All 14 houseguests are persisted in the SQLite database                                      |
| >                                                                                                |
| > [x] Querying get_houseguests_by_season() returns all 14 with correct attributes                  |
| >                                                                                                |
| > [x] Run generation 3 times and verify attribute values vary (not identical due to randomization) |
| >                                                                                                |
| > [x] git commit this section                                                                      |
+--------------------------------------------------------------------------------------------------+
**SECTION 5 STATUS:** [x] Complete - demographic content, archetypes, generation engine, and validation checks are complete.

**SECTION 6 --- The Probability Engine**

*The mathematical heart of the entire simulation*

> *This is the single most important module in the project. Every outcome flows through this engine. Build it carefully and test it thoroughly.*

6.1 Create backend/engine/probability.py

Core Function: calculate_probability_distribution()

Input: A list of (participant_id, raw_score) tuples and a minimum_floor value.

Process:

- [x] 1. **Apply floor:** For any participant whose raw_score would yield a probability below minimum_floor, set their effective score such that their probability equals minimum_floor. Redistribute the reduction proportionally from other participants.

- [x] 2. **Normalize:** Sum all effective scores. Each participant's probability = effective_score / total_scores. The sum of all probabilities must equal 1.0 (within floating-point tolerance).

- [x] 3. **Return:** A list of (participant_id, probability) tuples, sorted by probability descending, plus the raw scores for logging.

Core Function: weighted_random_select()

Input: A list of (participant_id, probability) tuples.

Process:

- [x] 1. **Generate a random float between 0 and 1.**

- [x] 2. **Walk the cumulative probability:** For each participant, add their probability to a running total. When the running total exceeds the random float, that participant is the winner.

- [x] 3. **Return:** The winning participant_id and the roll_value (the random float).

Core Function: resolve_outcome()

The main entry point. Input: list of (participant_id, raw_score) tuples, minimum_floor (default 0.03), random_seed (optional for reproducibility).

Process: Calls calculate_probability_distribution() then weighted_random_select(). Returns a ProbabilityResult object containing: winner_id, roll_value, full probability distribution, all raw scores.

Utility Function: calculate_raw_score()

Input: A Houseguest's AttributeSet and a weights dict mapping AttributeName to float weight.

Process: For each attribute in weights, multiply the houseguest's effective_value for that stat by the weight. Sum all products. Return the raw score.

Configuration: CONTEXT_WEIGHTS dict

Define a module-level dict mapping context strings to attribute weight dicts. Contexts include: endurance_comp, physical_comp, mental_comp, skill_comp, social_comp, crapshoot_comp, vote_decision, alliance_formation, argument_escalation, betrayal_decision, jury_vote. Each maps to the attribute weights from the roadmap.

6.2 Create backend/tests/test_probability.py

Write comprehensive tests:

-   **Test floor guarantee:** A participant with raw_score 1 against others with scores of 90 still gets at least minimum_floor probability.

-   **Test normalization:** Sum of all probabilities equals 1.0.

-   **Test distribution sanity:** A participant with twice the raw score of another should have approximately twice the probability (before floor adjustments).

-   **Test statistical distribution:** Run resolve_outcome() 10,000 times with a fixed distribution. Verify the winner percentages are within 2% of the expected probabilities.

-   **Test reproducibility:** Same random_seed produces same result.

-   **Test edge cases:** Single participant (100% probability), two participants with equal scores (50/50), all participants with score 0 (equal distribution).

+---------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                  |
|                                                                                                               |
| *Do not proceed to the next section until ALL of the following pass:*                                         |
|                                                                                                               |
| > [x] All tests in test_probability.py pass: pytest backend/tests/test_probability.py -v                        |
| >                                                                                                             |
| > [x] 10,000-iteration statistical test confirms winner percentages are within 2% of expected                   |
| >                                                                                                             |
| > [x] Floor guarantee test passes: lowest-score participant always gets \>= minimum_floor probability           |
| >                                                                                                             |
| > [x] Sum of probabilities always equals 1.0 (within 1e-10 tolerance)                                           |
| >                                                                                                             |
| > [x] Reproducibility test passes: same seed = same result across 100 runs                                      |
| >                                                                                                             |
| > [x] calculate_raw_score() with the endurance_comp context weights produces correct math when verified by hand |
| >                                                                                                             |
| > [x] git commit this section                                                                                   |
+---------------------------------------------------------------------------------------------------------------+

**SECTION 6 STATUS:** [x] Complete - probability engine, context weights, and full Section 6 validation tests are complete.

**SECTION 7 --- Attribute System Implementation**

*Making attributes feed into probabilities correctly*

7.1 Create backend/engine/attributes.py

-   **get_effective_attributes(houseguest, modifiers):** Takes a Houseguest and their active Modifiers. Returns an AttributeSet where current_value = base_value + sum of all active modifier magnitudes for each stat, clamped 1--100.

-   **get_competition_scores(houseguests, category, modifier_map):** For a list of houseguests and a CompetitionCategory, calculate each houseguest's raw score using the appropriate CONTEXT_WEIGHTS from the probability engine. Returns list of (houseguest_id, raw_score) tuples ready for the probability engine.

-   **get_vote_scores(voter, nominee_a, nominee_b, relationships, alliances):** Calculate the voter's raw score for evicting each nominee. Uses the vote_decision context weights from the probability engine, pulling from relationship scales, alliance membership, and campaign effectiveness. Returns (score_evict_a, score_evict_b).

7.2 Attribute Visibility Logic

-   **VISIBLE_ATTRIBUTES set:** strength, endurance, agility, stamina, charisma, intelligence.

-   **HIDDEN_ATTRIBUTES set:** deceptiveness, loyalty, risk_tolerance, game_awareness, perceptiveness.

-   **REVEALABLE_ATTRIBUTES set:** All remaining (composure, persuasion, empathy, memory, creativity, focus, adaptability, stamina).

-   **get_visible_attributes(houseguest, viewer_mode):** Returns filtered attributes based on the viewer mode (tv_viewer sees only VISIBLE, feedster sees VISIBLE + REVEALABLE, production sees all).

+----------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                               |
|                                                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                                                      |
|                                                                                                                            |
| > [x] get_effective_attributes with a +10 Strength modifier returns base_strength + 10                                       |
| >                                                                                                                          |
| > [x] get_effective_attributes clamps values: a 95 base + 10 modifier returns 100, not 105                                   |
| >                                                                                                                          |
| > [x] get_competition_scores for ENDURANCE category uses pure Endurance weighting (1.0) (verify by hand calculation)          |
| >                                                                                                                          |
| > [x] get_vote_scores returns two scores that, when fed to the probability engine, produce reasonable eviction probabilities |
| >                                                                                                                          |
| > [x] get_visible_attributes in \'tv_viewer\' mode returns exactly 6 attributes                                              |
| >                                                                                                                          |
| > [x] get_visible_attributes in \'production\' mode returns all 18                                                           |
| >                                                                                                                          |
| > [x] git commit this section                                                                                                |
+----------------------------------------------------------------------------------------------------------------------------+

**SECTION 7 STATUS:** [x] Complete - attribute engine, visibility rules, and all Section 7 validation checks are complete.

**SECTION 8 --- 3-Scale Relationship Engine**

*Personal Affinity, Strategic Assessment, and Trust*

8.1 Create backend/engine/relationships.py

- [x] 1. **initialize_relationships(houseguests):** For every pair (A, B), create TWO Relationship rows (A->B and B->A). Initial values based on archetype compatibility: compatible archetypes start with slight positive Personal Affinity (5--15), incompatible start slightly negative (-5 to -15). Strategic Assessment and Trust start near 0 (+/-5 random).

- [x] 2. **update_relationship(a_id, b_id, scale, delta):** Applies a change to a specific scale. Clamps result to -100/+100. Logs the change to the events table.

- [x] 3. **apply_event_to_relationships(event, houseguests, relationships):** Given a game event (nomination, veto, vote, etc.), calculate and apply appropriate relationship shifts to all affected pairs across all three scales.

- [x] 4. **get_archetype_compatibility(archetype_a, archetype_b):** Returns a compatibility score (-1 to +1) based on archetype pairing. Define a compatibility matrix. Example: SOCIAL_BUTTERFLY + MANIPULATOR = 0.3 (they can work together), COMP_BEAST + COMP_BEAST = -0.2 (natural rivals), STRATEGIST + WILDCARD = -0.4 (chaotic vs methodical clash).

8.2 Relationship Event Impact Table

Implement these specific relationship shifts in apply_event_to_relationships:

-   **Nominated by HoH:** Nominee's Trust in HoH: -20 to -40. Nominee's Strategic Assessment of HoH: -15 to -25. Personal Affinity: -5 to -15.

-   **Saved by Veto:** Saved person's Trust in Veto user: +15 to +25. Personal Affinity: +10 to +20.

-   **Vote betrayal (voted against alliance):** Betrayed ally's Trust: -30 to -50. Strategic Assessment: -20 to -35.

-   **Kept vote promise:** Trust: +5 to +10 (small but cumulative over weeks).

-   **Won competition:** Other houseguests' Strategic Assessment of winner shifts toward "threat": -5 to -15 depending on existing threat level.

+-------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                          |
|                                                                                                       |
| *Do not proceed to the next section until ALL of the following pass:*                                 |
|                                                                                                       |
| > [x] initialize_relationships for 14 houseguests creates 14 \* 13 = 182 relationship rows (asymmetric) |
| >                                                                                                     |
| > [x] Relationship values are asymmetric: A's trust in B can differ from B's trust in A                 |
| >                                                                                                     |
| > [x] update_relationship clamps at -100 and +100                                                       |
| >                                                                                                     |
| > [x] apply_event_to_relationships with a NOMINATION event correctly reduces nominee's Trust in HoH     |
| >                                                                                                     |
| > [x] Archetype compatibility matrix returns different values for different pairings                    |
| >                                                                                                     |
| > [x] All relationship changes are logged to the events table                                           |
| >                                                                                                     |
| > [x] git commit this section                                                                           |
+-------------------------------------------------------------------------------------------------------+

**SECTION 8 STATUS:** [x] Complete - relationship engine, event impact logic, and all Section 8 validation checks are complete.

**SECTION 9 --- Hidden Similarity Bonus System**

*The invisible hand behind relationship formation*

9.1 Create backend/engine/similarity.py

- [x] 1. **calculate_hometown_bonus(hg_a, hg_b):** Same city = 0.15, same state/province = 0.10, same region = 0.05, different region = 0. Returns float.

- [x] 2. **calculate_age_bonus(hg_a, hg_b):** abs(age_a - age_b) \<= 2: return 0.12. \<= 5: return 0.08. \<= 10: return 0.04. \> 10: return 0.

- [x] 3. **calculate_occupation_bonus(hg_a, hg_b):** Same category = 0.10, related categories = 0.05 (define a "related" mapping), unrelated = 0.

- [x] 4. **calculate_interest_bonus(hg_a, hg_b):** Count shared interest tags. 3+ shared = 0.08, 2 shared = 0.05, 1 shared = 0.02, 0 shared = 0.

- [x] 5. **calculate_total_similarity(hg_a, hg_b):** Sum of all four bonuses. Store in similarity_bonuses table.

- [x] 6. **initialize_similarity_bonuses(houseguests):** Calculate and store similarity bonuses for every pair. Only store one row per pair (smaller ID first, since bonuses are symmetric).

- [x] 7. **get_similarity_bonus(a_id, b_id):** Retrieve the total bonus for a pair (handling ID ordering internally).

+----------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                           |
|                                                                                        |
| *Do not proceed to the next section until ALL of the following pass:*                  |
|                                                                                        |
| > [x] Two houseguests from the same city get a 0.15 hometown bonus                       |
| >                                                                                      |
| > [x] Two houseguests aged 25 and 27 get a 0.12 age bonus                                |
| >                                                                                      |
| > [x] Bonus for pair (3, 7) is the same as pair (7, 3) --- symmetric                     |
| >                                                                                      |
| > [x] Total similarity bonus is between 0 and 0.45 (sum of max possible)                 |
| >                                                                                      |
| > [x] initialize_similarity_bonuses for 14 houseguests creates 91 rows (14 choose 2)     |
| >                                                                                      |
| > [x] Similarity bonuses are NOT exposed through any public-facing API or model property |
| >                                                                                      |
| > [x] git commit this section                                                            |
+----------------------------------------------------------------------------------------+

**SECTION 9 STATUS:** [x] Complete - hidden similarity bonus engine, persistence, and all Section 9 validation checks are complete.

**SECTION 10 --- Alliance Formation & Management**

*The power structures within the house*

10.1 Create backend/engine/alliances.py

- [x] 1. **check_alliance_formation_probability(houseguests, relationships, similarity_bonuses):** For each potential grouping of 2--5 houseguests where mutual Trust exceeds a threshold (e.g., 30) and at least one member has Game Awareness \> 55, calculate a formation probability using the alliance_formation context weights. Run the probability roll. If successful, form the alliance.

- [x] 2. **form_alliance(member_ids, season_id, week_number):** Create the alliance record with generated name, initial strength (average mutual Trust), initial secrecy (minimum Deceptiveness in the group). Insert into alliances and alliance_members tables. Create an ALLIANCE_FORMED event.

- [x] 3. **update_alliance_strength(alliance, relationships):** Recalculate strength as the average Trust and Strategic Assessment across all member pairs.

- [x] 4. **check_secrecy(alliance, all_houseguests, relationships):** Each week, check if the alliance is discovered. Probability of exposure = (1 - min_member_deceptiveness/100) \* (avg_house_perceptiveness/100). Run probability roll. If exposed, reduce secrecy to 0 and create an event.

- [x] 5. **check_fracture(alliance, relationships):** If any member's Trust in another member drops below a threshold, calculate a fracture probability. If the roll succeeds, flag the member as "wavering" which increases their betrayal probability.

- [x] 6. **dissolve_alliance(alliance_id, week_number):** Set status to dissolved, record dissolved_week, create ALLIANCE_DISSOLVED event.

+---------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                              |
|                                                                                                                           |
| *Do not proceed to the next section until ALL of the following pass:*                                                     |
|                                                                                                                           |
| > [x] Alliance formation between 3 houseguests with Trust \> 30 and one with Game Awareness \> 55 has a nonzero probability |
| >                                                                                                                         |
| > [x] Formed alliance appears in database with correct member count and initial strength                                    |
| >                                                                                                                         |
| > [x] Alliance secrecy uses the minimum Deceptiveness of any member                                                         |
| >                                                                                                                         |
| > [x] check_secrecy returns a probability that increases when alliance members have low Deceptiveness                       |
| >                                                                                                                         |
| > [x] Dissolving an alliance creates an event and updates the database                                                      |
| >                                                                                                                         |
| > [x] git commit this section                                                                                               |
+---------------------------------------------------------------------------------------------------------------------------+

**SECTION 10 STATUS:** [x] Complete - alliance engine, persistence, secrecy/fracture logic, and all Section 10 validation checks are complete.

**SECTION 11 --- Competition System & Resolution**

*Where probabilities become results*

11.1 Create backend/engine/competitions.py

- [x] 1. **select_competition_category(season, week):** Randomly select a category with weighted probabilities, avoiding repeats of the same category in consecutive weeks. Return a CompetitionCategory.

- [x] 2. **get_eligible_competitors(houseguests, comp_type, week):** Filter active houseguests based on rules. For HOH: exclude outgoing HoH. For VETO: HoH + nominees + 3 random draws.

- [x] 3. **resolve_competition(competitors, category, modifier_map):** This is the main function. Steps:

    -   Call get_competition_scores() from the attributes module to get raw scores for each competitor.

    -   Pass scores to the probability engine's resolve_outcome() with minimum_floor=0.03.

    -   Create a Competition record with the full probability distribution, winner, and roll value.

    -   Create CompetitionEntry records for each competitor.

    -   Persist everything to the database.

    -   Return the Competition object (which the UI will use to populate the spinning wheel).

- [x] 4. **generate_competition_event(competition):** Create a COMPETITION event with the full results as event data.

+-------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                            |
|                                                                                                                         |
| *Do not proceed to the next section until ALL of the following pass:*                                                   |
|                                                                                                                         |
| > [x] resolve_competition with 6 competitors produces a probability distribution summing to 1.0                           |
| >                                                                                                                       |
| > [x] Every competitor has a probability \>= 0.03 (the floor)                                                             |
| >                                                                                                                       |
| > [x] The winner is one of the eligible competitors                                                                       |
| >                                                                                                                       |
| > [x] Competition and CompetitionEntry records are persisted correctly                                                    |
| >                                                                                                                       |
| > [x] select_competition_category never repeats the same category in consecutive weeks                                    |
| >                                                                                                                       |
| > [x] Run 1000 competitions with fixed attributes and verify winner distribution matches expected probabilities within 3% |
| >                                                                                                                       |
| > [x] git commit this section                                                                                             |
+-------------------------------------------------------------------------------------------------------------------------+

**SECTION 11 STATUS:** [x] Complete - competition category selection, eligibility logic, resolver persistence, and all Section 11 validation checks are complete.

**SECTION 12 --- Nomination & Veto Logic**

*The HoH's most important decisions*

12.1 Create backend/engine/nominations.py

- [x] 1. **calculate_nomination_probabilities(hoh, houseguests, relationships, alliances):** For each potential nominee, calculate a nomination probability score based on: HoH's Strategic Assessment of target (negative = more likely to nominate), Trust (low trust = more likely), alliance membership (alliance members are protected), Personal Affinity (low affinity = more likely). Return probability distribution across all potential nominees.

- [x] 2. **select_nominees(hoh, houseguests, relationships, alliances):** Use the probability engine to select the first nominee from the distribution. Recalculate distribution for the second nominee (excluding the first). Select second nominee. Return both nominee IDs.

- [x] 3. **calculate_veto_decision_probability(veto_winner, nominees, hoh, relationships, alliances):** Calculate probability of using the veto on each nominee vs. not using it. Factors: Is a nominee an alliance member of the veto winner Is the veto winner themselves nominated (Always use if self-nominated.) Does using it risk angering the HoH Return probabilities for (use_on_nominee_1, use_on_nominee_2, dont_use).

- [x] 4. **select_replacement_nominee(hoh, original_nominees, saved_nominee, houseguests, relationships, alliances):** Same logic as calculate_nomination_probabilities but excluding the saved nominee and the veto winner. HoH selects via probability roll.

+---------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                        |
|                                                                                                                     |
| *Do not proceed to the next section until ALL of the following pass:*                                               |
|                                                                                                                     |
| > [x] An HoH with Strategic Assessment of -80 toward a houseguest gives that houseguest a high nomination probability |
| >                                                                                                                   |
| > [x] Alliance members of the HoH have reduced nomination probability                                                 |
| >                                                                                                                   |
| > [x] A veto winner who is themselves nominated has \~100% probability of using the veto on themselves                |
| >                                                                                                                   |
| > [x] select_nominees never nominates the HoH                                                                         |
| >                                                                                                                   |
| > [x] Replacement nominee is never the saved nominee or the veto winner                                               |
| >                                                                                                                   |
| > [x] git commit this section                                                                                         |
+---------------------------------------------------------------------------------------------------------------------+

**SECTION 12 STATUS:** [x] Complete - nomination probabilities, veto decision logic, replacement logic, and all Section 12 validation checks are complete.

**SECTION 13 --- Voting Engine (Probability-Based)**

*Every vote is a roll of the dice*

13.1 Create backend/engine/voting.py

- [x] 1. **calculate_vote_probability(voter, nominee_a, nominee_b, relationships, alliances, campaign_effectiveness):** Calculate the probability of voter voting to evict nominee_a vs. nominee_b using the vote_decision context weights. Factors: Alliance loyalty (is one nominee in voter's alliance), Strategic Assessment (which nominee is a bigger threat), Personal Affinity (who does voter like more), Trust (who does voter trust more), Campaign effectiveness (how well did each nominee campaign --- based on Persuasion + Charisma), Self-preservation (which vote keeps voter safest). Return (prob_evict_a, prob_evict_b) summing to 1.0.

- [x] 2. **cast_vote(voter, nominee_a, nominee_b, \...):** Call calculate_vote_probability, then run a probability roll. Record the vote in the database with probabilities and roll value. Return the vote result.

- [x] 3. **run_eviction_vote(voters, nominee_a, nominee_b, \...):** Cast votes for all eligible voters. Tally results. Determine who is evicted (majority rules; HoH breaks ties). Return full vote breakdown.

- [x] 4. **calculate_campaign_effectiveness(nominee, voters, relationships):** Based on nominee's Persuasion and Charisma, calculate how effectively they campaign. Higher Persuasion = higher probability of shifting votes. This runs during the Campaign Period and can modify voter probabilities.

+---------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                              |
|                                                                                                                           |
| *Do not proceed to the next section until ALL of the following pass:*                                                     |
|                                                                                                                           |
| > [x] A voter in an alliance with nominee_a has a lower probability of evicting nominee_a                                   |
| >                                                                                                                         |
| > [x] Vote probabilities for each voter sum to 1.0                                                                          |
| >                                                                                                                         |
| > [x] Run 10,000 votes for one voter with fixed inputs and verify vote percentages match calculated probabilities within 2% |
| >                                                                                                                         |
| > [x] run_eviction_vote correctly tallies all votes and determines the evictee by majority                                  |
| >                                                                                                                         |
| > [x] HoH tiebreaker works correctly when votes are tied                                                                    |
| >                                                                                                                         |
| > [x] All votes are recorded in the database with probability breakdowns                                                    |
| >                                                                                                                         |
| > [x] git commit this section                                                                                               |
+---------------------------------------------------------------------------------------------------------------------------+

**SECTION 13 STATUS:** [x] Complete - vote probability engine, campaign influence, vote persistence, tiebreak logic, and all Section 13 validation checks are complete.

**SECTION 14 --- Temporary Modifier System**

*Events ripple forward into future probabilities*

14.1 Create backend/engine/modifiers.py

- [x] 1. **apply_modifier(houseguest_id, stat_name, magnitude, duration_days, source_event_id):** Create a Modifier record. Calculate decay_per_day = magnitude / duration_days. Insert into database. Update the houseguest's current_value for the affected attribute.

- [x] 2. **tick_modifiers(all_modifiers):** Called once per simulated day. For each active modifier: reduce days_remaining by 1. Reduce magnitude by decay_per_day (or by modified decay rate if houseguest has high Adaptability). If days_remaining \<= 0, remove the modifier. Update affected houseguest's current_value.

- [x] 3. **get_active_modifiers(houseguest_id):** Return all modifiers with days_remaining \> 0.

- [x] 4. **apply_event_modifiers(event):** Given a game event, determine which modifiers to apply based on the Modifier Table from the roadmap. Example: event_type=BLINDSIDED triggers Composure -15, Focus -10, Trust(all) -10 for 2--3 days.

- [x] 5. **calculate_adaptability_decay_modifier(houseguest):** Houseguests with Adaptability \> 70 decay modifiers 20--40% faster. Returns a multiplier applied to decay_per_day.

+---------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                              |
|                                                                                                                           |
| *Do not proceed to the next section until ALL of the following pass:*                                                     |
|                                                                                                                           |
| > [x] Applying a -15 Composure modifier with 3-day duration sets decay_per_day to -5                                        |
| >                                                                                                                         |
| > [x] After tick_modifiers() called 3 times, the modifier is removed                                                        |
| >                                                                                                                         |
| > [x] High-Adaptability houseguest (Adaptability=80) recovers from modifiers faster than low-Adaptability (Adaptability=30) |
| >                                                                                                                         |
| > [x] A BLINDSIDED event correctly applies modifiers to Composure, Focus, and Trust                                         |
| >                                                                                                                         |
| > [x] current_value on the attribute reflects the sum of all active modifiers                                               |
| >                                                                                                                         |
| > [x] Expired modifiers are cleaned up and no longer affect current_value                                                   |
| >                                                                                                                         |
| > [x] git commit this section                                                                                               |
+---------------------------------------------------------------------------------------------------------------------------+

**SECTION 14 STATUS:** [x] Complete - modifier application, daily decay lifecycle, blindside effects, and all Section 14 validation checks are complete.

**SECTION 15 --- Daily Social Simulation**

*The organic life between game events*

15.1 Create backend/engine/social.py

- [x] 1. **generate_daily_interactions(houseguests, relationships, similarity_bonuses):** Randomly pair 2--4 pairs of active houseguests per day. Each interaction has a probability of being positive, negative, or neutral based on: existing relationship scales (Personal Affinity primarily), archetype compatibility, and hidden similarity bonus added to positive-outcome probability.

- [x] 2. **resolve_interaction(hg_a, hg_b, relationships, similarity_bonus):** Calculate probability of positive vs. negative vs. neutral outcome. Base: 40% positive, 30% neutral, 30% negative. Adjust by existing Personal Affinity (high affinity boosts positive probability), similarity bonus (added to positive), and archetype compatibility. Roll. Apply small relationship shifts (typically 1--5 points on Personal Affinity, 0--2 on Trust).

- [x] 3. **check_argument_probability(hg_a, hg_b, relationships):** If both have high Resentment (Trust \< -30) and low Composure, elevated argument probability. If argument triggers, apply negative modifiers and relationship hits.

- [x] 4. **check_bonding_probability(hg_a, hg_b, relationships):** If both have high Empathy and positive Personal Affinity, elevated bonding probability. Deep bonding events give +10 to +20 Personal Affinity and +5 to +10 Trust.

- [x] 5. **simulate_day(day_number, houseguests, relationships, similarity_bonuses, alliances, modifiers):** Run all daily interactions, check for arguments and bonding, tick modifiers, check alliance secrecy, check alliance fractures. Return list of generated events.

+----------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                         |
|                                                                                                                      |
| *Do not proceed to the next section until ALL of the following pass:*                                                |
|                                                                                                                      |
| > [x] generate_daily_interactions produces 2--4 pairs with no houseguest appearing in more than 2 interactions per day |
| >                                                                                                                    |
| > [x] Houseguests with high Personal Affinity have a higher positive interaction probability                           |
| >                                                                                                                    |
| > [x] The similarity bonus is correctly added to positive interaction probability (verify by controlling inputs)       |
| >                                                                                                                    |
| > [x] Arguments can trigger between low-Trust, low-Composure pairs                                                     |
| >                                                                                                                    |
| > [x] Bonding events can trigger between high-Empathy pairs                                                            |
| >                                                                                                                    |
| > [x] simulate_day produces a list of events and applies all modifiers/relationship changes                            |
| >                                                                                                                    |
| > [x] git commit this section                                                                                          |
+----------------------------------------------------------------------------------------------------------------------+

**SECTION 15 STATUS:** [x] Complete - daily interaction generation, argument/bonding systems, day simulation orchestration, and all Section 15 validation checks are complete.

**SECTION 16 --- Weekly Game Loop (Orchestrator)**

*The master controller that runs a full week*

16.1 Create backend/engine/weekly_loop.py

This is the orchestrator. It calls all the subsystems in the correct order.

- [x] 1. **run_week(season, week_number):** The main function. Creates a Week record. Executes the following phases in order:

    -   Phase 1: HoH Competition --- Call competitions.resolve_competition() with HOH type. Set the winner as HoH on the Week record. Generate relationship shifts (winner's threat level rises). Generate narrative.

    -   Phase 2: Simulate 1--2 days of social interactions (pre-nomination period).

    -   Phase 3: Nomination Ceremony --- Call nominations.select_nominees(). Record on Week. Generate relationship shifts (nominees' Trust in HoH drops). Generate narrative.

    -   Phase 4: Veto Player Selection --- Randomly draw 3 additional players. Record participants.

    -   Phase 5: Veto Competition --- Call competitions.resolve_competition() with VETO type.

    -   Phase 6: Simulate 1 day of social interaction (post-veto, pre-ceremony).

    -   Phase 7: Veto Ceremony --- Call nominations.calculate_veto_decision_probability(). If veto used, call nominations.select_replacement_nominee(). Record. Generate relationship shifts and narrative.

    -   Phase 8: Campaign Period --- Simulate 1--2 days. Calculate campaign effectiveness for both nominees.

    -   Phase 9: Live Eviction --- Call voting.run_eviction_vote(). Record evictee. Update houseguest status. Generate eviction speech narrative. Generate relationship shifts.

    -   Phase 10: Post-eviction processing --- Apply modifiers for close allies of evictee. Check alliance status. Create weekly snapshot.

- [x] 2. **check_jury_phase(season, evicted_houseguest):** If enough houseguests have been evicted (configurable, default: when 7--9 remain), start routing evictees to jury status instead of just evicted.

- [x] 3. **check_double_eviction(season, week):** If the week is flagged as a double eviction (from twist system or schedule), run a compressed second cycle: quick HoH, quick nominations, quick veto, quick vote. Adaptability becomes more important---add a modifier bonus to high-Adaptability houseguests.

+-----------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                    |
|                                                                                                                 |
| *Do not proceed to the next section until ALL of the following pass:*                                           |
|                                                                                                                 |
| > [x] run_week() executes all 10 phases without error                                                             |
| >                                                                                                               |
| > [x] After run_week(), the Week record in the database has HoH, nominees, veto winner, and evictee all populated |
| >                                                                                                               |
| > [x] Exactly one houseguest is evicted and their status is updated to \'evicted\' (or \'jury\' if jury phase)    |
| >                                                                                                               |
| > [x] All competition results are stored with probability distributions                                           |
| >                                                                                                               |
| > [x] All votes are stored with probability breakdowns                                                            |
| >                                                                                                               |
| > [x] Relationship shifts occurred for nomination, veto, and eviction events                                      |
| >                                                                                                               |
| > [x] Modifiers were applied and ticked correctly throughout the week                                             |
| >                                                                                                               |
| > [x] Running run_week() 3 times in a row (weeks 1, 2, 3) produces 3 completed weeks with 3 different evictees    |
| >                                                                                                               |
| > [x] git commit this section                                                                                     |
+-----------------------------------------------------------------------------------------------------------------+

**SECTION 16 STATUS:** [x] Complete - weekly orchestrator phases, jury/double-eviction hooks, and all Section 16 validation checks are complete.

**SECTION 17 --- Template Narrative Engine**

*Making the simulation readable without AI*

17.1 Create Narrative Template JSON Files

In data/templates/, create JSON files for each event type. Each file contains an array of template objects with conditions and text with variable placeholders.

- [x] 1. **data/templates/competition.json:** Templates for comp results. Variables: {winner_name}, {winner_prob}, {comp_type}, {category}, {runner_up_name}, {runner_up_prob}. Include variants for: dominant win (prob \> 50%), moderate win (25--50%), upset win (prob \< 15%), close finish.

- [x] 2. **data/templates/nomination.json:** Variables: {hoh_name}, {nominee1_name}, {nominee2_name}. Variants for: strategic nomination, revenge nomination, alliance-driven nomination, pawn nomination.

- [x] 3. **data/templates/eviction.json:** Variables: {evicted_name}, {vote_count_for}, {vote_count_against}, {total_voters}. Variants for: unanimous, landslide, close vote, blindside.

- [x] 4. **data/templates/diary_room.json:** Archetype-specific templates. Variables: {name}, {archetype}, {event_desc}. Different tone per archetype---Comp Beast is confident, Manipulator is scheming, Floater is relieved.

- [x] 5. **data/templates/social.json:** Templates for arguments, bonding moments, and alliance conversations.

17.2 Create backend/engine/narrative.py

- [x] 1. **load_templates():** Load all JSON template files into memory at startup.

- [x] 2. **select_template(event_type, conditions):** Given an event type and conditions (e.g., is_upset=True, archetype="Manipulator"), select the most appropriate template. If multiple match, select randomly for variety.

- [x] 3. **render_template(template, variables):** Replace all {variable} placeholders with actual values. Return the final text string.

- [x] 4. **generate_narrative(event):** Main entry point. Given a game event, determine event_type, extract conditions and variables, select template, render, store in narrative_log table, return text.

- [x] 5. **generate_confessional(houseguest, event):** Generate a Diary Room confessional for a houseguest reacting to an event. Uses archetype-specific templates.

Write at minimum 8--10 template variations per event type to avoid repetition across a full season.

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                                      |
|                                                                                                            |
| > [x] All 5 template JSON files load without parse errors                                                    |
| >                                                                                                          |
| > [x] select_template correctly returns upset-specific templates when is_upset=True                          |
| >                                                                                                          |
| > [x] render_template correctly replaces all {variable} placeholders                                         |
| >                                                                                                          |
| > [x] generate_narrative for a COMPETITION event produces readable text with correct names and probabilities |
| >                                                                                                          |
| > [x] generate_confessional for a COMP_BEAST archetype sounds different from a MANIPULATOR archetype         |
| >                                                                                                          |
| > [x] Narrative text is persisted in the narrative_log table with correct event linkage                      |
| >                                                                                                          |
| > [x] Running a full week generates narrative for every major event (comp, nomination, veto, eviction)       |
| >                                                                                                          |
| > [x] git commit this section                                                                                |
+------------------------------------------------------------------------------------------------------------+

**SECTION 17 STATUS:** [x] Complete - template packs, selection/render pipeline, event/confessional narrative generation, persistence, and all Section 17 validation checks are complete.

**SECTION 18 --- Season Manager & Configuration**

*Managing the lifecycle of a full season*

18.1 Create backend/engine/season_manager.py

- [x] 1. **create_season(config):** Accept a config dict specifying: houseguest_count, archetype_distribution (optional), twist_schedule, jury_start (when jury phase begins), double_eviction_weeks, animation_enabled, llm_enabled (default false). Create the season record. Generate the cast. Initialize all relationships. Calculate all similarity bonuses. Return the Season object.

- [x] 2. **run_next_week(season):** Advance the season by one week. Call weekly_loop.run_week(). Update season.current_week. Check for game end conditions.

- [x] 3. **run_full_season(season):** Loop: run_next_week until only 2 houseguests remain (or the configurable finale threshold). Then trigger the finale.

- [x] 4. **run_finale(season):** The final 2 (or 3) face the jury. For each juror, calculate jury vote probability using the jury_vote context weights. Roll for each juror. Tally votes. Declare winner. Record in database.

- [x] 5. **get_season_state(season_id):** Return the full current state of a season: all houseguests with attributes, all relationships, all alliances, current week, event history.

- [x] 6. **create_snapshot(season_id, week_number):** Serialize the full season state and store as a binary snapshot in the snapshots table for rewind functionality.

+------------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                                 |
|                                                                                                                              |
| *Do not proceed to the next section until ALL of the following pass:*                                                        |
|                                                                                                                              |
| > [x] create_season with count=14 initializes: 14 houseguests, 182 relationship rows, 91 similarity bonus rows, all attributes |
| >                                                                                                                            |
| > [x] run_next_week advances current_week by 1 and produces a completed Week record                                            |
| >                                                                                                                            |
| > [x] run_full_season with 14 houseguests runs approximately 12 weeks and ends with 2 finalists                                |
| >                                                                                                                            |
| > [x] run_finale produces jury vote results with a winner                                                                      |
| >                                                                                                                            |
| > [x] The winner's finish_position is set to 1, runner-up to 2                                                                 |
| >                                                                                                                            |
| > [x] All evicted houseguests have correct eviction_week and finish_position values                                            |
| >                                                                                                                            |
| > [x] create_snapshot produces a retrievable snapshot                                                                          |
| >                                                                                                                            |
| > [x] git commit this section                                                                                                  |
+------------------------------------------------------------------------------------------------------------------------------+

**SECTION 18 STATUS:** [x] Complete - season lifecycle management, weekly/full-season progression, finale resolution, snapshots, and all Section 18 validation checks are complete.

**SECTION 19 --- Terminal Interface (CLI Runner)**

*Making it playable before the UI exists*

19.1 Create backend/run.py

- [x] 1. **CLI argument parsing:** Use argparse. Commands: new-season (with --count, --name options), run-week, run-season, status, show-houseguests, show-relationships, show-week.

- [x] 2. **new-season command:** Calls season_manager.create_season(). Prints cast overview with names, archetypes, and visible attributes.

- [x] 3. **run-week command:** Calls season_manager.run_next_week(). Prints week summary: HoH winner and probability, nominees, veto results, vote breakdown with probabilities, evicted houseguest. Prints all narrative text generated for the week.

- [x] 4. **run-season command:** Calls season_manager.run_full_season(). Prints a condensed summary per week, then the finale result.

- [x] 5. **status command:** Shows current season state: week number, remaining houseguests, active alliances.

- [x] 6. **show-houseguests command:** Detailed attribute display for all houseguests (with visibility filtering based on --mode flag: tv_viewer/feedster/production).

- [x] 7. **show-relationships command:** For a given houseguest, show their 3-scale relationship with every other houseguest.

+---------------------------------------------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                                                                  |
|                                                                                                                                                               |
| *Do not proceed to the next section until ALL of the following pass:*                                                                                         |
|                                                                                                                                                               |
| > [x] python backend/run.py new-season --count 14 creates a season and prints 14 houseguests                                                                   |
| >                                                                                                                                                             |
| > [x] python backend/run.py run-week advances by one week and prints a complete week summary                                                                    |
| >                                                                                                                                                             |
| > [x] python backend/run.py run-season completes an entire season and prints a winner                                                                           |
| >                                                                                                                                                             |
| > [x] The terminal output includes narrative text for all major events                                                                                          |
| >                                                                                                                                                             |
| > [x] Competition results show probability percentages for each competitor                                                                                      |
| >                                                                                                                                                             |
| > [x] Vote breakdowns show each voter's probability of voting each way                                                                                          |
| >                                                                                                                                                             |
| > [x] Running run-season 3 times with the same configuration produces 3 different winners (probabilistic --- extremely unlikely to get the same winner 3 times) |
| >                                                                                                                                                             |
| > [x] git commit this section                                                                                                                                   |
+---------------------------------------------------------------------------------------------------------------------------------------------------------------+

**SECTION 19 STATUS:** [x] Complete - CLI runner commands, readable week/season output, probability and narrative display, and all Section 19 validation checks are complete.

**SECTION 20 --- Full Season Integration Test**

*Proving the core simulation works end-to-end*

> *This is the critical milestone. If this section passes, Phase 1--2 of the roadmap are COMPLETE. The simulation engine works.*

20.1 Create backend/tests/test_season.py

- [x] 1. **test_full_season_14_houseguests:** Create a season with 14 houseguests. Run the entire season. Assert: exactly 1 winner with finish_position=1, exactly 1 runner-up, all other houseguests have eviction weeks set, correct number of weeks completed, every week has HoH/nominees/veto/evictee populated.

- [x] 2. **test_probability_distribution_integrity:** For every competition in the season, verify the probability distribution sums to 1.0 and every competitor's probability is \>= minimum floor.

- [x] 3. **test_relationship_evolution:** After a full season, verify that relationships have changed from their initial values. At least some Trust values should be negative. At least some alliances should have formed and dissolved.

- [x] 4. **test_modifier_lifecycle:** Verify that modifiers are created by events, decay over time, and are cleaned up when expired.

- [x] 5. **test_narrative_coverage:** Every major event in every week should have at least one narrative_log entry.

- [x] 6. **test_jury_vote:** The finale produces jury votes with probability distributions that are logged.

- [x] 7. **test_configurable_size:** Run seasons with 10, 14, and 18 houseguests. All complete successfully.

+-------------------------------------------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                                                                |
|                                                                                                                                                             |
| *Do not proceed to the next section until ALL of the following pass:*                                                                                       |
|                                                                                                                                                             |
| > [x] ALL tests in test_season.py pass: pytest backend/tests/test_season.py -v                                                                                |
| >                                                                                                                                                           |
| > [x] A full season with 14 houseguests completes in under 30 seconds                                                                                         |
| >                                                                                                                                                           |
| > [x] The database after a full season contains: 14 houseguests, \~12 weeks, \~12 competitions, \~12 eviction vote sets, narrative text for every major event |
| >                                                                                                                                                           |
| > [x] Running the full CLI workflow (new-season -> run-season) produces readable, coherent output                                                              |
| >                                                                                                                                                           |
| > [x] The simulation has been run 5+ times with different random seeds and produces varied outcomes                                                           |
| >                                                                                                                                                           |
| > [x] git commit and TAG this as v0.1.0 --- Core Simulation Complete                                                                                          |
+-------------------------------------------------------------------------------------------------------------------------------------------------------------+

**SECTION 20 STATUS:** [x] Complete - full integration coverage, end-to-end season validation, and all Section 20 validation checks are complete.

**SECTION 21 --- FastAPI Backend Setup**

*The bridge between engine and browser*

21.1 Create backend/app/main.py

- [x] 1. **FastAPI app initialization:** Create the FastAPI app with title, description, CORS middleware (allow localhost:3000 for React dev server), and lifespan handler that initializes the database on startup.

- [x] 2. **Include routers:** Import and include all route modules from backend/app/api/.

- [x] 3. **Create backend/app/config.py:** Load .env variables. Expose DATABASE_PATH, ANTHROPIC_API_KEY, LOG_LEVEL, CORS_ORIGINS.

- [x] 4. **Test that uvicorn starts:** Run: uvicorn backend.app.main:app --reload --port 8000. Verify the docs page loads at http://localhost:8000/docs.

+-------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                  |
|                                                                               |
| *Do not proceed to the next section until ALL of the following pass:*         |
|                                                                               |
| > [x] uvicorn backend.app.main:app --reload --port 8000 starts without errors |
| >                                                                             |
| > [x] http://localhost:8000/docs loads the Swagger UI                           |
| >                                                                             |
| > [x] CORS allows requests from http://localhost:3000                           |
| >                                                                             |
| > [x] The database is initialized on startup                                    |
| >                                                                             |
| > [x] git commit this section                                                   |
+-------------------------------------------------------------------------------+

**SECTION 21 STATUS:** [x] Complete - FastAPI app bootstrap, config loading, router wiring, CORS, startup DB initialization, and validation checks are complete.

**SECTION 22 --- REST API Endpoints**

*Exposing simulation data to the frontend*

22.1 Create Route Modules

Each route module exposes CRUD and action endpoints. Implement in this order:

backend/app/api/routes_season.py

-   POST /api/seasons --- Create new season (accepts config JSON)

-   GET /api/seasons/{id} --- Get season state

-   GET /api/seasons/{id}/weeks --- Get all weeks for a season

-   GET /api/seasons/{id}/weeks/{week_num} --- Get specific week detail

-   POST /api/seasons/{id}/advance --- Run next week

-   POST /api/seasons/{id}/run-full --- Run entire remaining season

-   GET /api/seasons/{id}/narrative --- Get all narrative text

backend/app/api/routes_houseguest.py

-   GET /api/seasons/{id}/houseguests --- List all HGs with status and visible attributes

-   GET /api/seasons/{id}/houseguests/{hg_id} --- Full HG profile with all 3-scale relationships

-   GET /api/seasons/{id}/houseguests/{hg_id}/attributesmode=production --- Attributes filtered by visibility mode

backend/app/api/routes_competition.py

-   GET /api/seasons/{id}/competitions --- All comp results with probability distributions

-   GET /api/seasons/{id}/competitions/{comp_id} --- Detailed comp with per-competitor entries

backend/app/api/routes_relationship.py

-   GET /api/seasons/{id}/relationships --- All relationship data (3-scale)

-   GET /api/seasons/{id}/relationships/{hg_id} --- All relationships for one HG

-   GET /api/seasons/{id}/alliances --- Active and dissolved alliances

backend/app/api/routes_producer.py

-   POST /api/seasons/{id}/producer/inject-twist --- Add a twist to current or future week

-   POST /api/seasons/{id}/producer/modify-attribute --- Edit a HG's attribute

-   POST /api/seasons/{id}/producer/force-nomination --- Override nominations

-   POST /api/seasons/{id}/producer/trigger-event --- Force a specific event

-   POST /api/seasons/{id}/producer/adjust-probability --- Add hidden comp bonus/penalty

+---------------------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                                              |
|                                                                                                                           |
| *Do not proceed to the next section until ALL of the following pass:*                                                     |
|                                                                                                                           |
| > [x] POST /api/seasons creates a season and returns the full season object with 14 houseguests                             |
| >                                                                                                                         |
| > [x] GET /api/seasons/{id}/houseguests returns all houseguests with attributes and status                                  |
| >                                                                                                                         |
| > [x] GET /api/seasons/{id}/houseguests/{hg_id} returns 3-scale relationship data for that HG                               |
| >                                                                                                                         |
| > [x] POST /api/seasons/{id}/advance runs one week and returns the completed week data                                      |
| >                                                                                                                         |
| > [x] GET /api/seasons/{id}/competitions/{comp_id} returns probability distribution for each competitor                     |
| >                                                                                                                         |
| > [x] All endpoints return proper HTTP status codes (200, 201, 404, 422)                                                    |
| >                                                                                                                         |
| > [x] Write a test using httpx TestClient that creates a season, advances 3 weeks, and verifies data integrity at each step |
| >                                                                                                                         |
| > [x] git commit this section                                                                                               |
+---------------------------------------------------------------------------------------------------------------------------+

**SECTION 22 STATUS:** [x] Complete - season, houseguest, competition, relationship, and producer REST endpoints are implemented with tests and validation checks complete.

**SECTION 23 --- WebSocket Event Stream**

*Real-time push to the browser*

23.1 Create backend/app/api/websocket.py

- [x] 1. **WebSocket endpoint:** ws://localhost:8000/ws/seasons/{season_id}. Clients connect and receive events in real-time as the simulation runs.

- [x] 2. **Event types to push:** Define a message schema: { type: string, data: object, timestamp: string }. Types: simulation_started, week_started, probability_distribution (sent BEFORE competition result so the wheel can display), competition_result, nomination, veto_ceremony, vote_cast, eviction, social_event, confessional, alliance_event, modifier_applied, twist_activated, week_complete, season_complete.

- [x] 3. **Simulation runner integration:** Modify the weekly_loop.run_week() to accept an optional event_callback function. When provided, the loop calls this callback after each event. The WebSocket handler passes a callback that pushes events to connected clients.

- [x] 4. **Connection manager:** Track connected clients. Support multiple simultaneous viewers. Handle disconnections gracefully.

- [x] 5. **Critical: probability_distribution event:** This must be sent BEFORE the competition_result event. It contains the full probability distribution for each competitor, enabling the spinning wheel to display before the result is revealed.

+------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                         |
|                                                                                                      |
| *Do not proceed to the next section until ALL of the following pass:*                                |
|                                                                                                      |
| > [x] A WebSocket client can connect to ws://localhost:8000/ws/seasons/{id}                            |
| >                                                                                                    |
| > [x] Running POST /api/seasons/{id}/advance while a WebSocket is connected pushes events in real-time |
| >                                                                                                    |
| > [x] The probability_distribution event is received BEFORE the competition_result event               |
| >                                                                                                    |
| > [x] All event types listed above are actually pushed during a week simulation                        |
| >                                                                                                    |
| > [x] Multiple clients can connect simultaneously and all receive events                               |
| >                                                                                                    |
| > [x] Disconnecting a client does not crash the server                                                 |
| >                                                                                                    |
| > [x] git commit and TAG as v0.2.0 --- API Complete                                                    |
+------------------------------------------------------------------------------------------------------+

**SECTION 23 STATUS:** [x] Complete - WebSocket connection manager, live event streaming, callback integration, and ordering guarantees are implemented and validated.

**SECTION 24 --- React Project Scaffolding**

*Setting up the frontend foundation*

24.1 Create the React Project

- [x] 1. **From the bb-sim/ root:** npx create-react-app frontend --template typescript (or use Vite: npm create vite@latest frontend -- --template react-ts for faster dev experience).

- [x] 2. **Install dependencies:** cd frontend && npm install tailwindcss \@tailwindcss/vite d3 \@types/d3 recharts axios zustand react-router-dom \@types/react-router-dom

- [x] 3. **Configure Tailwind:** Initialize Tailwind config. Add to content paths. Import in global CSS.

- [x] 4. **Set up project structure:**

> frontend/src/
>
> |-- components/
>
> | |-- layout/ \# AppShell, Sidebar, Header
>
> | |-- houseguest/ \# HouseguestCard, ProfileModal, AttributeBar
>
> | |-- competition/ \# SpinningWheel, CompetitionResults
>
> | |-- relationship/ \# RelationshipWeb, RelationshipDetail
>
> | |-- timeline/ \# WeeklyTimeline, EventCard
>
> | |-- narrative/ \# DiaryRoom, SpeechBubble
>
> | |-- alliance/ \# AllianceTracker, AllianceCard
>
> | |-- producer/ \# ProducerPanel, TwistInjector, AttributeEditor
>
> | |-- controls/ \# SimulationControls, PacingButtons
>
> |-- pages/ \# SeasonSetup, Dashboard, SeasonStats
>
> |-- stores/ \# Zustand stores for state management
>
> |-- services/ \# API client, WebSocket client
>
> |-- hooks/ \# Custom React hooks
>
> |-- types/ \# TypeScript type definitions
>
> |-- utils/ \# Helper functions

- [x] 5. **Create API service:** In frontend/src/services/api.ts, create an Axios instance pointing to http://localhost:8000/api. Define typed functions for every backend endpoint.

- [x] 6. **Create WebSocket service:** In frontend/src/services/websocket.ts, create a connection manager that connects to ws://localhost:8000/ws/seasons/{id}, parses incoming messages, and dispatches them to the Zustand store.

- [x] 7. **Create Zustand stores:** seasonStore (current season, houseguests, relationships), simulationStore (running state, current week, events queue), producerStore (producer mode flag, pending actions).

+--------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                     |
|                                                                                                  |
| *Do not proceed to the next section until ALL of the following pass:*                            |
|                                                                                                  |
| > [x] npm start (or npm run dev) launches the React app at http://localhost:3000                   |
| >                                                                                                |
| > [x] Tailwind CSS is working (add a test class and verify it renders)                             |
| >                                                                                                |
| > [x] API service can successfully call GET /api/seasons from the React app (with backend running) |
| >                                                                                                |
| > [x] WebSocket connection establishes and receives a test message                                 |
| >                                                                                                |
| > [x] Zustand stores are created and accessible from components                                    |
| >                                                                                                |
| > [x] TypeScript compiles without errors                                                           |
| >                                                                                                |
| > [x] git commit this section                                                                      |
+--------------------------------------------------------------------------------------------------+

**SECTION 24 STATUS:** [x] Complete - React/Vite scaffold, Tailwind setup, API/WebSocket services, Zustand stores, and frontend foundation checks are complete.

**SECTION 25 --- Spinning Wheel Component**

*The marquee UI element*

25.1 Create frontend/src/components/competition/SpinningWheel.tsx

- [x] 1. **Props:** entries: Array\<{ id, name, probability, color }\>, winnerId: string | null, onSpinComplete: () =\> void, skipEnabled: boolean.

- [x] 2. **Wheel rendering:** Use SVG or Canvas. Draw a circle divided into arc segments proportional to each entry's probability. Each segment labeled with name and percentage. Color-coded per houseguest.

- [x] 3. **Arrow/pointer:** A fixed pointer at the top (or side) of the wheel. The wheel rotates, not the pointer.

- [x] 4. **Spin animation:** When triggered, spin the wheel with realistic physics: fast initial rotation, gradual deceleration, final landing on the pre-determined winner's segment. Use requestAnimationFrame for smooth animation. Total duration: 3--5 seconds.

- [x] 5. **Pre-calculation:** The winner is already determined by the backend. Calculate the final rotation angle that lands the pointer on the winner's segment. The spin animation is cosmetic---it creates suspense but the outcome is fixed.

- [x] 6. **Skip button:** When clicked, immediately jumps to the final position and calls onSpinComplete.

- [x] 7. **Result display:** After landing, the winner's segment highlights with a glow effect. A callout shows: winner name, probability percentage, and whether it was a favored win or upset (prob \< 15%).

- [x] 8. **Responsive sizing:** The wheel should scale to fit its container.

+---------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                |
|                                                                                             |
| *Do not proceed to the next section until ALL of the following pass:*                       |
|                                                                                             |
| > [x] The wheel renders with correct proportional segments for 6 test entries                 |
| >                                                                                           |
| > [x] Clicking spin triggers a smooth rotation animation that lands on the correct winner     |
| >                                                                                           |
| > [x] Skip button immediately shows the result without animation                              |
| >                                                                                           |
| > [x] Segments are correctly labeled with names and percentages                               |
| >                                                                                           |
| > [x] A 5% probability entry has a visibly narrow slice; a 40% entry has a large slice        |
| >                                                                                           |
| > [x] The result callout correctly identifies upset wins (prob \< 15%)                        |
| >                                                                                           |
| > [x] The component handles edge cases: 2 entries, 10 entries, one entry with 90% probability |
| >                                                                                           |
| > [x] git commit this section                                                                 |
+---------------------------------------------------------------------------------------------+

**SECTION 25 STATUS:** [x] Complete - probability-proportional spinning wheel, deterministic winner landing, skip flow, responsive behavior, and validations are complete.

**SECTION 26 --- Dashboard Layout & Core Panels**

*The main observation interface*

Build each panel as a separate component, then assemble them in the Dashboard page.

26.1 Dashboard Layout (pages/Dashboard.tsx)

-   Tabbed or sidebar navigation between panels: House Overview, Competition Center, Weekly Timeline, Diary Room, Alliance Tracker, Season Stats, Producer Panel

-   Header showing: season name, current week, number of houseguests remaining, simulation status

-   Pacing controls always visible in a footer or header bar

26.2 House Overview Panel

-   Grid of HouseguestCards showing: name, archetype badge, status indicator (safe/nominated/HoH/evicted), key visible stats as small bar charts

-   Click a card to open ProfileModal with: full attribute breakdown (visibility-filtered), 3-scale relationship with every other HG, competition record, voting history

26.3 Competition Center Panel

-   The SpinningWheel component is the centerpiece

-   Below the wheel: historical competition results as a scrollable list, each expandable to show probability distribution

-   Stats view: comp wins per houseguest over time (bar chart)

26.4 Weekly Timeline Panel

-   Vertical timeline of events for the selected week

-   Each event is an expandable card showing: event description, narrative text, relationship changes (as delta values), involved houseguests

-   Week selector to navigate between weeks

26.5 Diary Room Panel

-   Scrollable feed of confessional text entries

-   Filter by houseguest dropdown

-   Each entry tagged with the event it responds to

26.6 Alliance Tracker Panel

-   Cards for each alliance showing: members, formation week, strength meter, secrecy indicator

-   Dissolved alliances shown in a separate "history" section

26.7 Season Stats Panel

-   Recharts visualizations: comp wins over time, threat trajectory per HG, voting history heatmap, relationship evolution line charts

+------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                             |
|                                                                                          |
| *Do not proceed to the next section until ALL of the following pass:*                    |
|                                                                                          |
| > [x] Dashboard loads with all panels accessible via tabs/navigation                       |
| >                                                                                        |
| > [x] House Overview shows all houseguests with correct status indicators                  |
| >                                                                                        |
| > [x] Clicking a houseguest card opens a detailed profile with 3-scale relationships       |
| >                                                                                        |
| > [x] Competition Center displays the spinning wheel and historical results                |
| >                                                                                        |
| > [x] Weekly Timeline renders events in correct chronological order                        |
| >                                                                                        |
| > [x] Diary Room entries are filterable by houseguest                                      |
| >                                                                                        |
| > [x] Alliance Tracker shows active alliances with correct member counts                   |
| >                                                                                        |
| > [x] Season Stats charts render with real data from a completed season                    |
| >                                                                                        |
| > [x] The dashboard updates correctly when the API returns new data after advancing a week |
| >                                                                                        |
| > [x] git commit this section                                                              |
+------------------------------------------------------------------------------------------+

**SECTION 26 STATUS:** [x] Complete - dashboard shell, panel navigation, house overview, competition center, timeline, diary room, alliance tracker, and stats panel are complete.

**SECTION 27 --- Relationship Web Visualization**

*The interactive social map*

27.1 Create frontend/src/components/relationship/RelationshipWeb.tsx

- [x] 1. **D3.js force-directed graph:** Nodes = houseguests. Edges = relationships with significant values. Use D3's force simulation with charge (repulsion), link (attraction based on positive relationships), and center forces.

- [x] 2. **Three overlay modes:** Toggle buttons for Personal Affinity, Strategic Assessment, and Trust. Each mode recolors edges: green = positive, red = negative, thickness = magnitude.

- [x] 3. **Interaction:** Click a node to highlight all its connections. Click an edge to show the detailed relationship breakdown between those two houseguests. Drag nodes to rearrange.

- [x] 4. **Node styling:** Size based on number of connections. Color/border based on status (active, nominated, HoH, evicted). Name label.

+---------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                |
|                                                                                             |
| *Do not proceed to the next section until ALL of the following pass:*                       |
|                                                                                             |
| > [x] The graph renders all active houseguests as nodes                                       |
| >                                                                                           |
| > [x] Edges appear between houseguests with significant relationship values (|value| \> 20) |
| >                                                                                           |
| > [x] Toggling between the three scales changes edge colors and thickness                     |
| >                                                                                           |
| > [x] Clicking a node highlights only its connections                                         |
| >                                                                                           |
| > [x] Clicking an edge shows a popup with all three scale values                              |
| >                                                                                           |
| > [x] Evicted houseguests are visually distinct (faded or smaller)                            |
| >                                                                                           |
| > [x] git commit this section                                                                 |
+---------------------------------------------------------------------------------------------+

**SECTION 27 STATUS:** [x] Complete - D3 relationship web with three overlay modes, interactions, and validation checks is complete.

**SECTION 28 --- Producer Mode Panel**

*Full control over the simulation*

28.1 Create frontend/src/components/producer/ProducerPanel.tsx

-   **Mode toggle:** Producer Mode on/off switch in the header. When off, the panel is hidden.

-   **Twist Injector:** Dropdown to select twist type (Double Eviction, Battle Back, Secret Power, Hacker, Pandora's Box). Target week selector. Inject button that calls the producer API.

-   **Attribute Editor:** Select a houseguest, see all 18 attributes with sliders. Changes call the modify-attribute API. Show a warning about how this affects probabilities.

-   **Force Nomination:** Select HoH, select two nominees. Override button.

-   **Event Trigger:** Select event type (argument, bonding, alliance reveal, Have-Not selection). Select involved houseguests. Trigger button.

-   **Probability Adjuster:** Select a houseguest and a competition. Add a hidden +/- modifier to their comp probability.

+-------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                        |
|                                                                                     |
| *Do not proceed to the next section until ALL of the following pass:*               |
|                                                                                     |
| > [x] Producer Mode toggle shows/hides the panel                                      |
| >                                                                                   |
| > [x] Injecting a Double Eviction twist for the current week flags the week correctly |
| >                                                                                   |
| > [x] Modifying a houseguest's attribute through the editor persists to the database  |
| >                                                                                   |
| > [x] Forcing a nomination overrides the normal probability-based selection           |
| >                                                                                   |
| > [x] Triggering an argument event creates the event and applies modifiers            |
| >                                                                                   |
| > [x] git commit this section                                                         |
+-------------------------------------------------------------------------------------+

**SECTION 28 STATUS:** [x] Complete - producer mode controls (twist injection, attribute editing, force nomination, event trigger, probability adjustment) are complete.

**SECTION 29 --- Simulation Pacing Controls**

*Controlling the speed of time*

29.1 Create frontend/src/components/controls/SimulationControls.tsx

-   **Pacing buttons:** Next Event, Next Competition, Next Ceremony, End of Day, End of Week, Skip N Weeks (with input), End of Season.

-   **Auto-advance toggle:** When on, events advance automatically with a configurable delay (1--5 seconds between events).

-   **Wheel animation toggle:** Enable/disable spinning wheel animation. When disabled, competition results appear instantly.

-   **Integration:** Each button calls the appropriate API endpoint. For granular pacing (event-by-event), the WebSocket stream handles display. For fast-forward modes, the API returns batch results.

-   **State indicators:** Show current phase (HoH Comp, Nominations, Veto, Campaign, Eviction) and day within the week.

+--------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                             |
|                                                                          |
| *Do not proceed to the next section until ALL of the following pass:*    |
|                                                                          |
| > [x] Each pacing button triggers the correct API call                     |
| >                                                                        |
| > [x] Next Event advances by exactly one event and displays it             |
| >                                                                        |
| > [x] End of Week runs the entire remaining week and displays all results  |
| >                                                                        |
| > [x] Auto-advance with 2-second delay displays events sequentially        |
| >                                                                        |
| > [x] Wheel animation toggle correctly enables/disables the spinning wheel |
| >                                                                        |
| > [x] End of Season completes the season and shows the winner              |
| >                                                                        |
| > [x] git commit and TAG as v0.3.0 --- Frontend Complete                   |
+--------------------------------------------------------------------------+

**SECTION 29 STATUS:** [x] Complete - pacing control UI, API integration, auto-advance flow, wheel toggle, and state indicators are complete.

**SECTION 30 --- Twist System Implementation**

*Adding chaos and unpredictability*

30.1 Create Twist Base Class

In backend/engine/, create a twists/ subdirectory with a base class and individual twist modules:

> backend/app/engine/twists/
>
> |-- \_\_init\_\_.py
>
> |-- base_twist.py \# Abstract base class
>
> |-- double_eviction.py
>
> |-- battle_back.py
>
> |-- secret_power.py
>
> |-- hacker.py
>
> |-- pandoras_box.py

Each twist implements: activate(season, week), resolve(season, week), and get_description(). The weekly loop checks for active twists before each phase and delegates to the twist's logic when applicable.

30.2 Implement Each Twist

-   **Double Eviction:** Compresses the weekly loop into a fast cycle. Adds Adaptability bonus modifiers. Two houseguests leave in one week.

-   **Battle Back:** Pools recently evicted houseguests. Runs a special competition among them. Winner re-enters with degraded Trust from all remaining houseguests (-20 to -30 across the board).

-   **Secret Power:** Assigns to a specific houseguest (via special comp or producer). Each week, discovery probability check: holder's Deceptiveness vs. house Perceptiveness.

-   **Hacker:** Winner of special comp gains anonymous power. Can alter nominations or cancel a vote.

-   **Pandora's Box:** Offered to HoH. Risk Tolerance determines open probability. Consequences vary (could be positive or negative for the opener, opposite for the house).

+---------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                |
|                                                                                             |
| *Do not proceed to the next section until ALL of the following pass:*                       |
|                                                                                             |
| > [x] A Double Eviction week evicts exactly 2 houseguests                                     |
| >                                                                                           |
| > [x] Battle Back competition resolves correctly and the winner re-enters with degraded Trust |
| >                                                                                           |
| > [x] Secret Power holder has increasing discovery probability each week                      |
| >                                                                                           |
| > [x] Pandora's Box offer probability correlates with Risk Tolerance                          |
| >                                                                                           |
| > [x] All twists can be triggered via the Producer Panel                                      |
| >                                                                                           |
| > [x] Twists can be scheduled for specific weeks in season config                             |
| >                                                                                           |
| > [x] git commit this section                                                                 |
+---------------------------------------------------------------------------------------------+

**SECTION 30 STATUS:** [x] Complete - modular twist framework, scheduled/producer-triggered twist execution, and section validation checks are complete.

**SECTION 31 --- End-to-End Integration Test**

*Proving everything works together*

> *This is the second critical milestone. If this passes, the full simulation with UI is COMPLETE (except LLM narrative).*

31.1 Full Stack Test Procedure

- [x] 1. **Start the backend:** uvicorn backend.app.main:app --port 8000

- [x] 2. **Start the frontend:** cd frontend && npm start

- [x] 3. **Create a new season via the UI:** 14 houseguests, with 1 Double Eviction scheduled.

- [x] 4. **Verify House Overview:** All 14 houseguests visible with correct archetypes and attributes.

- [x] 5. **Advance week 1 step-by-step:** Use Next Event pacing. Verify: HoH competition shows spinning wheel with probabilities, nominations display, veto shows wheel, eviction shows vote breakdown.

- [x] 6. **Advance weeks 2--4 using End of Week pacing:** Verify weekly timeline populates for each week.

- [x] 7. **Check Relationship Web:** Toggle all three scales. Verify edges reflect game events (nominees should have reduced Trust with HoH).

- [x] 8. **Check Diary Room:** Verify confessionals exist for major events.

- [x] 9. **Switch to Producer Mode:** Inject a Double Eviction for the next week. Advance. Verify 2 evictions occur.

- [x] 10. **Run to End of Season:** Verify finale with jury vote. Winner declared.

- [x] 11. **Check Season Stats:** All charts render with real data.

- [x] 12. **Replay:** Navigate back to week 1 and verify historical data loads correctly.

+--------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                               |
|                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                      |
|                                                                                            |
| > [x] Full season completes through the UI without any errors in browser console or terminal |
| >                                                                                          |
| > [x] Spinning wheel animation works correctly for HoH and Veto comps                        |
| >                                                                                          |
| > [x] Skip button works on the wheel                                                         |
| >                                                                                          |
| > [x] Relationship Web updates after each week's events                                      |
| >                                                                                          |
| > [x] Producer Mode twist injection works end-to-end                                         |
| >                                                                                          |
| > [x] Simulation pacing controls all function correctly                                      |
| >                                                                                          |
| > [x] Season Stats dashboard shows accurate aggregate data                                   |
| >                                                                                          |
| > [x] WebSocket events stream correctly throughout the entire season                         |
| >                                                                                          |
| > [x] The full experience runs in under 60 seconds for a fast-sim season                     |
| >                                                                                          |
| > [x] git commit and TAG as v0.4.0 --- Full Stack Complete                                   |
+--------------------------------------------------------------------------------------------+

**SECTION 31 STATUS:** [x] Complete - full-stack integration validated, pacing and producer workflows verified, and section validation checks are complete.

**SECTION 33 --- Final Polish & Deployment**

*Production readiness*

33.1 Error Handling & Logging

- [x] Add structured logging throughout the backend (use Python's logging module)

- [x] Add error boundaries in React components

- [x] Handle WebSocket disconnection with auto-reconnect

- [x] Add loading states to all UI panels

33.2 Performance Optimization

- [x] Profile a full-season fast-sim and identify bottlenecks

- [x] Add database indexes for any slow queries

- [x] If optional narrative mode is enabled: batch narrative generation to reduce API calls

- [x] Lazy-load Season Stats charts

33.3 Documentation

- [x] Write README.md with setup instructions, architecture overview, and usage guide

- [x] Document all API endpoints (FastAPI auto-generates Swagger docs)

- [x] Add inline code comments for complex probability calculations

33.4 Deployment Configuration

- [x] Create a Dockerfile for the backend (Python + FastAPI)

- [x] Create a build script for the frontend (npm run build)

- [x] Configure CORS for production domain

- [x] Create a docker-compose.yml for one-command startup

+-----------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                          |
|                                                                       |
| *Do not proceed to the next section until ALL of the following pass:* |
|                                                                       |
| > [x] No unhandled exceptions during a full season simulation           |
| >                                                                     |
| > [x] All API endpoints have proper error responses                     |
| >                                                                     |
| > [x] Frontend shows loading indicators while waiting for data          |
| >                                                                     |
| > [x] WebSocket reconnects automatically after connection loss          |
| >                                                                     |
| > [x] Full-season fast-sim completes in under 30 seconds                |
| >                                                                     |
| > [x] README.md is complete and accurate                                |
| >                                                                     |
| > [ ] docker-compose up starts both backend and frontend (compose files are complete; runtime launch pending local Docker install) |
| >                                                                     |
| > [x] git commit this section (v1.0.0 production tag deferred to Section 39 completion) |
+-----------------------------------------------------------------------+

**SECTION 33 STATUS:** [x] Complete - production-readiness hardening, UX resilience upgrades, performance/index tuning, docs refresh, and deployment scaffolding are complete (Docker runtime launch validation is pending local Docker availability).

**SECTION 34 --- Global Houseguest Pool & Persistent Roster**

*Building the shared universe that spans all seasons*

34.1 Database Schema Additions

- [x] 1. **Add `global_houseguests` table:** id (INTEGER PK), name (TEXT), original_season_id (FK), birth_age (INTEGER -- age when first generated), archetype (TEXT), hometown (TEXT), occupation (TEXT), status (TEXT: available/active_in_season/deceased), deceased_at_season (INTEGER NULL), deceased_at_age (INTEGER NULL), seasons_played (INTEGER DEFAULT 0), best_finish (INTEGER NULL), total_comp_wins (INTEGER DEFAULT 0), showmance_partner_id (FK NULL), showmance_status (TEXT: NULL/dating/married/broken_up_amicable/broken_up_badly), interests_json (TEXT), created_at (TIMESTAMP).
- [x] 2. **Add `global_attributes` table:** id (INTEGER PK), global_houseguest_id (FK), stat_name (TEXT), prime_value (INTEGER -- their peak base value), current_base (INTEGER -- after age decline), UNIQUE on (global_houseguest_id, stat_name).
- [x] 3. **Add `season_appearances` table:** id (INTEGER PK), global_houseguest_id (FK), season_id (FK), age_at_entry (INTEGER), finish_position (INTEGER), comp_wins (INTEGER), was_jury (BOOLEAN), was_winner (BOOLEAN), key_moments_json (TEXT), final_relationships_json (TEXT for snapshot of 3-scale relationships at season end).
- [x] 4. **Add `reputation_scores` table:** id (INTEGER PK), global_houseguest_id (FK), threat_base (REAL), strategic_reputation (REAL), social_reputation (REAL), comp_reputation (REAL), updated_after_season_id (FK).
- [x] 5. **Modify existing `houseguests` table:** Add `global_houseguest_id` (FK NULL -> global_houseguests). This links a season-specific HG instance to their persistent identity. NULL for houseguests created before this system existed.
- [x] 6. **Run migration:** Create migration file `003_persistent_universe.sql` with all new tables and the ALTER TABLE on houseguests.

34.2 Create backend/engine/roster.py

- [x] 1. **register_houseguest(houseguest, season_id):** After a season's houseguest is generated (new rookie) or drafted (veteran), create or update their global_houseguests record and link it via global_houseguest_id.
- [x] 2. **get_available_pool(filters):** Query all living, non-active-in-season houseguests. Supports filtering by: age range, archetype, season count, finish history, status.
- [x] 3. **get_houseguest_history(global_id):** Return full cross-season profile: all season_appearances, attribute evolution over time, relationship history, key moments.
- [x] 4. **update_post_season(season_id):** After a season completes, update every participant's global record: increment seasons_played, update best_finish, record comp_wins, snapshot final relationships and key moments into season_appearances.
- [x] 5. **get_deceased():** Return all houseguests with status = deceased, for the memorial/archive view.

34.3 Create backend/app/api/routes_roster.py

- [x] 1. **GET /api/roster** — Returns the full Global Houseguest Pool. Supports query filters: age range, archetype, season count, finish history, status (available/deceased). Supports pagination.
- [x] 2. **GET /api/roster/{global_id}** — Full cross-season profile for one houseguest: all season_appearances, attribute history, relationship snapshots, key moments.
- [x] 3. Register the router in `backend/app/main.py`.

34.4 Create backend/engine/aging.py

- [x] 1. **age_all_houseguests():** Called after each completed season. Increment the effective age of every houseguest in the global pool by 1 year.
- [x] 2. **calculate_age_decline(global_houseguest):** Based on current age, calculate physical stat decline. Apply decline to current_base in global_attributes while preserving prime_value. Decline rates: under 30 = none; 30-39 = -1 to -3/year on physical stats; 40-49 = -2 to -4/year; 50-59 = -3 to -5/year (Game Awareness +1 to +2/decade); 60+ = -4 to -6/year (Social/Strategic stable or slight increase).
- [x] 3. **get_current_age(global_houseguest, current_season_number):** Calculate: birth_age + (current_season_number - original_season_number).
- [x] 4. **get_effective_attributes(global_houseguest):** Return attributes with age decline applied. Physical stats use current_base (declined), mental/social/strategic use prime_value adjusted for experience gains.

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                                      |
|                                                                                                            |
| > [x] All new tables exist in the database after running migration                                           |
| >                                                                                                          |
| > [x] A completed season registers all participants in global_houseguests with correct season_appearances     |
| >                                                                                                          |
| > [x] get_available_pool returns only living, non-active houseguests                                         |
| >                                                                                                          |
| > [x] After 10 completed seasons, a HG originally aged 25 now shows age 35                                  |
| >                                                                                                          |
| > [x] A 45-year-old returnee has measurably lower physical stats than their prime_value                      |
| >                                                                                                          |
| > [x] A 45-year-old's Game Awareness is equal to or slightly higher than their prime_value                   |
| >                                                                                                          |
| > [x] git commit this section                                                                                |
+------------------------------------------------------------------------------------------------------------+

**SECTION 34 STATUS:** [x] Complete - persistent universe schema/migrations, roster lifecycle integration, cross-season history APIs, and age/decline mechanics are fully implemented and validated.

**SECTION 35 --- Veteran Returnee Reputation & Threat System**

*Veterans carry their history into new seasons*

35.1 Create backend/engine/reputation.py

- [x] 1. **calculate_reputation(global_houseguest, season_appearances):** Compute reputation scores based on past performance. Factors: finish_position (winners get highest threat), seasons_played (more seasons = more threat), comp_wins (high comp count = physical threat), strategic moves (key_moments flagged as blindsides or betrayals = strategic threat).
- [x] 2. **calculate_veteran_threat_modifier(veteran, cast_veterans_count):** Base threat from reputation, diluted by veteran density: `individual_threat = base_threat x (1 / sqrt(veteran_count))`. A lone veteran in a house of rookies is terrifying; one of 14 all-stars is just another player.
- [x] 3. **apply_reputation_to_initial_relationships(veteran, all_houseguests, relationships):** When a season starts, modify all other houseguests' initial Strategic Assessment of the veteran based on their threat modifier. High Game Awareness houseguests apply larger adjustments (they recognize the threat); low Game Awareness houseguests may underestimate a dangerous veteran.
- [x] 4. **apply_alliance_magnet_effect(veteran, rookies):** Veterans have elevated alliance_formation probability with rookies. Bonus scaled by veteran's Charisma and rookie's Game Awareness. Rookies want experienced allies; but smart rookies know veterans are also threats.
- [x] 5. **apply_confidence_modifier(veteran):** Past winners and high-finishers get Composure +3 to +8 and Focus +2 to +5. Early boots get Composure -3 to -5. Multi-season veterans get Adaptability +2 to +5 per season played.

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                                      |
|                                                                                                            |
| > [x] A past winner entering a new season has Threat Perception +15 to +25 from other houseguests            |
| >                                                                                                          |
| > [x] That same winner in an All-Stars cast of 14 veterans has roughly halved threat modifier                |
| >                                                                                                          |
| > [x] A first-boot returnee has minimal threat modifier (+0 to +5)                                          |
| >                                                                                                          |
| > [x] Veterans have measurably higher alliance formation probability with rookies than rookies do with each other |
| >                                                                                                          |
| > [x] Confidence modifiers correctly boost past winners and penalize early boots                             |
| >                                                                                                          |
| > [x] git commit this section                                                                                |
+------------------------------------------------------------------------------------------------------------+

**SECTION 35 STATUS:** [x] Complete - veteran reputation scoring, threat dilution, preseason relationship adjustments, alliance magnet effects, and confidence modifiers are fully implemented and validated.

**SECTION 36 --- Between-Season Relationship Decay & Showmance Resolution**

*Relationships evolve even when the cameras are off*

36.1 Create backend/engine/between_seasons.py

- [x] 1. **decay_relationships(returning_pair, years_apart):** For two veterans who shared a past season and both return, load their final relationship values from season_appearances. Apply decay: each scale drifts toward 0 by 15-25% per year apart. Modifiers: high Empathy (80+) halves Personal Affinity decay rate; high Loyalty (80+) halves Trust decay rate; extreme values (|value| > 80) decay at half rate; Strategic Assessment decays at 1.5x rate.
- [x] 2. **resolve_showmance(pair):** If a pair qualifies as a showmance (Personal Affinity > 75 AND Trust > 60 at season end), run a probability roll for off-season outcome. Probabilities influenced by both HGs' Empathy and Loyalty scores. Outcomes: married (20% base, +10% if both Empathy > 70 and Loyalty > 70), still dating (35%), broke up amicably (25%), broke up badly (20%, +10% if either Loyalty < 40). Apply corresponding relationship modifiers. Update showmance_status and showmance_partner_id on global_houseguests.
- [x] 3. **apply_marriage_effects(married_pair):** Reinforce Personal Affinity and Trust (+10 to +20). Elevate other houseguests' Threat Perception toward both (+10 to +15 each -- they're a locked voting bloc).
- [x] 4. **apply_bad_breakup_effects(pair):** Drop Personal Affinity by additional -20 to -40. Drop Trust by -30 to -50. Set elevated argument probability between them for first 2 weeks of the new season.
- [x] 5. **process_all_between_season(season_id, new_cast):** For every pair of veterans in the new cast who shared a previous season, run decay_relationships. For any showmance pairs, run resolve_showmance. Apply all results to the new season's initial relationship values.

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                                      |
|                                                                                                            |
| > [x] Two veterans 3 years apart have relationships decayed roughly 45-75% toward zero from their final values |
| >                                                                                                          |
| > [x] A high-Empathy HG (85) retains more Personal Affinity than a low-Empathy HG (30) after same time gap  |
| >                                                                                                          |
| > [x] A showmance pair produces one of the four outcomes with correct probability distribution (test 1000x)  |
| >                                                                                                          |
| > [x] A married couple entering a new season has elevated Threat Perception from other houseguests           |
| >                                                                                                          |
| > [x] A bad-breakup pair has negative Personal Affinity and elevated argument probability                    |
| >                                                                                                          |
| > [x] git commit this section                                                                                |
+------------------------------------------------------------------------------------------------------------+

**SECTION 36 STATUS:** [x] Complete - between-season relationship decay, showmance resolution, marriage/breakup outcomes, and preseason veteran-pair carryover processing are fully implemented and validated.

**SECTION 37 --- Mortality System**

*The universe has stakes -- even off-screen*

37.1 Create backend/engine/mortality.py

- [x] 1. **run_mortality_check(all_global_houseguests, current_season_number):** Called after each completed season. For every living houseguest in the pool, calculate their current age and run a mortality probability roll. Mortality rates: under 40 = 0.01%; 40-49 = 0.05%; 50-59 = 0.2%; 60-69 = 0.8%; 70-79 = 2.5%; 80-89 = 8%; 90-99 = 20%; 100+ = 40%.
- [x] 2. **process_death(global_houseguest, season_number):** Set status to "deceased". Record deceased_at_season and deceased_at_age. If they had a showmance partner, update the partner's record (partner becomes "widowed" -- apply a Personal Affinity modifier to the partner if they return: deep emotional scar, +15 to Empathy permanently as a character growth moment).
- [x] 3. **get_mortality_probability(age):** Returns the annual probability for a given age. Uses the tiered rates above with linear interpolation within tiers for smoother transitions.

37.2 Frontend: Deceased HG Display

- [x] 1. **Roster browser:** Deceased houseguests appear greyed out with a "Deceased" badge. Cannot be selected for drafting. Still clickable to view full profile.
- [x] 2. **Profile page:** Shows "Deceased" prominently at the top with age at death and the season during which they passed. Full history remains accessible below.
- [x] 3. **Season archive:** If a deceased HG appeared in a past season, their card in that season's history shows normally (they were alive then) but with a small memorial indicator.

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                                      |
|                                                                                                            |
| > [x] Running 1000 mortality checks on a 25-year-old produces approximately 0-1 deaths (0.01% rate)         |
| >                                                                                                          |
| > [x] Running 1000 mortality checks on an 85-year-old produces approximately 70-90 deaths (8% rate)         |
| >                                                                                                          |
| > [x] A deceased houseguest's status is "deceased" and they cannot be drafted                                |
| >                                                                                                          |
| > [x] A deceased HG's profile still shows their full cross-season history                                   |
| >                                                                                                          |
| > [x] After simulating 50 seasons (50 years), the original cast from Season 1 (originally aged 21-45) has some deceased members if they would now be 71-95 |
| >                                                                                                          |
| > [x] git commit this section                                                                                |
+------------------------------------------------------------------------------------------------------------+

**SECTION 37 STATUS:** [x] Complete - mortality probability system, death/widow processing, and deceased roster/archive UI handling are fully implemented and validated.

**SECTION 38 --- Updated Season Creation Flow & Archive UI**

*Bringing it all together in the user experience*

38.1 Update Season Creation API & UI

- [x] 1. **Update POST /api/seasons** to accept a `draft` array in the config: `[{global_houseguest_id: 5}, {global_houseguest_id: 12}, ...]` for veterans, plus `{generate: true, count: 8}` for rookies.
- [x] 2. **Create GET /api/roster** endpoint: Returns the full Global Houseguest Pool with filters (age, archetype, status, season history). Supports pagination.
- [x] 3. **Create GET /api/roster/{global_id}** endpoint: Full cross-season profile for one houseguest.
- [x] 4. **Create GET /api/archive** endpoint: List all completed seasons with summary data (winner, houseguest count, notable moments).
- [x] 5. **Create GET /api/archive/{season_id}** endpoint: Full season history with key moments, standings, alliance history, and final relationship states.
- [x] 6. **Frontend: Season Setup page update:** Add a "Draft Veterans" step with a searchable, filterable roster browser. Show each veteran's age, archetype, seasons played, best finish, and status. Allow drag-and-drop or click-to-add. Show remaining rookie slots to be auto-generated. Allow manual attribute editing for any houseguest before launch.
- [x] 7. **Frontend: Archive panel:** New top-level navigation tab. Browse past seasons as cards showing winner, season number, and year. Click to explore full history. Browse the Global Roster separately -- see all houseguests across all seasons with their cumulative profiles.
- [x] 8. **Frontend: Memorial section:** Within the roster browser, a "Memorial" filter shows all deceased houseguests with their greyed-out profiles.

38.2 Create backend/app/api/routes_archive.py

- [x] 1. **GET /api/archive** — List all completed seasons with summary data: winner, houseguest count, season number, notable moments.
- [x] 2. **GET /api/archive/{season_id}** — Full season history: key moments, final standings, alliance history, final relationship states.
- [x] 3. Register the router in `backend/app/main.py`.

38.3 Post-Season Processing Pipeline

After every season completes, the following pipeline runs automatically:

1.  Register all new houseguests in the Global Pool
2.  Update all participants' global records (season_appearances, comp_wins, best_finish)
3.  Calculate and store reputation scores for all participants
4.  Snapshot final relationships for all pairs
5.  Flag key moments (blindsides, upsets, betrayals) in season_appearances
6.  Age all houseguests in the pool by 1 year
7.  Apply age-based attribute decline to all houseguests
8.  Run mortality check on all living houseguests
9.  Resolve any active showmances (marriage/breakup probability)
10. Create the season archive entry

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *Do not proceed to the next section until ALL of the following pass:*                                      |
|                                                                                                            |
| > [x] Creating a season with 6 drafted veterans and 8 generated rookies works end-to-end                    |
| >                                                                                                          |
| > [x] Veterans enter with correct age, declined physical stats, and reputation-based threat modifiers        |
| >                                                                                                          |
| > [x] Veteran pairs who shared a past season have decayed but nonzero relationship values                   |
| >                                                                                                          |
| > [x] The Archive panel shows all completed seasons with correct summaries                                   |
| >                                                                                                          |
| > [x] Clicking a past season shows key moments, standings, alliance history, and final relationship states   |
| >                                                                                                          |
| > [x] The Global Roster browser shows all houseguests with cross-season history                              |
| >                                                                                                          |
| > [x] Deceased houseguests are greyed out, show "Deceased", and cannot be drafted                            |
| >                                                                                                          |
| > [x] The full post-season pipeline (steps 1-10) runs without errors after completing a season               |
| >                                                                                                          |
| > [x] Running 5 seasons back-to-back produces a growing Global Pool with correct aging and history           |
| >                                                                                                          |
| > [x] git commit and TAG as v0.5.0 --- Persistent Universe Complete                                         |
+------------------------------------------------------------------------------------------------------------+

**SECTION 38 STATUS:** [x] Complete - mixed veteran/rookie season creation, roster and archive APIs, archive UI, memorial filtering, and persistent-universe post-season pipeline integration are fully implemented and validated.

**SECTION 39 --- Reliability, Reproducibility & Hardening**

*Plugging the gaps that would bite you in real usage*

> This section addresses six operational concerns identified during review. None of these block initial development, but all should be implemented before you consider the project "production-ready" (v1.0.0). Integrate these into the relevant existing sections as you build, or tackle them as a batch after Section 37.

39.1 Simulation Concurrency Lock

**The problem:** If you click "Advance Week" twice quickly, or trigger "Run Full Season" while a WebSocket-driven advance is already in progress, two threads could mutate the same season simultaneously, corrupting game state.

**The fix:**

- [x] 1. **Create a per-season asyncio lock** in the FastAPI application state. When any simulation-advancing endpoint is called (`POST /advance`, `POST /run-full`, or any producer mutation), acquire the lock for that season_id first.
- [x] 2. **If the lock is already held**, return HTTP 409 Conflict with a message: "Simulation is already advancing for this season. Please wait."
- [x] 3. **Implement in backend/app/api/routes_season.py and routes_producer.py.** Use a dict of `asyncio.Lock` objects keyed by season_id, managed in app state.
- [x] 4. **Frontend guard:** Disable pacing buttons while a simulation advance is in-flight. Re-enable on WebSocket `week_complete` or `season_complete` event.

39.2 Snapshot Restore & Replay Workflow

**The problem:** Section 17 defines `create_snapshot()` but never defines how to restore one. The roadmap promises replay/rewind but the gameplan has no `restore_snapshot()` function or API endpoint.

**The fix:**

- [x] 1. **Create `restore_snapshot(season_id, week_number)` in backend/engine/season_manager.py.** This function: loads the snapshot blob from the snapshots table, deserializes it, deletes all game data after the target week (weeks, events, competitions, votes, modifiers, narrative entries with week > target), restores houseguest statuses and attributes to their snapshot values, sets season.current_week to the target week.
- [x] 2. **Add API endpoint:** `POST /api/seasons/{id}/rewind/{week_number}` -- calls restore_snapshot, returns the restored season state.
- [x] 3. **Add frontend support:** In the Weekly Timeline panel, add a "Rewind to this week" button on each historical week card. Clicking it calls the rewind endpoint and refreshes the dashboard.
- [x] 4. **Safety:** The rewind endpoint should require Producer Mode to be active (it's a destructive operation that deletes future data).

39.3 Persisted RNG Seed for Exact Reproducibility

**The problem:** The probability engine accepts an optional `random_seed` for individual rolls, but the season config doesn't persist a master RNG seed. This means you can never exactly reproduce a full season -- useful for debugging, testing, and "what if I rewind and replay" scenarios.

**The fix:**

- [x] 1. **Add `rng_seed` (INTEGER) to the seasons table.** When creating a season, generate a random seed (or accept one from the user) and store it.
- [x] 2. **Thread the seed through the simulation.** In `season_manager.create_season()`, initialize a Python `random.Random(seed)` instance. Pass this RNG instance (not the global random module) to every function that makes probability rolls: competition resolution, vote casting, social interactions, alliance formation, modifier magnitude randomization.
- [x] 3. **Update create_season config** to accept an optional `seed` parameter. If not provided, generate one randomly and persist it.
- [x] 4. **Validation:** Running `create_season(config={..., seed=42})` twice should produce byte-identical seasons with the same outcomes.
- [x] 5. **Display:** Show the season seed in the Season Stats panel so the user can copy it for replay.

39.4 Lightweight API Key Guard on Producer Routes

**The problem:** This is a local, single-user application -- full JWT authentication is over-engineering. But producer endpoints can mutate game state destructively (force nominations, modify attributes, inject twists), and accidental calls from browser dev tools or stale tabs could corrupt a season.

**The fix:**

- [x] 1. **Add `PRODUCER_API_KEY` to .env.** Generate a random string on first setup.
- [x] 2. **Create a FastAPI dependency** (`verify_producer_key`) that checks for a `X-Producer-Key` header on all `/producer/*` routes. Returns 403 if missing or incorrect.
- [x] 3. **Frontend:** Store the key in the Zustand producer store (loaded from a config endpoint or environment variable at startup). Attach it to all producer API calls automatically.
- [x] 4. **This is NOT security against attackers** -- it's a guard against accidental misuse. If you later deploy this on a network, upgrade to proper session-based auth.

39.5 Forward-Compatible Migration Strategy

**The problem:** The current plan has `init_database()` (create all tables) and `reset_database()` (drop everything). This works during development but becomes dangerous once you have saved seasons you don't want to lose. If you change the schema (add a column, rename a table), there's no safe upgrade path.

**The fix:**

- [x] 1. **Create a `schema_version` table** with a single row tracking the current version number.
- [x] 2. **Create a `migrations/` directory** inside `backend/db/` with numbered migration files: `001_initial.sql`, `002_add_rng_seed.sql`, etc.
- [x] 3. **Modify `init_database()`** to check the current schema_version and apply only migrations newer than the current version, in order.
- [x] 4. **Each migration file** contains SQL statements for the forward migration. For this project's scale, rollback scripts are not necessary -- just keep database backups before running migrations.
- [x] 5. **This is intentionally simpler than Alembic.** You're using SQLite for a single-user app; a lightweight numbered-SQL approach is appropriate.

39.6 CI Quality Gate (Optional but Recommended)

**The problem:** The gameplan relies on manual "git commit this section" checkpoints. If you skip a validation step or introduce a regression, there's no automated safety net.

**The fix:**

- [x] 1. **Create `.github/workflows/ci.yml`** (or equivalent for your Git hosting):
    - **Lint:** `ruff check backend/` (install ruff via pip)
    - **Type check:** `mypy backend/app/ --ignore-missing-imports` (install mypy)
    - **Tests:** `pytest backend/tests/ -v --tb=short`
    - **Frontend lint:** `cd frontend && npm run lint` (ESLint, configured in Section 23)
    - **Frontend build:** `cd frontend && npm run build` (catches TypeScript errors)
- [x] 2. **Add to requirements.txt:** `ruff>=0.1.0` and `mypy>=1.7.0`
- [x] 3. **Create `pyproject.toml`** with ruff and mypy configuration (line length, target Python version, excluded directories).
- [x] 4. **Add a pre-commit hook** (optional): `pip install pre-commit`, create `.pre-commit-config.yaml` with ruff and mypy hooks.
- [x] 5. **This runs automatically on every push/PR** and catches regressions before they compound.

+------------------------------------------------------------------------------------------------------------+
| **[OK] VALIDATION CHECKPOINT**                                                                               |
|                                                                                                            |
| *Do not proceed to tagging v1.0.0 until ALL of the following pass:*                                       |
|                                                                                                            |
| > [x] Clicking "Advance Week" twice rapidly returns 409 on the second call (concurrency lock works)          |
| >                                                                                                          |
| > [x] restore_snapshot(season_id, week_3) restores the season to week 3 state with all future data removed   |
| >                                                                                                          |
| > [x] POST /api/seasons/{id}/rewind/3 works from the frontend and refreshes the dashboard                   |
| >                                                                                                          |
| > [x] Creating two seasons with seed=42 produces identical outcomes (same winner, same eviction order)       |
| >                                                                                                          |
| > [x] Producer routes return 403 when X-Producer-Key header is missing                                      |
| >                                                                                                          |
| > [x] Adding a new migration file and running init_database upgrades the schema without data loss            |
| >                                                                                                          |
| > [x] CI pipeline passes: ruff, mypy, pytest, frontend lint, frontend build all green                        |
| >                                                                                                          |
| > [x] git commit and confirm v1.0.0 tag is earned                                                           |
+------------------------------------------------------------------------------------------------------------+

**SECTION 39 STATUS:** [x] Complete - concurrency locking, snapshot rewind workflow, persisted RNG seed replay, producer API key guard, forward migration strategy, and CI quality gate are fully implemented and validated.

---

# CHAPTER 2: Advanced Mathematical Systems & Narrative Engine Implementation

*Chapter 1 (Sections 0-39) built the core simulation from an empty folder to a production-ready application. Chapter 2 upgrades the mathematical internals and narrative layer with the Ticket System, Attribute Correlations, and four new dynamic systems, plus the Rule-Based Event Engine.*

*Reference documents for this chapter: Attribute Correlation & Ticket System Specification v2, Rule-Based Event Engine Specification v2.*

---

### CHAPTER 2 RECONCILIATION LIST (ACTUAL CODEBASE AUTHORITY)

The following discrepancies were identified by reading the real codebase. These adjustments are now the source of truth for Chapter 2 implementation:

- [x] 1. Probability math already lives in `backend/app/engine/probability.py`, not `probability_engine.py`.
- [x] 2. Competition scoring input currently comes from `backend/app/engine/attributes.py:get_competition_scores`, then resolved in `backend/app/engine/competitions.py:resolve_competition`.
- [x] 3. Nomination logic is in `backend/app/engine/nominations.py` (`calculate_nomination_probabilities`, `select_nominees`, `calculate_veto_decision_probability`, `select_replacement_nominee`).
- [x] 4. Voting logic is in `backend/app/engine/voting.py` (`calculate_vote_probability`, `run_eviction_vote`).
- [x] 5. Alliance fracture/secrecy logic already exists in `backend/app/engine/alliances.py` (`check_fracture`, `check_secrecy`), with calls from `backend/app/engine/social.py`.
- [x] 6. Weekly orchestration is centralized in `backend/app/engine/weekly_loop.py:run_week`.
- [x] 7. Finale jury resolution is centralized in `backend/app/engine/season_manager.py:run_finale` using jury-perception ticket building (`build_jury_vote_tickets`) and tie-break handling.
- [x] 8. Narrative entrypoints remain in `backend/app/engine/narrative.py` as compatibility wrappers, with v2 templates in `data/events/*` and fallback support during transition.
- [x] 9. Database migration system is numbered SQL files in `backend/db/migrations/` and applied by `backend/db/migrations.py:init_database`.
- [x] 10. Current schema includes `jury_votes`, `snapshots`, `threat_heat`, `winning_streak`, `streak_last_win_week`, alliance `integrity`, `jury_respect`, and `jury_bitterness`.
- [x] 11. Alliance model (`backend/app/models/alliance.py`) includes `strength`, `secrecy`, `integrity`, and `fracture_risk`.
- [x] 12. Import style is absolute package imports (`from backend.app...`), not relative package-local imports.
- [x] 13. Engine modules currently mix computation + DB persistence; Chapter 2 must integrate with this existing pattern unless explicitly refactored.
- [x] 14. No central `constants.py` exists; constants are currently module-local. Chapter 2 constants should be introduced in a way that matches this codebase.
- [x] 15. Existing frontend alliance UI/types are `frontend/src/components/alliance/AllianceTracker.tsx`, `AllianceCard.tsx`, and `frontend/src/types/simulation.ts`; integrity/fracture risk fields are present.
- [x] 16. Existing profile UI is `frontend/src/components/houseguest/ProfileModal.tsx`; drift indicators are present.
- [x] 17. Existing producer probability adjustment maps categories to attributes in `backend/app/api/routes_producer.py:_adjustment_stat_for_category`.
- [x] 18. Existing cast generation is in `backend/app/generation/generator.py:generate_attributes`; this is where correlation logic must be integrated.

---

### CHAPTER 2 COMPLIANCE PROTOCOL (RECONCILED)

**PHASE 1: Codebase Reconciliation (before every section)**
- [x] 1. Read target files/functions listed in this section before editing.
- [x] 2. Record any new assumption mismatch in a short note under this chapter.
- [x] 3. Update section steps to real filenames/signatures first, then code.

**PHASE 2: Architecture Compliance (before every file)**
- [x] 1. Keep absolute imports (`backend.app...`) and existing Pydantic/dataclass conventions.
- [x] 2. Keep deterministic RNG threading (`rng: Random`) at orchestration boundaries.
- [x] 3. Keep schema changes in numbered SQL migrations + schema.sql sync.
- [x] 4. Preserve existing API response contracts unless explicitly versioned.
- [x] 5. Keep backward compatibility for existing tests where possible.

**PHASE 3: Post-Implementation Verification (after every section)**
- [x] 1. Run all backend tests: `pytest backend/tests -v --tb=short`.
- [x] 2. Run targeted section tests and add new tests when behavior changes.
- [x] 3. Verify no regressions in `routes_season.py` week serialization and frontend payload assumptions.
- [x] 4. Verify migrations apply cleanly on a fresh DB and existing DB.

---

**SECTION 40 --- Attribute Correlation Engine (Reconciled Targets)**

40.1 New files
- [x] 1. Create `backend/app/engine/correlations.py` with `StandardCorrelation`, `BellCurveCorrelation`, and `CoinFlipCorrelation`.
- [x] 2. Create `backend/app/engine/correlation_matrix.py` with:
- [x] 3. Correlation definitions keyed by `AttributeName` pairs.
- [x] 4. Archetype anchor definitions keyed by existing archetype names from `backend/app/generation/archetypes.py`.

40.2 Integrations to real code
- [x] 1. Update `backend/app/generation/generator.py:generate_attributes` to use a correlated generation pipeline.
- [x] 2. Keep return type `AttributeSet` unchanged.
- [x] 3. Preserve existing DB insertion flow in `_generate_houseguest_with_connection`.
- [x] 4. Keep global bounds clamp behavior (`1..100`) intact.

40.3 Tests
- [x] 1. Add/expand tests in `backend/tests/test_generation.py` for correlations and seed determinism.
- [x] 2. Add a dedicated test module (for example `backend/tests/test_section40_correlations.py`) for correlation math behaviors.

Validation checkpoint:
- [x] Correlated attributes produce expected directionality for defined pairs.
- [x] Seeded generation remains deterministic for identical seeds.
- [x] No generated stat escapes `1..100`.

**SECTION 40 STATUS:** [x] Complete - correlation engine implemented with StandardCorrelation, BellCurveCorrelation (including peak/fade/inversion behavior), and CoinFlipCorrelation types; archetype anchors defined for all 9 archetypes; generate_attributes updated to the correlated pipeline; Section 40 tests pass and the full backend suite is green (currently 160 passing tests).

---

**SECTION 41 --- Ticket Calculation Engine (Reconciled Targets)**

41.1 New files
- [x] 1. Create `backend/app/engine/ticket_calculations.py` for ticket primitives.
- [x] 2. Create `backend/app/engine/ticket_contexts.py` for competition, nomination, vote, and veto tables.

41.2 Integrations to real code
- [x] 1. Update `backend/app/engine/attributes.py:get_competition_scores` to produce ticket-friendly blended values (or add new helper and keep compatibility wrapper).
- [x] 2. Update `backend/app/engine/competitions.py:resolve_competition` to resolve outcomes through ticket pools while preserving persisted `probability_distribution_json` contract.
- [x] 3. Update `backend/app/engine/nominations.py` to use multiplier-based nomination tickets.
- [x] 4. Update `backend/app/engine/voting.py` to use two-bucket ticket decisions (still returning `(prob_a, prob_b)`).
- [x] 5. Update veto decision path in `backend/app/engine/nominations.py:calculate_veto_decision_probability` to three-bucket tickets.
- [x] 6. Keep `backend/app/engine/probability.py:weighted_random_select` as the weighted chooser unless replacement is fully backward compatible.

41.3 Tests
- [x] 1. Update `backend/tests/test_competitions.py` for ticket-based expectations.
- [x] 2. Update `backend/tests/test_nominations.py` for nomination ticket behavior.
- [x] 3. Update `backend/tests/test_voting.py` for vote-ticket behavior.

Validation checkpoint:
- [x] Competition, nomination, voting, and veto all use ticket math with deterministic seeded outcomes.
- [x] Existing endpoint payload shapes remain intact.

**SECTION 41 STATUS:** [x] Complete - ticket calculation primitives and context tables are implemented; competitions, nominations, voting, and veto now resolve through ticket math while preserving existing API payload contracts and deterministic seeded outcomes.

---

**SECTION 42 --- Threat Heat System (Reconciled Targets)**

42.1 Schema changes
- [x] 1. Add migration `backend/db/migrations/004_threat_heat.sql`.
- [x] 2. Add columns to `houseguests`: `threat_heat` REAL default `0`, `winning_streak` INTEGER default `0`, `streak_last_win_week` INTEGER null.
- [x] 3. Mirror schema updates in `backend/db/schema.sql`.

42.2 New file
- [x] 1. Create `backend/app/engine/threat_heat.py` with update/decay/multiplier helpers.

42.3 Integrations to real code
- [x] 1. Integrate into `backend/app/engine/nominations.py` scoring path.
- [x] 2. Integrate into `backend/app/engine/voting.py` score adjustments.
- [x] 3. Integrate into `backend/app/engine/alliances.py` formation probability.
- [x] 4. Integrate updates/decay calls into `backend/app/engine/weekly_loop.py:run_week`.

42.4 Tests
- [x] 1. Add new tests for heat accumulation, streak growth, and decay behavior.
- [x] 2. Confirm heat bounds `0..100` and deterministic updates.

**SECTION 42 STATUS:** [x] Complete - threat heat schema columns and migration are implemented; `threat_heat.py` now provides bounded update/decay/multiplier helpers; nomination, voting, alliance formation, and weekly loop are integrated with threat heat; Section 42 tests pass and full backend verification is green.

---

**SECTION 43 --- Alliance Integrity & Dynamic Fracturing (Reconciled Targets)**

43.1 Schema/model changes
- [x] 1. Add migration `backend/db/migrations/005_alliance_integrity.sql` to add `integrity` (and any needed fracture metadata) to `alliances`.
- [x] 2. Update `backend/app/models/alliance.py` to include new integrity fields.

43.2 Engine integration
- [x] 1. Create `backend/app/engine/alliance_integrity.py` for integrity math and fracture outcomes.
- [x] 2. Wire `backend/app/engine/alliances.py:update_alliance_strength` and `check_fracture` to integrity-first logic.
- [x] 3. Keep compatibility with existing calls in `backend/app/engine/social.py`.

43.3 API/frontend integration
- [x] 1. Update `/api/seasons/{season_id}/alliances` payload fields as needed.
- [x] 2. Update `frontend/src/types/simulation.ts` alliance type.
- [x] 3. Update `frontend/src/components/alliance/AllianceCard.tsx` and `AllianceTracker.tsx` to display integrity/risk.

Validation checkpoint:
- [x] Integrity values persist and display correctly.
- [x] Fracture outcomes occur with configured weighted distribution.

**SECTION 43 STATUS:** [x] Complete - alliance integrity and fracture metadata are persisted in schema/model; integrity-first fracture math and weighted outcomes are implemented via `alliance_integrity.py` and integrated in `alliances.py` + `social.py`; alliance API payloads include the new fields and frontend alliance views now display integrity/risk.

---

**SECTION 44 --- Personality Drift System (Reconciled Targets)**

44.1 Schema changes
- [x] 1. Add migration `backend/db/migrations/006_personality_drift.sql` for drift tracking table(s) (for example per-week drift ledger).

44.2 New file
- [x] 1. Create `backend/app/engine/personality_drift.py` with weekly drift calculation/application/summary helpers.

44.3 Integrations to real code
- [x] 1. Call drift processing near end of `backend/app/engine/weekly_loop.py:run_week`.
- [x] 2. Integrate persistence into post-season flow (`backend/app/engine/roster.py:update_post_season` and/or season finale flow in `season_manager.py`).

44.4 API/frontend integration
- [x] 1. Expose drift summary in season/houseguest payloads where appropriate.
- [x] 2. Update `frontend/src/types/simulation.ts` and `frontend/src/components/houseguest/ProfileModal.tsx` for drift indicators.

Validation checkpoint:
- [x] Weekly and seasonal drift caps enforced.
- [x] Drift persists into global roster history.

**SECTION 44 STATUS:** [x] Complete - weekly personality drift ledger and engine are implemented with weekly + seasonal caps; drift now runs at the end of each week, drift summaries are exposed in houseguest payloads and ProfileModal indicators, and post-season roster sync now persists drifted base stats into global attribute baselines.

---

**SECTION 45 --- Jury Perception Evolution (Reconciled Targets)**

45.1 Schema changes
- [x] 1. Add migration `backend/db/migrations/007_jury_perception.sql` creating `jury_respect` and `jury_bitterness` tables.
- [x] 2. Keep existing `jury_votes` table for final vote logging.

45.2 New file
- [x] 1. Create `backend/app/engine/jury_perception.py` for initialization, weekly evolution, and ticket vote building.

45.3 Integrations to real code
- [x] 1. Update `backend/app/engine/season_manager.py:run_finale` to replace `_jury_vote_scores` path with jury perception ticket logic.
- [x] 2. Add weekly jury evolution hook during post-eviction weeks in `backend/app/engine/weekly_loop.py` or a season-manager orchestration layer.

45.4 Tests
- [x] 1. Add tests for respect/bitterness initialization and decay.
- [x] 2. Add finale vote tests validating new jury-ticket behavior and logging.

**SECTION 45 STATUS:** [x] Complete - jury perception tables and migration are implemented; `jury_perception.py` now initializes/evolves juror respect and bitterness with personality-driven decay and groupthink influence; `run_finale` now uses jury-ticket distributions derived from juror perception; weekly jury evolution is hooked into the post-eviction flow; and Section 45 tests validate initialization/decay plus finale vote logging behavior.

---

**SECTION 46 --- Rule-Based Event Engine Core (Reconciled Targets)**

46.1 New data layout
- [x] 1. Add `data/events/_schema.json`.
- [x] 2. Add category folders under `data/events/` for v2 templates.
- [x] 3. Keep existing `data/templates/` during transition until weekly loop fully migrates.

46.2 New engine files
- [x] 1. Create `backend/app/engine/event_conditions.py`.
- [x] 2. Create `backend/app/engine/event_state_changes.py`.
- [x] 3. Create `backend/app/engine/event_engine.py`.
- [x] 4. Create `backend/app/engine/narrative_continuity.py`.
- [x] 5. Create `backend/app/engine/emotional_state.py`.

46.3 Integration strategy with existing narrative module
- [x] 1. Keep public narrative entrypoints (`generate_narrative`, `generate_confessional`) in `backend/app/engine/narrative.py` as compatibility wrappers.
- [x] 2. Gradually route weekly narrative generation from `weekly_loop.py` to the new rule-based event engine.
- [x] 3. Preserve `narrative_log` persistence contract.

Validation checkpoint:
- [x] Event templates validate against schema.
- [x] Weekly loop emits coherent narrative with continuity placeholders resolved.

**SECTION 46 STATUS:** [x] Complete - the v2 rule-based event engine core is implemented with a new `data/events` schema and category layout, new condition/continuity/emotion/state-change modules, compatibility wrappers in `narrative.py`, cooldown-aware tiered template selection in `event_engine.py`, and passing Section 46 + regression tests confirming schema validation and resolved continuity placeholders.

---

**SECTION 47 --- Event Template Library (Initial Content) (Reconciled Targets)**

47.1 Template content rollout
- [x] 1. Build tiered template inventory in `data/events/` (fallback, standard, specific).
- [x] 2. Ensure mandatory narrative moments always have fallback coverage.

47.2 Cooldown/freshness
- [x] 1. Add per-template and tag-level cooldown controls in `event_engine.py`.
- [x] 2. Add season freshness weighting.

47.3 Weekly loop integration
- [x] 1. Replace direct template selection calls in `backend/app/engine/weekly_loop.py` with rule-based event firing at competition, nomination, veto, eviction, and social beats.
- [x] 2. Maintain backward-compatible API payloads consumed by frontend timeline/diary components.

47.4 Validation
- [x] 1. Full season produces narrative output for all major moments.
- [x] 2. No unresolved placeholders appear.
- [x] 3. Cross-season runs show reduced repetition.

**SECTION 47 STATUS:** [x] Complete - the event template library now has expanded tiered inventories (specific/standard/fallback) across all major categories with mandatory fallback coverage enforced by validator checks; `event_engine.py` now supports per-template cooldowns, tag-level cooldowns, and season freshness weighting; `weekly_loop.py` now fires rule-based narrative generation for competition, nomination, veto, eviction, and social beats while preserving existing callback payload shapes; and Section 47 regression/validation tests confirm major-moment coverage, no unresolved placeholders, and reduced repetition behavior.

---

**CHAPTER 2 IMPLEMENTATION COMPLETE**

- [x] Sections 40-47 complete
- [x] Reconciled targets implemented against real codebase
- [x] All regression + section tests passing
- [x] Milestone tag `v2.0.0` ready
