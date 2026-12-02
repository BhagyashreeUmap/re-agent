import json  # Import json so we can read saved agents from registry.json.
import os  # Import os so we can build the path to registry.json.
import sys  # Import sys so we can read task text passed via command-line arguments (sys.argv).
import time  # Import time so we can measure how long agent matching takes.
from factory import create_agent  # Import create_agent from factory.py to build new agents when needed.
from llm import ask_llm  # Import ask_llm from llm.py to ask Gemini which agent fits the task.
from runner import run_agent  # Import run_agent from runner.py to execute the chosen agent on the task.
# Define default settings and paths used by main.py.
REGISTRY_FILE = os.path.join(os.path.dirname(__file__), "registry.json")  # Path to registry.json in this folder.
DEFAULT_TASK = (  # Hardcoded fallback task used when no task is provided in sys.argv.
    "Summarize this text in 3 short bullet points: "  # Provide a clear sample instruction.
    "Python is popular because it is easy to read, has many useful libraries, "  # First fact in the sample text.
    "and works well for automation, web apps, and AI projects."  # Second fact in the sample text.
)  # Finish defining the default test task string.
# Helper function to load all saved agents from registry.py (if present) or registry.json.
def load_agents() -> list[dict]:  # Define a helper that returns a list of all saved agent dictionaries.
    """Load all saved agents from registry.py if available, otherwise from registry.json."""  # Explain what load_agents does.
    try:  # Check if a separate registry.py module exists in the project.
        import registry  # Try importing the optional registry module.
        for fn_name in ("load_agents", "get_all_agents", "list_agents", "get_agents"):  # Check common loader function names.
            load_fn = getattr(registry, fn_name, None)  # Look up the loader function on registry.py.
            if callable(load_fn):  # Verify the attribute exists and is a function.
                loaded = load_fn()  # Call the registry loader function to get saved agents.
                return loaded if isinstance(loaded, list) else []  # Ensure we always return a list.
    except ImportError:  # Handle the case where registry.py has not been created yet.
        pass  # Fall back to reading registry.json below.
    if not os.path.exists(REGISTRY_FILE):  # Check if registry.json exists yet.
        return []  # Return an empty list when no agents have been saved yet.
    try:  # Try reading and parsing registry.json safely.
        with open(REGISTRY_FILE, "r", encoding="utf-8") as file:  # Open registry.json for reading.
            data = json.load(file)  # Parse the JSON contents into a Python object.
            return data if isinstance(data, list) else []  # Return the list of agents, or empty list if format differs.
    except (OSError, json.JSONDecodeError) as error:  # Catch file read or invalid JSON errors gracefully.
        print(f"[main] Warning: could not load registry.json ({error}). Starting with empty list.")  # Print debug warning.
        return []  # Return an empty list so the program can keep running.
# Helper function to get a consistent ID string for an agent dictionary.
def get_agent_id(agent: dict) -> str:  # Return the agent's id field if present, otherwise its name.
    """Return the unique identifier for an agent dictionary."""  # Explain what get_agent_id does.
    return str(agent.get("id") or agent.get("name") or "").strip()  # Prefer 'id', fall back to 'name'.
# Helper function to match a task against existing agents using ask_llm.
def find_matching_agent(task_text: str, agents: list[dict]) -> tuple[dict | None, float]:  # Return (matched_agent, matching_time).
    """Ask ask_llm which agent id fits task_text (or none) and return (agent_or_none, elapsed_seconds)."""  # Document helper.
    if not agents:  # Check if the registry is currently empty.
        return None, 0.0  # Skip calling the LLM when there are no agents to match against.
    lines = []  # Create a list to hold one formatted description line per agent.
    agents_by_id = {}  # Map lowercase agent IDs back to their agent dictionaries for quick lookup.
    for agent in agents:  # Loop through every saved agent in the registry.
        agent_id = get_agent_id(agent)  # Get this agent's ID string.
        description = str(agent.get("description", "")).strip()  # Get this agent's description text.
        if agent_id:  # Only include agents that have a valid ID or name.
            agents_by_id[agent_id.lower()] = agent  # Save the agent under its lowercase ID for case-insensitive matching.
            lines.append(f"- id: {agent_id} | description: {description}")  # Format the agent line for the LLM prompt.
    if not agents_by_id:  # Check if no valid agents with IDs were found.
        return None, 0.0  # Return no match and zero matching time.
    match_prompt = (  # Build the prompt asking Gemini to pick the best agent ID or say 'none'.
        "Which agent id fits this task, or none?\n"  # Ask the exact matching question.
        "Reply with ONLY the matching agent id, or the single word 'none'.\n\n"  # Restrict output format for reliable parsing.
        f"Task: {task_text}\n\n"  # Include the user's task.
        "Available agents:\n" + "\n".join(lines)  # Include all agent IDs and descriptions.
    )  # Finish building the matching prompt.
    start_time = time.perf_counter()  # Record the start time before calling ask_llm.
    raw_choice = ask_llm(match_prompt)  # Ask Gemini which agent ID fits best.
    matching_time = time.perf_counter() - start_time  # Measure how many seconds matching took.
    cleaned_choice = raw_choice.strip().strip("`\"'.").lower()  # Clean whitespace, quotes, and punctuation from the reply.
    if cleaned_choice == "none" or not cleaned_choice:  # Check if Gemini said no existing agent fits.
        return None, matching_time  # Return None so main() knows to create a new agent.
    if cleaned_choice in agents_by_id:  # Check for an exact match with one of the agent IDs.
        return agents_by_id[cleaned_choice], matching_time  # Return the matched agent and matching time.
    for agent_id_lower, agent in agents_by_id.items():  # Check if Gemini included the ID inside a short sentence.
        if agent_id_lower in cleaned_choice:  # Look for the agent ID inside the cleaned response text.
            return agent, matching_time  # Return the matching agent and matching time.
    return None, matching_time  # Default to no match if the reply did not clearly identify any saved agent.
# Main entry point for terminal testing.
def main() -> None:  # Run the full flow: read task, match or create agent, run it, and print timings.
    """Read task from sys.argv or default, match or create an agent, run it, and print timings."""  # Document main().
    cli_task = " ".join(sys.argv[1:]).strip()  # Join any command-line arguments after main.py into one task string.
    task_text = cli_task if cli_task else DEFAULT_TASK  # Use the command-line task if given, otherwise use DEFAULT_TASK.
    print(f"Task: {task_text}\n")  # Display the task being tested.
    agents = load_agents()  # Load all saved agents from the registry.
    print(f"Loaded {len(agents)} agent(s) from registry.")  # Show how many existing agents were found.
    matched_agent, matching_time = find_matching_agent(task_text, agents)  # Ask ask_llm if any existing agent fits the task.
    if matched_agent is not None:  # Check if an existing agent matched the task.
        agent = matched_agent  # Use the matched agent from the registry.
        creation_time = 0.0  # No new agent was created, so creation time is 0.0 seconds.
        test_time = 0.0  # Existing agent was already tested when created, so test time is 0.0 seconds.
        print(f"Matched existing agent: {get_agent_id(agent)}")  # Print which saved agent was selected.
    else:  # Handle the case where no existing agent matched the task.
        print("No matching agent found. Creating a new agent...")  # Inform the user that a new agent will be built.
        created = create_agent(task_text)  # Generate, test, and save a new agent using factory.create_agent.
        agent = created["agent"]  # Extract the newly created agent dictionary.
        creation_time = created["creation_time"]  # Get how long agent creation took in seconds.
        test_time = created["test_time"]  # Get how long agent verification testing took in seconds.
        print(f"Created new agent: {get_agent_id(agent)}")  # Print the new agent's name/ID.
    answer, execution_time = run_agent(agent, task_text)  # Run the selected or newly created agent on the task.
    print("\n--- Agent Answer ---")  # Print a header before the agent's reply.
    print(answer)  # Print the agent's plain text reply to the terminal.
    print("\n--- Timings (seconds) ---")  # Print a header before the timing summary.
    print(f"Matching : {matching_time:.2f}s")  # Print how long agent matching took.
    print(f"Creation : {creation_time:.2f}s")  # Print how long agent creation took.
    print(f"Testing  : {test_time:.2f}s")  # Print how long agent self-testing took.
    print(f"Execution: {execution_time:.2f}s")  # Print how long running the task took.
# Run main() when this file is executed directly from the terminal.
if __name__ == "__main__":  # Check that main.py is being run directly, not imported by another file.
    try:  # Catch unexpected errors so beginners get a clear message.
        main()  # Run the terminal test workflow.
    except Exception as error:  # Catch any unhandled exception raised during execution.
        print(f"[main] Error: {error}")  # Print the error clearly to help with debugging.
        sys.exit(1)  # Exit with status code 1 to indicate an error occurred.
