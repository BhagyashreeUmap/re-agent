# ReAgent: An agent registry that builds, verifies, and reuses agents.

## The Problem
Most AI workflows start from scratch every time a task is run. For repeated tasks, this wastes time and burns API calls by forcing the LLM to re-plan, re-prompt, and re-test the agent from zero every single time. 

## The Solution
ReAgent is an agent registry that builds, verifies, and reuses agents. 
1. You give it a task.
2. It checks a local SQLite registry to see if an existing agent fits the task. 
3. **If found:** It reuses the agent, skipping the creation and testing steps entirely.
4. **If not found:** It creates a new agent, runs a verification test (a pre-defined dummy task) to ensure it works, and only saves it to the registry if the test passes.

## How it works
- **Backend:** Python + SQLite
- **AI:** Google Gemini API (via the `google-genai` SDK)
- **Frontend:** Streamlit (Dark Mode Dashboard)
- **Verification:** Every new agent is tested on a dummy task before it is allowed into the registry.
- **Matching Logic:** To find an existing agent, ReAgent uses a two-tier approach. First, it runs a fast keyword-overlap check. If that fails, it falls back to an LLM call to semantically match the task to an agent's description.

## Measured Impact (The Demo)
When a new agent is created, the system spends time on "Creation" and "Testing". When a similar task is run later, ReAgent skips these steps entirely. 

*Example from our logs:* 
A cold run (new agent) had an overhead of **2.10s** (creation + testing). 
A reuse run had an overhead of **0.92s** (the LLM matching call). 
Net overhead saved in this example: **1.18s**. 

*(Note: Execution time varies with every live LLM call, so the exact total time savings will vary. The saving measured here is specifically the agent-creation and testing overhead).*

## How to run it locally
1. Clone the repo:
   `git clone https://github.com/BhagyashreeUmap/re-agent.git`
2. Create a virtual environment and activate it.
3. Install the dependencies:
   `pip install -r requirements.txt`
4. Create a `.env` file in the root directory with your API key:
   `GEMINI_API_KEY=<paste your key here>`
5. Run the Streamlit app:
   `streamlit run app.py`

*(Note: Ensure `logo.png` and `.streamlit/config.toml` are in the folder so the dark theme and logo render correctly).*

## Honest Limitations (Future Work)
- Agents do not have a multi-step tool-use loop; execution is a single LLM call.
- Automatic repair of failing agents is not implemented (reliability scores are tracked, but agents are not auto-healed).
- The registry is local (SQLite); future work involves sharing registries between teams.