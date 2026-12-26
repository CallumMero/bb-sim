> Historical plan: retained for rationale and earlier implementation detail. For current status and release obligations, use [current state](current-state.md), [release scope](release-scope.md) and the [completion checklist](product-completion-checklist.md). Old checkmarks and counts are not current acceptance evidence.

**BIG BROTHER SIMULATION**

Development Roadmap & System Architecture

*A Text-Based AI-Driven Simulation Engine*

Python Backend - SQLite Persistence - FastAPI + React Frontend

Probability-Driven Outcomes - Weighted math baseline with LLM features deferred in the current implementation

Version 2.0 | March 2026

> Renovation note: the current codebase uses the deterministic/probability-driven engine plus template narrative. References to hybrid LLM decision-making in this roadmap are design-history context, not the active runtime baseline.

> **NARRATIVE DIRECTION UPDATE (2026-06-13):** The LLM narrative track has been dropped and is not required to run. Narrative generation comes from the rule-based event template library. See docs/senior-review-and-event-library-plan.md for the full plan and docs/decisions/2026-06-13-drop-llm-adopt-event-library.md for the decision record.

Table of Contents

**1. Project Overview & Vision**

**2. Core Design Principle: Probability-Driven Outcomes**

**3. Technology Stack & Architecture**

**4. The Attribute System (Deep Dive)**

**5. The Probability Engine**

**6. Relationship & Alliance Engine (3-Scale Model)**

**7. Similarity Bonuses & Hidden Modifiers**

**8. Competition Mechanics & Spinning Wheel**

**9. Weekly Game Loop & Event System**

**10. Voting, Eviction & Jury Mechanics**

**11. Narrative & Dialogue Generation Engine (Phased)**

**12. Temporary Modifiers & Event Feedback**

**13. Twists & Special Powers System**

**14. Observer & Producer Mode**

**15. Browser UI Design (React Dashboard)**

**16. Development Phases (6-Phase Roadmap)**

**17. Risk Assessment & Mitigations**

**18. Persistent Universe: Season Archive, Aging & Mortality**

**19. Future Expansion Possibilities**

1. Project Overview & Vision

1.1 What We Are Building

A fully autonomous Big Brother simulation engine in which AI-controlled houseguests live, compete, strategize, betray, and vote each other out over the course of a configurable season. The simulation is fundamentally probability-driven: attributes do not determine outcomes directly but instead shape the odds. A houseguest with 90 Strength does not automatically win a physical competition---they have a very high probability of winning, but an underdog with 30 Strength still has a real, if slim, chance. Every outcome in the game---competitions, votes, alliance formation, arguments, betrayals---is resolved through weighted probability rolls.

The player operates as an observer or producer, watching events unfold through a polished React-based browser dashboard served by a FastAPI backend. Competitions feature an animated spinning wheel that visualizes each competitor's probability slice before landing on a winner. Relationships are tracked across three independent scales (Personal Affinity, Strategic Assessment, Trust), and hidden similarity bonuses between houseguests subtly influence relationship formation chances based on shared demographics.

The simulation runs in Python with all persistent state stored in SQLite. Key strategic moments leverage OpenAI API calls for personality-driven decision-making layered on top of a deterministic math foundation. Narrative generation follows a phased approach: templated text in early development, with LLM-powered reactive narratives integrated after the core simulation is stable.

> SUPERSEDED (2026-06-13): The LLM narrative track is dropped. Narrative comes from the rule-based event library. See docs/senior-review-and-event-library-plan.md.

1.2 Core Design Pillars

-   **Probability Over Determinism:** Every outcome is a weighted dice roll, not a score comparison. Attributes shape the odds, but upsets happen naturally. This creates emergent drama and ensures no two season simulations play out the same way, even with identical houseguest configurations.

-   **Attribute Supremacy:** Every probability calculation traces back to houseguest attributes. Physical strength weights endurance comp odds. Emotional intelligence shapes social read probabilities. Deceptiveness governs the chance of hiding true intentions. Nothing is arbitrary.

-   **Three-Scale Relationships:** Every houseguest pair is tracked across Personal Affinity (genuine liking), Strategic Assessment (game positioning), and Trust (reliability belief). These scales are independent---you can personally like someone, view them as a strategic threat, and not trust them at all, simultaneously.

-   **Hidden Complexity:** Similarity bonuses (shared hometown, age, occupation) silently influence relationship probabilities. The observer sees outcomes, not the hidden math. Some attributes remain hidden. The simulation has more depth than is immediately visible.

-   **Emergent Narrative:** The story is never scripted. Narrative text is generated reactively from events---initially via coded templates, later via LLM integration for richer, personality-driven dialogue.

> SUPERSEDED (2026-06-13): The LLM narrative track is dropped. Narrative comes from the rule-based event library. See docs/senior-review-and-event-library-plan.md.

-   **Feedback Loops:** Events create temporary stat modifiers that shift probabilities. A blindside degrades Composure, which reduces competition odds and increases the chance of emotional blowups. The game state is always in flux.

1.3 Configurable Season Parameters

-   Number of houseguests (recommended range: 10--18)

-   Season length (auto-calculated, accounting for Double Evictions)

-   Twist frequency and type (manual or randomized)

-   Attribute visibility (full transparency vs. hidden vs. progressive reveal)

-   Competition difficulty scaling (static vs. escalating)

-   LLM involvement level (templates-only, hybrid, or full LLM)

> SUPERSEDED (2026-06-13): The LLM narrative track is dropped. Narrative comes from the rule-based event library. See docs/senior-review-and-event-library-plan.md.

-   Spinning wheel animation toggle (on/off/skip-option per competition)

-   RNG seed (optional -- provide a seed for exact reproducibility, or let the system generate one; persisted in the database for replay)

2. Core Design Principle: Probability-Driven Outcomes

> *FUNDAMENTAL RULE: Attributes determine the probability of an outcome, never the outcome itself. Every resolution in the simulation is a weighted random roll.*

2.1 Why Probability, Not Score Comparison

In a score-based system, a houseguest with 85 Strength always beats a houseguest with 40 Strength in a physical competition. This is deterministic and, over time, predictable. The strongest player wins every physical comp. The smartest player wins every mental comp. Strategy becomes irrelevant because outcomes are predetermined by stat sheets.

In our probability-based system, that 85-Strength houseguest has roughly an 85% chance of outperforming the 40-Strength houseguest---but the underdog wins about 15% of the time. Over a full season, this means upsets happen naturally. A comp beast might lose a critical HoH at the worst possible moment. A social player might clutch a physical veto when they need it most. This unpredictability is what makes the simulation feel alive and replayable.

2.2 What Is Probability-Driven

The probability model applies to every outcome in the simulation:

-   **Competitions:** Each houseguest's attributes generate a win probability. The competition is resolved by a weighted random selection from those probabilities.

-   **Votes:** Each voter has a probability of voting to evict each nominee, based on alliance loyalty, threat perception, personal relationship, and campaign effectiveness. The vote is a probability roll, not a deterministic calculation.

-   **Alliance Formation:** Compatible houseguests have a higher probability of forming alliances, but it is not guaranteed. Two highly strategic players might still fail to connect.

-   **Arguments & Conflicts:** Low-compatibility pairings have a probability of generating conflict each day. High-Composure houseguests have a lower chance of escalation.

-   **Betrayals:** A low-Loyalty houseguest in a weakening alliance has a higher probability of flipping, but might stay loyal. A high-Loyalty houseguest under extreme pressure has a small but real chance of betraying.

-   **Social Bonding:** Daily interactions have a probability of improving or degrading relationships, weighted by personality compatibility and hidden similarity bonuses.

-   **Jury Votes:** Each juror has a probability of voting for each finalist based on respect, resentment, emotional bonds, and finalist speech quality.

2.3 The Probability Conversion Formula

The general pattern for converting attributes to probabilities:

**1. Calculate a raw weighted score for each participant based on relevant attributes.**

**2. Apply active modifiers (temporary boosts/penalties from recent events).**

**3. Convert all participant scores into a probability distribution (scores / total = share).**

**4. Roll against the distribution. The result is the outcome.**

Example with 4 houseguests in a Strength competition:

  ----------------- -------------------- --------------------- -----------------
  **Houseguest**    **Weighted Score**   **Win Probability**   **Wheel Slice**

  **Mark**          85                   42.5%                 Large slice

  **Jenna**         62                   31.0%                 Medium slice

  **Lisa**          38                   19.0%                 Smaller slice

  **Derek**         15                   7.5%                  Narrow slice
  ----------------- -------------------- --------------------- -----------------

The wheel spins. Mark is the favorite at 42.5%, but Lisa's 19% is real. Derek's 7.5% means roughly 1 in 13 times, he pulls off the upset. Over a full season with dozens of competitions, these upsets accumulate into genuinely dramatic storylines.

3. Technology Stack & Architecture

3.1 Stack Overview

  ------------------------ --------------------------------------------------------------------------------------
  **Layer**                **Technology**

  **Simulation Engine**    Python 3.11+ (core game logic, probability calculations, event processing)

  **Data Persistence**     SQLite with normalized schema; weekly snapshots for replay/rewind

  **API Layer**            FastAPI (async, WebSocket support for real-time UI updates)

  **Frontend**             React 18+ with TypeScript, Tailwind CSS, Recharts, D3.js for wheel animation

  **AI Decisions**         Hybrid: weighted probability (base) + OpenAI API (key moments, post-MVP)

  **Narrative Engine**     Phase 1: Coded templates | Phase 2+: OpenAI API for reactive dialogue

> SUPERSEDED (2026-06-13): The LLM narrative track is dropped. Narrative comes from the rule-based event library. See docs/senior-review-and-event-library-plan.md.

  **Probability Engine**   Custom Python module: attribute-to-probability conversion, weighted random selection
  ------------------------ --------------------------------------------------------------------------------------

3.2 Architecture Tiers

-   **Tier 1 --- Simulation Core:** Pure Python engine. Manages game state, runs probability calculations, resolves all outcomes via weighted random rolls. Writes all state changes to SQLite. Fully functional as a terminal application.

-   **Tier 2 --- FastAPI Service Layer:** Exposes REST endpoints and WebSocket channels. Pushes real-time events to the frontend including probability distributions before each resolution (enabling the spinning wheel). Handles OpenAI API calls when LLM integration is active.

-   **Tier 3 --- React Dashboard:** Renders the browser UI. Displays houseguest profiles, 3-scale relationship data, competition results with spinning wheel animation, weekly timelines, narrative text, and producer controls.

3.3 SQLite Schema (High-Level)

-   **seasons:** Season configuration, status, current week number

-   **houseguests:** Name, archetype, demographics (hometown, age, occupation), base attributes, status

-   **attributes:** Per-houseguest attribute scores with current value, base value, and active modifiers

-   **relationships:** Pairwise 3-scale scores: personal_affinity, strategic_assessment, trust (all asymmetric)

-   **alliances:** Alliance name, members, formation week, strength, secrecy level, active/dissolved

-   **similarity_bonuses:** Pairwise hidden bonus values derived from demographic overlap (never exposed to observer)

-   **weeks:** HoH, nominees, veto winner, veto used, evicted houseguest, vote breakdown

-   **competitions:** Type, category, probability distribution per competitor, final result

-   **events:** Timestamped event log with probability context where applicable

-   **modifiers:** Active temporary stat modifiers with source event, magnitude, and decay schedule

-   **narrative_log:** Generated text (templated or LLM) tied to specific events

-   **jury_votes:** Jury member, finalist voted for, probability breakdown, final roll result

4. The Attribute System (Deep Dive)

Every probability calculation in the simulation traces back to this attribute system. Attributes are the inputs; probabilities are the outputs. Each houseguest has scores across four major attribute families, each containing granular sub-stats rated on a 1--100 scale.

Physical Attributes

  --------------- -------------------------------------------- --------------------------------
  **Stat**        **Description**                              **Probability Impact**

  **Strength**    Raw physical power, ability to exert force   Physical comp win odds

  **Endurance**   Sustained effort tolerance, pain threshold   Endurance comp survival odds

  **Agility**     Speed, coordination, reflexes                Obstacle/timed race win odds

  **Stamina**     Energy reserves, recovery speed              Late-season fatigue resistance
  --------------- -------------------------------------------- --------------------------------

Mental Attributes

  ------------------ -------------------------------------- -----------------------------------------
  **Stat**           **Description**                        **Probability Impact**

  **Intelligence**   Problem-solving, logical reasoning     Puzzle/strategy comp win odds

  **Memory**         Recall accuracy, attention to detail   Days comp/recall challenge odds

  **Creativity**     Lateral thinking, improvisation        Twist adaptation probability

  **Focus**          Concentration under stress             Precision comp odds, variance reduction
  ------------------ -------------------------------------- -----------------------------------------

Social Attributes

  -------------------- ----------------------------------------------- ------------------------------------------
  **Stat**             **Description**                                 **Probability Impact**

  **Charisma**         Natural likability, first-impression strength   Alliance recruit chance, jury appeal

  **Persuasion**       Ability to change minds, argue convincingly     Campaign save odds, vote flip chance

  **Deceptiveness**    Ability to lie convincingly, mask intentions    Alliance secrecy, hidden agenda survival

  **Perceptiveness**   Ability to read others, detect lies             Blindside detection probability

  **Empathy**          Emotional connection, genuine caring            Deep bond formation odds, jury respect
  -------------------- ----------------------------------------------- ------------------------------------------

Strategic Attributes

  -------------------- ----------------------------------------------- -----------------------------------------
  **Stat**             **Description**                                 **Probability Impact**

  **Game Awareness**   Understanding of meta-game, power dynamics      Target selection quality, timing

  **Adaptability**     Ability to pivot strategy when plans fail       Post-blindside recovery speed

  **Risk Tolerance**   Willingness to make bold, unpredictable moves   Big move probability, volatile gameplay

  **Loyalty**          Tendency to honor commitments and alliances     Betrayal probability (inverse)

  **Composure**        Emotional regulation, poker face                Variance reduction, blowup avoidance
  -------------------- ----------------------------------------------- -----------------------------------------

4.2 Hidden vs. Visible Attributes

-   **Visible by default:** Physical attributes (Strength, Endurance, Agility, Stamina), Charisma, Intelligence. Observable from watching someone.

-   **Hidden by default:** Deceptiveness, Loyalty, Risk Tolerance, Game Awareness, true Perceptiveness. Internal psychological traits not externally obvious.

-   **Revealed over time:** Behavioral evidence progressively reveals hidden stats. Producer Mode can toggle full visibility at any time.

4.3 Archetype Generation

Houseguests are generated using archetype templates that set base attribute probability ranges:

-   **The Comp Beast:** High Physical (75--95), moderate Mental (50--70), lower Social (35--55). Dominates competition odds but struggles to build bonds.

-   **The Manipulator:** High Deceptiveness (80--95), high Persuasion (70--90), low Loyalty (15--35). Dominates social probability but is a ticking bomb for alliances.

-   **The Floater:** Moderate across the board (40--60), high Adaptability (70--85). Survives by not being a target.

-   **The Strategist:** High Game Awareness (80--95), high Intelligence (75--90), moderate Social (50--65). Brilliant moves but may lack jury-winning charisma.

-   **The Social Butterfly:** High Charisma (80--95), high Empathy (70--85), lower Physical (30--50). Beloved by all, struggles in physical comps.

-   **The Wildcard:** High Risk Tolerance (80--95), high Creativity (70--85), low Composure (25--45). Unpredictable and chaotic.

Attributes within ranges are randomized with normal distribution, ensuring no two instances of the same archetype play identically.

5. The Probability Engine

The Probability Engine is a dedicated Python module that converts attribute scores into probability distributions and resolves outcomes. It is the mathematical core of the entire simulation.

5.1 Conversion Pipeline

1.  **Gather relevant attributes:** Based on the context (competition type, vote scenario, social interaction), select which attributes matter and their weights.

2.  **Calculate raw scores:** For each participant, compute: RawScore = SUM(Attribute x Weight) + SUM(Active Modifiers on relevant attributes).

3.  **Apply floor:** No participant's raw score can drop below a minimum floor (e.g., 5) to ensure everyone always has at least a slim chance. This is the "anyone can win" guarantee.

4.  **Normalize to probabilities:** Each participant's probability = their RawScore / sum of all RawScores. The distribution always sums to 100%.

5.  **Roll:** Generate a random number and select the outcome based on the cumulative probability distribution.

6.  **Log:** Store the full probability distribution AND the roll result in SQLite. This enables replay analysis and the spinning wheel visualization.

5.2 Context-Specific Attribute Weights

Different contexts pull different attributes with different weights. Examples:

  ------------------------- ------------------------------------------------------------------------------------------------------------------------------
  **Context**               **Attribute Weights**

  **Endurance Comp**        Endurance (40%), Stamina (25%), Composure (20%), Focus (15%)

  **Physical Comp**         Strength (30%), Agility (30%), Endurance (20%), Focus (20%)

  **Mental Comp**           Intelligence (35%), Memory (30%), Focus (25%), Creativity (10%)

  **Skill/Precision**       Focus (35%), Agility (25%), Composure (25%), Stamina (15%)

  **Social/Persuasion**     Charisma (30%), Persuasion (30%), Deceptiveness (20%), Empathy (20%)

  **Crapshoot/Luck**        90% flat random, 10% Composure (minimal edge)

  **Vote Decision**         Alliance Loyalty (30%), Threat Perception (25%), Personal Affinity (20%), Campaign Persuasion (15%), Self-Preservation (10%)

  **Alliance Formation**    Mutual Trust (30%), Charisma (20%), Game Awareness (20%), Empathy (15%), Similarity Bonus (15%)

  **Argument Escalation**   Composure (inverse, 40%), Resentment level (30%), Empathy (inverse, 20%), Focus (10%)

  **Betrayal Decision**     Loyalty (inverse, 35%), Risk Tolerance (25%), Game Awareness (20%), Trust in ally (inverse, 20%)

  **Jury Vote**             Respect for gameplay (30%), Resentment (inverse, 25%), Emotional Bond (20%), Comp record respect (15%), Speech quality (10%)
  ------------------------- ------------------------------------------------------------------------------------------------------------------------------

5.3 The Minimum Floor Guarantee

Every participant in any probability roll has a guaranteed minimum probability floor. For competitions, this is approximately 2--5% depending on the number of competitors. This means that even the worst physical performer in the house always has a nonzero chance of winning a wall comp. Over a 12-week season, these floor-level upsets happen roughly 2--3 times---enough to create dramatic moments without undermining the attribute system.

6. Relationship & Alliance Engine (3-Scale Model)

> *Every houseguest pair is tracked across THREE independent scales. These scales can move in opposite directions simultaneously, creating the kind of complex, contradictory relationships that drive great Big Brother drama.*

6.1 The Three Relationship Scales

Scale 1: Personal Affinity (-100 to +100)

How much Houseguest A genuinely likes Houseguest B as a person, independent of the game. This measures authentic human connection---friendship, warmth, compatibility, or dislike, friction, and personality clash.

-   **Positive drivers:** Compatible personalities, shared humor, bonding events, empathetic interactions, hidden similarity bonuses (age, hometown, occupation).

-   **Negative drivers:** Personality clashes, arguments, disrespectful behavior, value conflicts.

-   **Key attribute influences:** Empathy, Charisma, Composure (high composure avoids friction).

-   **Game impact:** Influences jury votes heavily. Houseguests with high mutual Personal Affinity are less likely to nominate each other even when strategically optimal. Affects emotional bond depth.

Scale 2: Strategic Assessment (-100 to +100)

How Houseguest A views Houseguest B's position in the game relative to their own interests. This is not about liking---it is about whether B is useful, dangerous, or irrelevant to A's game.

-   **Positive (Allied, +50 to +100):** A views B as a valuable ally, shield, or asset. They actively want B in the game.

-   **Neutral (Indifferent, -20 to +20):** A doesn't view B as a significant factor either way.

-   **Negative (Rival, -50 to -100):** A views B as a threat, obstacle, or target. They want B out of the game.

-   **Key attribute influences:** Game Awareness (accuracy of threat assessment), Intelligence (strategic reasoning quality), Perceptiveness (detecting others' true positions).

-   **Game impact:** Drives nomination decisions, veto strategy, and endgame target selection.

Scale 3: Trust (-100 to +100)

How much Houseguest A believes Houseguest B will act reliably and honestly. Trust is the most volatile scale---it is built slowly and destroyed quickly.

-   **Positive drivers:** Kept promises, consistent voting behavior, transparent communication, shared secrets honored.

-   **Negative drivers:** Broken promises, vote betrayals, discovered lies, alliance secrecy violations. A single major betrayal can drop Trust by 40--70 points.

-   **Key attribute influences:** Perceptiveness (A's ability to detect B's lies), Deceptiveness (B's ability to maintain trust while lying), Loyalty (B's natural tendency to be trustworthy).

-   **Game impact:** Low Trust makes alliance coordination unreliable. High Trust enables powerful vote-together blocs. Trust directly affects the probability of sharing information, honoring deals, and following through on alliance plans.

6.2 Scale Independence & Contradictions

The three scales are deliberately independent, which creates rich dynamics:

-   **Like + Rival + Low Trust:** \"I genuinely like you as a person, but you're a threat to my game and I don't believe you'll keep your promises.\" This is the classic Big Brother heartbreak---having to target someone you care about.

-   **Dislike + Allied + High Trust:** \"I can't stand you personally, but we need each other strategically and you've never lied to me.\" The uncomfortable but effective power duo.

-   **Neutral + Allied + Crumbling Trust:** \"I don't feel strongly about you either way, but you're useful to me---except I just found out you've been making deals behind my back.\" The slow dissolution of a convenience alliance.

6.3 Relationship Drift & Events

All three scales shift over time based on:

-   **Daily interactions:** 2--4 organic conversations per day. Personality compatibility and hidden similarity bonuses influence the probability of positive or negative drift on the Personal Affinity scale.

-   **Game events:** Nominations, veto decisions, vote betrayals create large, immediate shifts primarily on Trust and Strategic Assessment. Being nominated by someone you trusted is a massive Trust hit.

-   **Alliance dynamics:** Alliance members gain passive Trust and Strategic Assessment bonuses each week they cooperate.

-   **Perception-based erosion:** High-Perceptiveness houseguests slowly lose Trust in high-Deceptiveness houseguests even without specific events---they sense something is off.

6.4 Alliance Mechanics

-   **Formation probability:** Triggered when mutual Trust and Strategic Assessment cross thresholds AND at least one houseguest has sufficient Game Awareness. The probability of successful formation is a roll, not a certainty.

-   **Strength:** Average Trust and Strategic Assessment across members.

-   **Secrecy:** Determined by the lowest Deceptiveness score in the group. Checked against the house's collective Perceptiveness each day---probability of exposure.

-   **Fracture probability:** Increases when internal Threat Perception rises or Trust erodes. A probability roll each week determines whether cracks become visible.

-   **Dissolution:** Triggered by Trust dropping below threshold or a betrayal event.

7. Similarity Bonuses & Hidden Modifiers

> *Similarity bonuses are NEVER displayed to the observer. They operate entirely under the hood, silently influencing relationship formation probabilities. The observer only sees the outcomes.*

7.1 Demographic Similarity Factors

When houseguests are generated, each pair receives hidden similarity bonus scores based on demographic overlap. These bonuses increase the probability of positive Personal Affinity drift during daily interactions.

  --------------------------- ------------------------------------------------------------------------------------------ ----------------------------
  **Similarity Factor**       **Calculation**                                                                            **Max Bonus**

  **Hometown Proximity**      Same city = max; same state/province = medium; same region = small; cross-country = none   +15% affinity drift chance

  **Age Proximity**           Within 2 years = max; within 5 years = medium; within 10 = small; beyond 10 = none         +12% affinity drift chance

  **Occupation Similarity**   Same field = max; related fields = medium; white-collar/blue-collar match = small          +10% affinity drift chance

  **Shared Interests**        Generated hobby/interest tags with overlap scoring                                         +8% affinity drift chance
  --------------------------- ------------------------------------------------------------------------------------------ ----------------------------

7.2 How Bonuses Apply

During each daily social interaction, when two houseguests are paired for a conversation, the engine calculates the probability of a positive or negative shift on the Personal Affinity scale. The base probability comes from personality compatibility (attribute-driven). The similarity bonus is then added to the positive-drift probability.

Example: Two houseguests have a base 45% chance of a positive interaction. They share a hometown (+15%) and are within 3 years of age (+10%). Their adjusted positive interaction probability becomes 70%. But the roll still has to land---it is not guaranteed.

Similarity bonuses do not affect Strategic Assessment or Trust. You might personally bond with someone from your hometown but still view them as a strategic threat and not trust their gameplay.

7.3 Why Hidden

Keeping similarity bonuses hidden serves two purposes. First, it mirrors real life---people naturally gravitate toward others with shared backgrounds without consciously tracking the math. Second, it creates observational mystery for the user: why do these two houseguests keep bonding despite having clashing archetypes The answer is a hidden similarity the observer can only infer from behavioral patterns. Producer Mode does not reveal these bonuses either---they are truly under the hood.

8. Competition Mechanics & Spinning Wheel

8.1 Competition Resolution (Probability-Based)

Every competition follows this pipeline:

1.  **Determine category:** Randomized with weighted probability to ensure variety across the season (no two consecutive comps of the same type).

2.  **Identify eligible competitors:** All active houseguests minus any excluded by rules (outgoing HoH cannot compete in next HoH comp).

3.  **Calculate raw scores:** Each competitor's relevant attributes x category weights + active modifiers.

4.  **Apply minimum floor:** Ensure every competitor has at least a 2--5% probability.

5.  **Generate probability distribution:** Normalize scores to percentages summing to 100%.

6.  **Send distribution to frontend:** Via WebSocket, triggering the spinning wheel visualization.

7.  **Execute roll:** Weighted random selection. The result is the winner.

8.  **Send result to frontend:** The wheel animation lands on the winner.

9.  **Log everything:** Full probability distribution, roll value, and result stored in SQLite.

8.2 The Spinning Wheel (UI Component)

The spinning wheel is an animated React component that visualizes competition probabilities:

-   **Wheel Segments:** Each competitor gets a pie-slice proportional to their win probability. A 42% favorite gets 42% of the wheel; a 7% underdog gets a narrow slice.

-   **Competitor Labels:** Each slice shows the houseguest's name and their win percentage.

-   **Color Coding:** Each houseguest has a consistent color throughout the season for easy identification.

-   **Animation:** The wheel spins with realistic deceleration physics, landing on the pre-determined winner. The animation is purely cosmetic---the winner is already determined by the probability roll before the animation starts.

-   **Skip Option:** A skip button allows the user to bypass the animation and jump directly to the result. Essential for fast-sim modes.

-   **Result Callout:** After landing, the winner's segment highlights and their name/percentage is displayed prominently.

8.3 Competition Categories & Attribute Weights

  ----------------------- --------------------------------------------- --------------------------------------------------------------
  **Category**            **Examples**                                  **Attribute Weights**

  **Endurance**           Wall comp, hanging, standing on platform      Endurance 40%, Stamina 25%, Composure 20%, Focus 15%

  **Physical**            Obstacle course, ball toss, physical puzzle   Strength 30%, Agility 30%, Endurance 20%, Focus 20%

  **Mental**              Puzzle, sequencing, trivia, days comp         Intelligence 35%, Memory 30%, Focus 25%, Creativity 10%

  **Skill/Precision**     Shooting, stacking, balance, bowling          Focus 35%, Agility 25%, Composure 25%, Stamina 15%

  **Social/Persuasion**   Vote-based, negotiation, jury-style judging   Charisma 30%, Persuasion 30%, Deceptiveness 20%, Empathy 20%

  **Crapshoot**           Coin flip, random draw, dice roll             90% flat random, 10% Composure
  ----------------------- --------------------------------------------- --------------------------------------------------------------

8.4 Competition Scheduling

1.  **HoH Competition:** Start of each week. Outgoing HoH cannot compete. Category randomized with variety weighting.

2.  **Nomination Ceremony:** HoH selects two nominees. Decision is a probability roll based on strategic assessment, alliance loyalty, personal affinity, and threat perception.

3.  **Veto Competition:** HoH, nominees, and three randomly drawn houseguests. Independent category selection.

4.  **Veto Ceremony:** Veto winner's decision to use or not is a probability roll based on alliance obligations, personal safety, and strategic positioning.

9. Weekly Game Loop & Event System

9.1 Week Structure

1.  **HoH Competition Phase:** Probability distribution generated, wheel spins, winner announced. Relationship probability shifts triggered (losers may resent winner; winner's threat perception rises across the house).

2.  **HoH Room Reveal & Power Shift:** Social interaction events. Alliance members seek reassurance (probability of successful bonding moment). Targets begin campaigning.

3.  **Pre-Nomination Lobbying:** High-Persuasion and high-Game Awareness houseguests have a probability of influencing nominations. Alliances coordinate. Backdoor plans have a formation probability.

4.  **Nomination Ceremony:** HoH names two nominees via probability-weighted target selection. Major relationship shifts---nominees' Trust in HoH drops. House-wide ripple effects.

5.  **Veto Player Selection & Competition:** Players drawn randomly. Competition resolved via probability wheel.

6.  **Veto Ceremony:** Veto use decision is a probability roll. Replacement nominee selection if applicable.

7.  **Campaign Period:** Nominees attempt to sway votes. Each campaign interaction has a probability of shifting the voter's eviction probability.

8.  **Live Eviction:** Each vote is an independent probability roll. Eviction speeches generated. Evictee departs or joins jury.

9.2 Daily Social Simulation

-   **Random pairings:** 2--4 conversations per day. Each interaction has a probability of positive, negative, or neutral outcome on all three relationship scales, weighted by attributes and hidden similarity bonuses.

-   **Conflict generation:** Low-compatibility pairings have a daily argument probability. Escalation probability determined by both houseguests' Composure (inverse).

-   **Strategic meetings:** Alliance members hold sessions. Game Awareness determines the probability of productive strategic planning vs. miscommunication.

-   **Bonding events:** High-Empathy pairings have elevated probability of deep bonding moments that boost Personal Affinity significantly.

10. Voting, Eviction & Jury Mechanics

10.1 Vote Calculation (Probability-Based)

Each eligible voter has a probability of voting to evict each nominee. The vote is resolved by a probability roll, not a deterministic comparison.

  ---------------------------- -------------------------------------------------------- ----------------
  **Factor**                   **Description**                                          **Weight**

  **Alliance Loyalty**         Does my alliance want this person out                   30%

  **Strategic Assessment**     Which nominee is more dangerous to my game              25%

  **Personal Affinity**        How much do I genuinely like each nominee               20%

  **Trust**                    Which nominee do I trust more                           10%

  **Campaign Effectiveness**   How well did each nominee campaign (Persuasion-based)   10%

  **Self-Preservation**        Which vote keeps me safest next week                    5%
  ---------------------------- -------------------------------------------------------- ----------------

Each voter's weighted score produces a probability of evicting Nominee A vs. Nominee B. The vote is a probability roll. This means unanimous votes are rare, and swing voters can surprise the house and the observer.

10.2 Eviction Speeches

Generated via templated text (Phase 1) or LLM (later phases) based on the nominee's personality attributes, relationship scales, and strategic position. A high-Charisma, high-Composure nominee delivers a poised speech. A low-Composure nominee may break down, potentially shifting vote probabilities against them.

10.3 Jury Phase

Jury members vote at finale via probability rolls weighted by:

-   **Gameplay respect:** High Game Awareness jurors have higher probability of rewarding strategic moves.

-   **Personal bitterness:** High Resentment (low Trust, low Personal Affinity from betrayal) biases vote probability against the betrayer.

-   **Emotional bonds:** Strong Personal Affinity can override strategic resentment.

-   **Comp record respect:** Jurors with high physical attributes have elevated probability of respecting comp wins.

-   **Finalist speeches:** Quality of the finale speech (Persuasion + Charisma) adds a probability modifier to each juror's vote.

11. Narrative & Dialogue Generation Engine (Phased)

> *PHASED APPROACH: The narrative engine starts with coded templates and graduates to LLM-powered generation once the core simulation is stable and proven.*

11.1 Phase A: Template-Based Narrative (Built With Core Simulation)

The initial narrative system uses pre-coded text templates with variable injection. Every major event type has a set of templates that fill in houseguest names, attributes, relationship context, and outcomes.

Template Categories

-   **Competition results:** \"\[WINNER\] wins the \[COMP_TYPE\] competition with a \[PROBABILITY\]% chance, beating out \[RUNNER_UP\] who had \[RUNNER_UP_PROB\]%.\" Variations for upset victories, dominant wins, and close calls.

-   **Nomination announcements:** \"\[HOH\] has nominated \[NOM1\] and \[NOM2\] for eviction.\" Extended templates include strategic reasoning based on relationship scales.

-   **Veto ceremonies:** Templates for veto used, veto not used, and replacement nominee scenarios.

-   **Eviction results:** \"By a vote of \[X\] to \[Y\], \[EVICTED\] has been evicted from the Big Brother house.\" Plus templates for unanimous votes, close votes, and blindsides.

-   **Diary Room confessionals:** Archetype-specific templates. A Comp Beast after winning: \"\[NAME\] flexes after dominating the physical comp, securing another week of safety.\" A Manipulator after a successful blindside: \"\[NAME\] smirks---the plan worked perfectly, and no one suspects a thing.\"

-   **Social events:** Templates for arguments, bonding moments, alliance meetings, and betrayal discoveries.

Template Design Principles

-   Multiple variations per event type (minimum 5--10) to avoid repetition

-   Attribute-aware selection: templates chosen based on houseguest archetype and current emotional state

-   Relationship-aware context: templates reference the relevant relationship scales (e.g., "despite their close personal bond" or "fueled by growing distrust")

-   Probability-aware commentary: templates note when an upset occurred or when the favorite dominated

11.2 Phase B: LLM-Powered Narrative (Post-Simulation Stability)

Once the core simulation is fully functional and balanced, the narrative engine graduates to LLM-powered generation. This is a separate integration phase, not part of the initial build.

LLM Integration Points

-   **Diary Room confessionals:** Post-event first-person monologues reflecting personality, strategy, and emotional state. The LLM receives the houseguest's full attribute profile, current relationship scales, event summary, and active modifiers.

-   **Strategic dialogue:** Alliance conversations and campaign pitches generated with both houseguests' attributes as context.

-   **Eviction speeches:** Personality-consistent speeches reflecting the nominee's season arc.

-   **Argument dialogue:** Reactive arguments where escalation and resolution are informed by Composure and Empathy scores.

-   **Jury questioning:** Juror questions to finalists reflecting their personal grievances and strategic assessments.

LLM Context Management

-   Each call receives a focused context packet---not the entire season history

-   Generated text cached in SQLite, never regenerated unless requested

-   Per-houseguest personality prompt templates encoding archetype and speech patterns

-   Fallback to templates if API calls fail or are rate-limited

12. Temporary Modifiers & Event Feedback

Events create temporary stat modifiers that shift probabilities week to week. This is how the game stays dynamic---a houseguest's effective odds change based on what they've experienced.

12.1 Modifier Table

  --------------------------- --------------------------------------- --------------- -----------------
  **Trigger Event**           **Affected Stats**                      **Magnitude**   **Duration**

  **Blindsided**              Composure, Focus, Trust (all)           -10 to -20      2--3 days

  **Won HoH**                 Composure, Focus (boost)                +5 to +10       Rest of week

  **Have-Not Status**         Strength, Endurance, Stamina, Focus     -5 to -15       1 week

  **Alliance Betrayal**       Trust (toward betrayer), Composure      -15 to -30      3--5 days

  **Won Veto (saved self)**   Composure, Focus (boost)                +8 to +15       2--3 days

  **On the Block**            Composure, Focus (penalty)              -5 to -12       Until off block

  **Major Argument**          Composure, Empathy, Focus               -5 to -10       1--2 days

  **Close Ally Evicted**      Composure, Emotional Bond (all)         -8 to -15       3--4 days

  **Surviving Eviction**      Composure, Adaptability (boost)         +5 to +10       2 days

  **Winning Streak (3+)**     Others' Strategic Assessment (threat)   +15 to +25      Persistent
  --------------------------- --------------------------------------- --------------- -----------------

12.2 Modifier Decay & Recovery

Most modifiers decay linearly over their duration. High-Adaptability houseguests have faster decay rates---they recover from setbacks more quickly, meaning their competition probabilities bounce back sooner. Low-Adaptability houseguests carry penalties longer, compounding their vulnerability in subsequent probability rolls.

13. Twists & Special Powers System

13.1 Implemented Twists (Initial Set)

-   **Double Eviction:** Compressed HoH->Nomination->Veto->Eviction in one phase. High Adaptability and Game Awareness houseguests have elevated odds---no time to campaign.

-   **Battle Back:** Evictees compete for re-entry. Returnees enter with degraded Trust from all remaining houseguests.

-   **Secret Power (Coup d'Etat):** Hidden nomination override. Discovery probability increases each week: holder's Deceptiveness vs. house's collective Perceptiveness.

-   **Hacker Twist:** Anonymous power to alter nominations, veto players, or cancel a vote. Won through special competition.

-   **Pandora's Box:** HoH temptation with hidden consequence. Risk Tolerance determines open probability. Intelligence influences downside prediction.

13.2 Producer-Triggered vs. Scheduled

In Producer Mode, twists can be injected at any point. In Observer Mode, twists fire on configurable schedules or random probability tables. The twist system is modular---new twists are added as Python classes implementing a standard interface.

14. Observer & Producer Mode

14.1 Observer Mode

-   **Simulation Pacing Options:** The core of the observation experience. The user can simulate forward to any of these checkpoints:

    -   Next event (most granular---see each interaction as it resolves)

    -   Next competition (skip daily life, jump to next comp with spinning wheel)

    -   Next ceremony (nomination or veto)

    -   End of current day

    -   End of current week (through eviction)

    -   Custom: skip N weeks forward

    -   End of season (full fast-sim with results browsable after)

-   **Information Layers:** Toggle between "TV Viewer" (limited info, hidden attributes), "Feedster" (see all conversations and relationship data), and "Production" (full stat visibility including probability breakdowns).

-   **Replay & Rewind:** Jump to any previous week. SQLite snapshots make this possible without re-simulation. A `restore_snapshot` function rolls the season back to the target week, removing all data generated after that point. From there, the simulation can be re-run forward -- producing different outcomes if the RNG seed is not locked, or identical outcomes if it is. Rewind requires Producer Mode as it is a destructive operation.

14.2 Producer Mode

-   **Inject Twists:** Add any twist to the current or future weeks.

-   **Influence Competitions:** Add hidden probability bonuses or penalties to specific competitors.

-   **Override Nominations:** Force the HoH to nominate specific houseguests.

-   **Trigger Events:** Force arguments, bonding moments, alliance reveals, Have-Not selections.

-   **Modify Attributes:** Directly edit stats or apply custom modifiers (which flow into probability shifts).

-   **Add/Remove Houseguests:** Mid-season roster changes.

15. Browser UI Design (React Dashboard)

15.1 Dashboard Panels

-   **House Overview:** Houseguest card grid with status indicators. Click to expand full profile showing all three relationship scales with every other houseguest, attribute breakdown, and season stats.

-   **Relationship Web:** Interactive force-directed graph (D3.js). Three overlay modes---Personal Affinity (warmth colors), Strategic Assessment (alliance/rival colors), Trust (green/red gradient). Toggle between them.

-   **Competition Center:** The spinning wheel lives here. Shows probability breakdown per competitor, the animated wheel, and historical comp results with probability vs. outcome analysis.

-   **Weekly Timeline:** Vertical timeline of events with expandable cards showing details, relationship shifts, and narrative text.

-   **Diary Room:** Scrollable confessional feed (templated in Phase 1, LLM-generated later), filterable by houseguest.

-   **Alliance Tracker:** Visual alliance display with member lists, strength meters, secrecy indicators, and history.

-   **Season Stats:** Aggregate charts---comp win probabilities over time, relationship trajectory graphs, voting record, threat level evolution.

-   **Producer Panel:** Twist injection, attribute editing, simulation pacing controls, event triggers. Only visible in Producer Mode.

15.2 Spinning Wheel Integration

The spinning wheel is the centerpiece of competition resolution in the UI. When the simulation reaches a competition:

1.  **Pre-Spin:** The wheel appears with each competitor's slice and win percentage visible. The user can study the odds before spinning.

2.  **Spin:** User clicks "Spin" or the wheel auto-spins based on pacing settings. The animation runs with deceleration physics.

3.  **Result:** The wheel lands on the winner. A result card appears with the winner's name, their win probability, and whether this was a favored or upset result.

4.  **Skip:** At any point, the user can click "Skip" to bypass the animation and see the result immediately.

15.3 Real-Time Updates

FastAPI pushes events via WebSockets. In step mode, each event renders as it resolves. In fast-sim, the UI updates in batch after completion. A per-season concurrency lock prevents race conditions when multiple advance requests arrive simultaneously (e.g., double-clicking a pacing button or triggering advance while a WebSocket-driven simulation is in progress). Duplicate advance attempts receive HTTP 409 Conflict.

16. Development Phases (6-Phase Roadmap)

Six phases, each producing a functional, testable increment. The phased narrative approach means templates are built in Phase 1--2 and LLM integration is deferred to Phase 6.

**PHASE 1 --- Foundation, Probability Engine & Core Loop**

*Estimated: 3--4 weeks | The skeleton + the mathematical heart*

Build the Python simulation core, probability engine, SQLite schema, and basic game loop with template narrative.

1.  **SQLite database schema:** All core tables including the 3-scale relationship model, similarity_bonuses table, and probability logging.

2.  **Houseguest generation:** Archetype templates, attribute randomization, demographic generation (hometown, age, occupation), hidden similarity bonus calculation for all pairs.

3.  **Attribute system:** All 18 stats with base values, current values (reflecting modifiers), and getter methods.

4.  **Probability Engine module:** The core conversion pipeline: attributes -> raw scores -> minimum floor -> probability distribution -> weighted random roll -> result logging. Context-specific weight configurations for all outcome types.

5.  **3-scale relationship initialization:** Personal Affinity, Strategic Assessment, Trust per pair. Asymmetric. Initial values based on archetype compatibility + hidden similarity bonuses.

6.  **Competition resolver:** Probability-based resolution for all 6 competition categories.

7.  **Vote calculator:** Probability-based vote resolution with all weighted factors.

8.  **Basic weekly game loop:** HoH -> Nominations -> Veto -> Eviction in terminal with template narrative output.

9.  **Template narrative system:** Initial set of templated text for all major event types (comp results, nominations, veto, eviction, basic confessionals).

**Deliverable:** Terminal simulation running full seasons with probability-driven outcomes, 3-scale relationships, hidden similarity bonuses, and template narrative. Pure engine---no UI yet.

**PHASE 2 --- Relationships, Alliances & Modifiers**

*Estimated: 2--3 weeks | The social layer that makes the simulation breathe*

1.  **Alliance formation logic:** Probability-based proposals. Trust and Strategic Assessment thresholds with Game Awareness gating.

2.  **Daily social simulation:** Random interaction generation with probability-based outcomes on all three relationship scales. Hidden similarity bonuses influence Personal Affinity drift probability.

3.  **Temporary modifier system:** All modifier triggers, magnitudes, decay schedules, and Adaptability-based recovery rates.

4.  **Have-Not mechanics:** Selection, stat penalties, competition probability impact.

5.  **Event-driven relationship shifts:** Nominations, veto use, vote betrayals trigger appropriate shifts across all three scales for all affected pairs.

6.  **Alliance intelligence:** Alliances influence nomination probability, vote coordination, and veto decisions.

7.  **Expanded templates:** Additional narrative templates for alliance events, arguments, betrayals, and Have-Not situations.

**Deliverable:** Terminal simulation with dynamic alliances, 3-scale relationship drift, modifiers visibly impacting probabilities, and richer template narrative.

**PHASE 3 --- FastAPI Backend & WebSocket Layer**

*Estimated: 2--3 weeks | Building the bridge to the browser*

1.  **FastAPI project setup:** Async application with dependency injection and error handling.

2.  **REST endpoints:** Season CRUD, houseguest profiles (with 3-scale relationship data), competition results (with probability distributions), weekly timeline, narrative log, alliance data, season stats.

3.  **WebSocket event stream:** Real-time push including probability distributions before each resolution (critical for spinning wheel). Event types: probability_distribution, competition_result, nomination, veto_ceremony, vote_cast, eviction, social_event, confessional, alliance_event, modifier_applied, twist_activated.

4.  **Simulation control endpoints:** Start/pause/resume, pacing controls (next event, next comp, end of day, end of week, skip N weeks, end of season).

5.  **Producer mode endpoints:** Inject twist, modify attributes, force nomination, trigger event, adjust competition probabilities, add/remove houseguest.

6.  **Weekly snapshot system:** SQLite snapshots for rewind and replay.

**Deliverable:** Fully functional API serving all simulation data including probability distributions. Simulation controllable via HTTP.

**PHASE 4 --- React Frontend Dashboard**

*Estimated: 4--6 weeks | The window into the Big Brother house*

1.  **Project scaffolding:** React 18 + TypeScript + Tailwind CSS + state management.

2.  **Spinning Wheel component:** The marquee UI element. Canvas or SVG-based wheel with probability-proportional slices, spin animation with deceleration physics, skip button, result callout. Built as a reusable component for HoH comps, Veto comps, and any other probability resolution.

3.  **House Overview:** Houseguest cards with expandable profiles showing all three relationship scales.

4.  **Relationship Web:** D3.js force-directed graph with three overlay toggle modes (Personal, Strategic, Trust).

5.  **Competition Center:** Spinning wheel integration, probability breakdown charts, historical results.

6.  **Weekly Timeline:** Event cards with narrative text and relationship deltas.

7.  **Diary Room:** Template-based confessional feed with houseguest filter.

8.  **Alliance Tracker:** Visual display with strength meters and secrecy indicators.

9.  **Producer Panel:** Full control interface with pacing controls, twist injection, attribute editing.

10. **Season Stats:** Probability trajectory charts, relationship evolution graphs, voting history.

11. **WebSocket integration:** Real-time rendering including pre-spin probability delivery.

**Deliverable:** Full browser dashboard with spinning wheel, 3-scale relationship visualization, template narrative, and observer/producer controls.

**PHASE 5 --- Twists, Double Eviction & Polish**

*Estimated: 2--3 weeks | The finishing touches on the core simulation*

-   **All twist implementations:** Double Eviction, Battle Back, Secret Powers, Hacker, Pandora's Box as modular Python classes.

-   **Double Eviction compressed loop:** Accelerated game cycle with elevated Adaptability importance.

-   **Season replay navigation:** Full rewind to any week in the UI.

-   **Custom houseguest creator:** Manual attribute assignment and demographic input.

-   **Season comparison tools:** Multi-season analysis of archetype performance.

-   **Export functionality:** Season summaries, stats, and narrative logs as JSON or reports.

-   **Performance optimization:** Profiling, caching, query optimization for smooth full-season fast-sim.

**Deliverable:** Complete, polished simulation with all game mechanics, twists, and a production-quality UI.

> SUPERSEDED (2026-06-13): The LLM narrative track is dropped. Narrative comes from the rule-based event library. See docs/senior-review-and-event-library-plan.md.

**PHASE 6 --- LLM Narrative Integration**

*Estimated: 3--4 weeks | Teaching the simulation to tell stories*

With the core simulation proven and stable, integrate OpenAI API for rich, personality-driven narrative generation.

1.  **LLM decision layer:** Identify key decision points where LLM adds personality reasoning on top of the probability roll (swing votes, HoH nomination reasoning, veto strategy, alliance proposals).

2.  **Personality prompt templates:** Per-houseguest prompts encoding archetype, speech patterns, strategic tendencies, and emotional state.

3.  **Diary Room confessional generation:** Replace templates with LLM-generated first-person confessionals using full context packets.

4.  **Eviction speech generation:** Personality-consistent speeches reflecting the nominee's arc.

5.  **Strategic dialogue:** Alliance conversations and campaign pitches.

6.  **Argument dialogue:** Reactive arguments informed by Composure and Empathy.

7.  **Jury deliberation:** LLM-generated jury reasoning based on relationship history and attribute profiles.

8.  **Context management:** Efficient context packets, aggressive caching, template fallback on API failure.

**Deliverable:** Full LLM-powered narrative layer replacing templates. The simulation now tells rich, personality-driven stories.

17. Risk Assessment & Mitigations

  ---------------------------------------------- ---------------- ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Risk**                                       **Severity**     **Mitigation**

  **Probability system feels too random**        High             Minimum floors are low (2--5%). Favorites still win most of the time. Log probability vs. outcome across seasons to verify statistical distribution matches expectations.

  **Spinning wheel feels predetermined**         Medium           High-quality animation with realistic physics. Vary spin speed and duration. The predetermined nature is a feature (for skip mode) but the animation must feel authentic.

  **3-scale relationships become too complex**   Medium           Start with simple drift mechanics. Add complexity incrementally. Profile relationship calculations for performance. Clear UI toggles between the three scales.

> SUPERSEDED (2026-06-13): The LLM narrative track is dropped. Narrative comes from the rule-based event library. See docs/senior-review-and-event-library-plan.md.

  **Template narrative feels repetitive**        Medium           Write minimum 5--10 variations per event type. Attribute-aware template selection. LLM integration in Phase 6 replaces templates entirely.

  **LLM API costs escalate (Phase 6)**           Medium           Aggressive caching. LLM only for narrative and key decisions, not every roll. Template fallback always available.

  **UI scope creep**                             High             Phase 4 scoped to core panels + spinning wheel. Advanced features in Phase 5. LLM narrative UI updates in Phase 6.

  **SQLite performance**                         Low              Proper indexing. Weekly snapshots. Probability logging is append-only. Migration path to PostgreSQL if needed.
  ---------------------------------------------- ---------------- ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------

18. Persistent Universe: Season Archive, Aging & Mortality

> CORE FEATURE: The simulation does not exist in isolation. All seasons share a single persistent universe. Houseguests age between seasons, can return as veterans, carry reputations, form off-season relationships, and eventually pass away. Past seasons are permanently archived and browsable.

18.1 The Shared Universe Model

Every houseguest ever generated exists in a single persistent roster -- the Global Houseguest Pool. When creating a new season, the user can:

-   **Draft returning veterans** from the pool (browsing by name, archetype, season history, age, and status)
-   **Generate fresh rookies** with random attributes (which can then be manually edited before the season starts)
-   **Mix veterans and rookies** in any combination (e.g., an All-Stars season of all veterans, or a "Fans vs. Favorites" split)

All generated houseguests -- whether they played one season or five -- remain in the pool permanently. Their profiles accumulate history across every season they've appeared in.

18.2 Season Archive & History Browser

Every completed season is permanently saved and browsable through a Season Archive panel in the UI. When viewing a past season, the following data is available:

-   **Final standings & winner:** Complete finish order from winner to first evicted, with the winner highlighted
-   **Key moments:** Auto-flagged highlight events -- blindsides (someone evicted who didn't expect it, based on low probability of their eviction from their own perspective), upsets (competition wins where the winner had < 15% probability), betrayals (vote against an alliance member or broken promise), and dramatic vote margins (decided by 1 vote)
-   **Alliance history:** All alliances that formed during the season -- members, formation week, dissolution week, peak strength, and whether they were exposed
-   **Relationship final states:** The 3-scale relationship values between all houseguest pairs at the end of the season. These are linked to each HG's persistent profile, so you can trace how a relationship evolved across multiple seasons

Each houseguest's persistent profile page shows their complete cross-season history: every season they appeared in, their finish position, comp wins, alliance memberships, key moments they were involved in, and how their attributes have shifted over time.

18.3 Real-Time Aging (1 Season = 1 Year)

Each completed season advances the universe clock by one year. Every houseguest in the Global Pool ages by 1 year per completed season, regardless of whether they participated in that season. This means:

-   A houseguest generated at age 25 in Season 1 is 28 when Season 4 starts
-   If they return for Season 4, their profile shows their current age (28), not their original age (25)
-   Age is displayed prominently on the HG profile and in the draft pool browser

18.4 Age-Based Physical Attribute Decline

Returning veteran houseguests experience gradual physical stat decline based on their current age. This reflects the reality that a 45-year-old returning player doesn't have the same physical edge as when they were 25.

**Decline thresholds and rates:**

-   **Under 30:** No decline. Peak physical condition.
-   **30-39:** Minimal decline. Physical stats (Strength, Endurance, Agility, Stamina) drift -1 to -3 per year past 30. So a 35-year-old returnee has lost roughly 5-15 points across physical stats since their prime.
-   **40-49:** Moderate decline. Physical stats drift -2 to -4 per year past 40. Mental and Strategic stats are unaffected (experience compensates).
-   **50-59:** Noticeable decline. Physical stats drift -3 to -5 per year. Stamina is hit hardest. However, Game Awareness and Perceptiveness may actually *increase* slightly (+1 to +2 per decade) reflecting life experience.
-   **60+:** Significant physical decline. Physical stats drop -4 to -6 per year. But Social and Strategic stats remain stable or improve slightly.

Decline is applied as a modifier to the carried-over base stats, not a permanent rewrite -- so the system tracks both "prime attributes" and "current effective attributes."

18.5 Veteran Returnee Reputation System

When a veteran returns for a new season, they carry a **Reputation Score** that affects how other houseguests perceive them from Day 1. This modifies the initial relationship values that new and returning houseguests have toward the veteran.

**Reputation factors:**

-   **Finish position:** Higher finishers are perceived as bigger threats. The winner of a past season enters with elevated Threat Perception from all other houseguests (+15 to +25). A first-boot enters with low threat (+0 to +5).
-   **Number of seasons played:** Multi-season veterans are perceived as more dangerous. Each additional season adds +5 to +10 to base Threat Perception.
-   **Dilution by veteran count:** If the cast has many returning players, the "veteran threat" premium is diluted. In an All-Stars season with 14 veterans, the individual threat boost is roughly halved compared to a season with 2 veterans and 12 rookies. Formula: Individual threat modifier = base_threat x (1 / sqrt(veteran_count)).
-   **Comp record:** Veterans known for winning many competitions have elevated physical Threat Perception.
-   **Strategic reputation:** Veterans who made big moves, orchestrated blindsides, or were known manipulators enter with elevated Strategic Assessment from perceptive houseguests.
-   **Alliance magnet effect:** Veterans also have an elevated probability of being approached for alliances -- rookies may want to align with someone experienced. This is a bonus to the veteran's alliance_formation probability, scaled by their Charisma and the rookie's Game Awareness.

**Reputation also affects the veteran themselves:**

-   **Confidence modifier:** Past winners and high-finishers enter with a small Composure and Focus boost (+3 to +8). Early boots may enter with a slight Composure penalty (-3 to -5) reflecting lingering self-doubt.
-   **Adaptability bonus:** Multi-season veterans gain a small Adaptability boost (+2 to +5 per season played) reflecting familiarity with the game environment.

18.6 Between-Season Relationship Decay

When two houseguests who shared a previous season both return for a new one, their relationship values from the end of their last shared season carry forward -- but with decay applied based on time apart and their personal attributes.

**Decay formula:**

-   **Base decay rate:** All three scales (Personal Affinity, Strategic Assessment, Trust) drift toward 0 by approximately 15-25% per year apart.
-   **Empathy modifier:** High-Empathy houseguests decay slower on Personal Affinity. A houseguest with 80+ Empathy retains emotional bonds more stubbornly -- their Personal Affinity decay rate is halved.
-   **Loyalty modifier:** High-Loyalty houseguests decay slower on Trust. A houseguest with 80+ Loyalty retains trust in former allies -- their Trust decay rate is halved.
-   **Extreme values persist:** Relationships at the extremes (-80 or below, +80 or above) decay at half the normal rate. Deep love and deep hatred both linger.
-   **Strategic Assessment resets more aggressively:** Since the strategic landscape changes entirely between seasons, Strategic Assessment decays at 1.5x the base rate. A former ally might be a new rival based on the new cast composition.

**Showmance special rules:**

If two houseguests had a showmance (defined as: Personal Affinity > 75 AND Trust > 60 at season end, both with high Empathy), the system tracks them as a "showmance pair." Between seasons, a probability roll determines their off-season relationship outcome:

-   **Got married (probability ~20%):** Personal Affinity and Trust are reinforced (+10 to +20 above their decayed values). They enter the new season as a locked power duo -- but this also makes them a massive target. Other houseguests' Threat Perception toward both members is elevated (+10 to +15 each).
-   **Still together but unmarried (probability ~35%):** Moderate reinforcement (+5 to +10). Less of a target than a married couple.
-   **Broke up amicably (probability ~25%):** Standard decay applies. No special modifiers.
-   **Broke up badly (probability ~20%):** Personal Affinity drops by an additional -20 to -40. Trust drops by -30 to -50. They enter the new season with visible tension -- elevated argument probability and a negative Personal Affinity floor for the first few weeks.

The marriage/breakup probability is influenced by both houseguests' Empathy and Loyalty scores -- high Empathy + high Loyalty pairs are more likely to stay together.

18.7 Mortality System

At the end of each completed season, the system runs a mortality check on every houseguest in the Global Pool. This is a probability roll determining whether the houseguest has passed away in the year since the last season.

**Mortality probability by age:**

-   **Under 40:** Effectively zero (0.01% -- freak accidents only, extremely rare)
-   **40-49:** Very low (0.05% per year)
-   **50-59:** Low (0.2% per year)
-   **60-69:** Moderate (0.8% per year)
-   **70-79:** Elevated (2.5% per year)
-   **80-89:** High (8% per year)
-   **90-99:** Very high (20% per year)
-   **100+:** Extreme (40% per year)

These rates mean it is **very rare** for anyone under 80 to pass away, but it happens occasionally -- creating unexpected emotional moments in the archive. Over a 50-season simulation spanning 50 years, the early cast members will naturally age out of the pool.

**When a houseguest passes away:**

-   Their status in the Global Pool is set to **"deceased"**
-   Their profile is **greyed out** in the roster browser but remains fully clickable
-   Their profile page displays **"Deceased"** prominently, along with their age at death and the season during which they passed
-   Their full history remains accessible -- seasons played, finish positions, key moments, alliances, relationships
-   They **cannot be drafted** for any future season
-   If they pass away during an active season (between weeks), that would be an extraordinary edge case -- for simplicity, mortality checks only run between seasons, never during one

18.8 Season Creation Flow (Updated)

When creating a new season, the user flow is now:

1.  **Set season parameters** (houseguest count, twists, etc.)
2.  **Draft returning veterans** (browse the Global Pool, filter by age/archetype/season history/status, select any number of living veterans)
3.  **Generate new rookies** to fill remaining slots (random generation with archetype diversity)
4.  **Review and edit** -- for any houseguest (veteran or rookie), the user can manually adjust attributes before the season starts
5.  **System applies veteran modifiers** -- age-based physical decline, reputation modifiers, between-season relationship decay (for veterans who shared past seasons), showmance resolution
6.  **Confirm and launch** -- the season begins with the full cast, properly aged and modified

19. Future Expansion Possibilities

-   **Player Mode:** Play as a houseguest making strategic decisions. Your attributes determine your probabilities just like AI houseguests.

-   **Custom Twist Builder:** UI-based twist creator for new twist types without writing code.

-   **America's Vote:** Simulated or user-driven audience voting mechanics.

-   **Advanced Analytics:** ML analysis across hundreds of seasons to identify optimal strategies and balance issues.

-   **Mod/Plugin Support:** Community-created twists, archetypes, competition types.

-   **Format Variants:** Survivor, Amazing Race, and other reality competition adaptations using the same probability core.

-   **Probability Tuning Dashboard:** A meta-tool for adjusting attribute weights, floor values, and modifier magnitudes to fine-tune game balance.

-   **Dynasty Mode:** Track family trees -- showmance children could eventually enter the game as second-generation houseguests with inherited attribute tendencies.

---

# CHAPTER 2: Advanced Mathematical Systems & Narrative Engine

*This chapter extends Chapter 1 by upgrading core probability internals and narrative systems while keeping the existing architecture, API, database, and UI foundations intact.*

*Companion specs: Attribute Correlation & Ticket System Specification v2, Rule-Based Event Engine Specification v2.*

## 20. The Ticket System (Replaces Percentage-Based Probability)

### 20.1 Why replace the original model
The original percentage approach works but can drift across scales (especially blended competitions) and can produce invalid edge cases in additive/subtractive flows.

### 20.2 Core concept
All outcome resolution uses ticket pools. More tickets means higher probability. Competitions, nominations, votes, and veto decisions all use tickets as the shared probability primitive.

### 20.3 Minimum floor guarantee
No participant reaches zero probability. Use a proportional floor (for example 2%) or absolute minimum tickets, then rebalance from high-ticket participants.

### 20.4 Blended competition normalization
Blended competitions use weighted averages on a 1-100 scale, not raw attribute sums, to keep consistency across competition types.

## 21. Attribute Correlation System (Replaces Independent Generation)

### 21.1 Why correlate
Independent generation can produce unrealistic profiles. Correlations produce more believable archetypes while preserving variety.

### 21.2 Correlation types
- Type 1: Standard linear pull (positive or negative).
- Type 2: Bell-curve pull that can invert at extremes.
- Type 3: Weighted coin-flip direction based on already-generated stats.

### 21.3 Generation pipeline
Generate anchors first, then process correlations in passes (within-cluster, cross-cluster, then coin-flip). Use seeded RNG and final clamping to 1-100.

## 22. Competition Ticket Calculation

Each competition maps to weighted attributes. Base tickets come from blended scores, then situational modifiers stack multiplicatively (confidence, distress, throw behavior, etc.).

## 23. Nomination Ticket System (Multiplier-Based)

All eligible nominees start from equal base tickets. Threat factors raise tickets; protection factors reduce tickets. HoH personality and alliance maturity modify final pools.

## 24. Voting and Veto Ticket Systems

Voting uses two-bucket ticket pools (evict A vs evict B). Veto decisions use three-bucket pools (use on A, use on B, do not use). Campaign and social pressure modify buckets via multipliers.

## 25. Lobbying and Campaign Mechanics

Both self-protection and offensive lobbying are modeled with backfire risk, personality gates, and stacking limits for coordinated pressure.

## 26. Threat Heat System

A 0-100 cumulative public-threat score tracks visible strategic danger (wins, big moves, exposure). Heat affects nominations, votes, and alliance behavior, and decays during quiet stretches.

## 27. Alliance Integrity and Dynamic Fracturing

Alliances track integrity using trust structure (including variance), not just mean trust. Low-integrity alliances can fracture via departures, subgroup splits, dissolutions, or confrontations.

## 28. Personality Drift Over Time

Attributes can drift weekly based on lived in-game events. Drift is capped per week and per season, persists into the global pool, and carries into future returnee seasons.

## 29. Jury Perception Evolution

Jurors track finalist-specific respect and bitterness over time. Groupthink and personality-driven decay influence those values, which then feed ticket-based finale voting.

## 30. Rule-Based Event Engine

Narrative output is produced by a condition-driven event engine with template prerequisites, tiered priorities, cooldown control, continuity references, and state-change/ripple mechanics.

*End of Chapter 2: Advanced Mathematical Systems & Narrative Engine*

*End of Roadmap Document*

Big Brother Simulation - Version 3.0 - March 2026
