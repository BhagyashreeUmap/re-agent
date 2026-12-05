# ReAgent --- Build Once. Verify. Reuse.

**ReAgent is an AI agent registry that creates, verifies, and reuses
task-specific agents instead of rebuilding an AI workflow from scratch
for every similar task.**

When a task arrives, ReAgent checks whether an existing agent can handle
it. If one matches, its saved instructions are reused. Otherwise, Gemini
creates a new agent, ReAgent tests it, and saves it only if verification
passes.

## How It Works

1.  **Match:** Search the SQLite registry for an agent suited to the
    task.
2.  **Reuse:** If a suitable agent is found, load its saved system
    prompt and run the new task.
3.  **Create:** If no suitable agent is found, ask Gemini to generate a
    new agent definition.
4.  **Verify:** Run the new agent against a predefined test. Retry the
    creation/verification process up to two times if it fails.
5.  **Save & Log:** Save verified agents and record each execution in
    the run history.

``` mermaid
flowchart TD
    A[User submits a task] --> B[Search agent registry]
    B --> C{Suitable agent found?}
    C -->|Yes| D[Reuse saved agent]
    C -->|No| E[Create new agent]
    E --> F[Run verification test]
    F --> G{Test passed?}
    G -->|No| H[Retry or stop]
    G -->|Yes| I[Save agent]
    D --> J[Execute user task]
    I --> J
    J --> K[Record run metrics]
    K --> L[Display result]
```

## Example: Create Once, Reuse Later

**First task --- Create a new agent**

> Research competitors for a food delivery startup.

No suitable agent is found, so ReAgent asks Gemini to create and verify
one.

  ---------------------------------------------------------------------------
  Agent parameter                     Example
  ----------------------------------- ---------------------------------------
  Name                                `food-delivery-competitor-researcher`

  Description                         Analyzes competitors, market gaps,
                                      pricing strategies, and value
                                      propositions

  System prompt                       Reusable instructions for conducting
                                      competitor research

  Output format                       Structured competitor research
  ---------------------------------------------------------------------------

**Second task --- Reuse the existing agent**

> Find competitors for a grocery delivery startup.

ReAgent identifies the existing competitor-research agent and reuses its
saved instructions.

                              First task            Second task
  --------------------------- --------------------- ----------------------
  Agent                       Created               Reused
  Creation and verification   Required              Skipped
  Instructions                Generated and saved   Loaded from registry
  Final answer                Fresh response        Fresh response

**The task changes, but the verified agent is reused. ReAgent reuses
instructions, not old answers.**

*The agent name and description above are visible in the supplied
registry screenshot. The other parameter descriptions explain what those
stored fields are for; they are illustrative, not a dump of the exact
saved prompt.*

## Matching Strategy

  -----------------------------------------------------------------------
  Method                              How it works
  ----------------------------------- -----------------------------------
  Keyword matching                    First checks for significant word
                                      overlap between the task and agent
                                      descriptions.

  Gemini semantic matching            If keyword matching finds no
                                      suitable agent, Gemini checks
                                      whether an existing agent can
                                      perform the same kind of work, even
                                      when the wording or industry
                                      differs.
  -----------------------------------------------------------------------

## Dashboard

### 1. Main Application Interface

The main workspace brings together task input, generated answers, timing comparisons, the agent registry, and recent run history.

![ReAgent Main Interface](screenshots/Interface.png)

### 2. Agent Registry

Displays registered agents, their descriptions, reliability scores, and usage counts. The registry currently shows **7 agent entries**.

![ReAgent Agent Registry](screenshots/agent-registry.png)

### 3. Run History

Records executed tasks, whether agents were reused or created, matching methods, and execution timings. The dashboard shows **30 recorded runs**.

![ReAgent Run History](screenshots/run-history.png)


## Measured Impact

ReAgent compares **preparation overhead** rather than only total
execution time, because live LLM response times can vary.

  Preparation overhead       Cold run    Reuse run
  ---------------------- ------------ ------------
  Creation + testing           2.10 s       0.00 s
  Matching                     0.00 s       0.92 s
  **Total overhead**       **2.10 s**   **0.92 s**

**Net preparation overhead saved in this example: 1.18 seconds.**

These are observed demonstration figures, not guaranteed savings for
every task. Reuse still requires matching and a fresh LLM execution.

## Tech Stack

-   **Python 3.13** --- application logic
-   **Google Gemini API (`google-genai`)** --- agent creation, semantic
    matching, and task execution
-   **SQLite** --- persistent agent registry and run history
-   **Streamlit + Pandas** --- dashboard and data tables
-   **Custom CSS** --- dashboard styling

## Run Locally

``` bash
git clone https://github.com/BhagyashreeUmap/re-agent.git
cd re-agent

python -m venv venv
venv\Scripts\activate        # Windows
# macOS/Linux: source venv/bin/activate

pip install -r requirements.txt
```

Create a `.env` file in the project root:

``` env
GEMINI_API_KEY=your_gemini_api_key
```

Start the application:

``` bash
streamlit run app.py
```

Keep `.env` out of GitHub. Make sure the project's required assets,
including `logo.png` and `.streamlit/config.toml` if used by your app,
remain in their expected locations.

## Database

ReAgent uses two SQLite tables:

-   **`agents`** --- stores agent names, descriptions, system prompts,
    output formats, test information, reliability scores, usage counts,
    and creation dates.
-   **`runs`** --- stores task details, reuse status, selected agent,
    matching path, and creation, testing, matching, execution, and total
    timings.

## Limitations & Future Work

-   Agents currently execute through a **single LLM call**; they do not
    run multi-step external tools.
-   Verification uses **predefined tests**, not AI-generated tests.
-   Reliability is tracked, but agents are **not automatically
    repaired**.
-   The registry is stored locally in SQLite; it is not yet a shared
    cloud registry.

Future improvements could include automatic agent repair, generated
verification tests, tool integration, and a shared registry.

------------------------------------------------------------------------

**ReAgent turns successful AI workflows into reusable capabilities.**

*Built with Python, Gemini, SQLite, and Streamlit.*
