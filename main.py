import json  # Import json in case we want to format or inspect dictionary data as JSON.
import sys  # Import sys so we can read a task passed in sys.argv[1] from the terminal.
import time  # Import time so we can measure matching and execution durations in seconds.
import traceback  # Import traceback so we can print full error details if any step fails.
from factory import create_agent  # Import create_agent from factory.py to build a new agent when needed.
from llm import ask_llm  # Import ask_llm from llm.py to ask Gemini which saved agent fits the task.
from registry import get_agent, init_db, list_agents, record_use  # Import database helpers from registry.py.
from runner import run_agent  # Import run_agent from runner.py to run an agent on the task.
# Define the default task used when no task is provided on the command line.
DEFAULT_TASK = "Research competitors for a food delivery startup"  # Sample task for quick terminal testing.
# Helper function to safely parse an agent id (or "none") from the LLM's matching reply.
def _parse_matched_id(reply_text: str, valid_ids: set[int]) -> int | None:  # Return a matching integer id, or None.
    """Extract an integer agent id from reply_text if it exists in valid_ids, else return None."""  # Docstring.
    if not isinstance(reply_text, str):  # Make sure the reply is text before inspecting it.
        return None  # Treat non-text replies as no match.
    cleaned = reply_text.strip().strip("`\"'.,").lower()  # Remove extra spaces, quotes, and punctuation.
    if not cleaned or "none" in cleaned or cleaned.startswith("[llm error]") or cleaned == "[empty response]":  # No match cases.
        return None  # Return None when the LLM said none or failed.
    if cleaned.isdigit():  # Check if the cleaned reply is purely digits like "3".
        candidate = int(cleaned)  # Convert the digit string into an integer id.
        return candidate if candidate in valid_ids else None  # Accept the id only if it exists in valid_ids.
    digits_only = "".join(ch if ch.isdigit() else " " for ch in cleaned).split()  # Pull any integer tokens from text.
    for token in digits_only:  # Check each extracted number in order.
        candidate = int(token)  # Convert the token into an integer id.
        if candidate in valid_ids:  # Confirm this id actually exists in our database list.
            return candidate  # Return the first valid matching agent id.
    return None  # Return None if no valid agent id was found in the reply.
# Main workflow function: initialize DB, match or create an agent, run it, record usage, and return results.
def run_task(task_text: str) -> dict | None:  # Run the complete ReAgent pipeline for one task string.
    """Match an existing agent or create a new one, run it on task_text, record usage, and return result + timings."""  # Docstring.
    # Step 1: Initialize the SQLite database safely.
    try:  # Wrap init_db() in try/except so database setup errors print a full traceback.
        init_db()  # Create the agents table in reagent.db if it does not exist yet.
    except Exception as error:  # Catch any unexpected database initialization failure.
        print(f"[main] Failed during init_db: {error}")  # Print a clear step label for debugging.
        traceback.print_exc()  # Print the full traceback stack trace.
        return None  # Stop cleanly because we cannot continue without the database.
    # Step 2: Load all saved agents from the database.
    try:  # Wrap list_agents() in try/except so read errors print a full traceback.
        agents = list_agents()  # Fetch all existing agents as a list of dictionaries.
    except Exception as error:  # Catch any database read failure.
        print(f"[main] Failed during list_agents: {error}")  # Print a clear step label for debugging.
        traceback.print_exc()  # Print the full traceback stack trace.
        return None  # Stop cleanly if we cannot read the registry.
    matching_time = 0.0  # Start matching_time at 0.0 in case the registry is empty and matching is skipped.
    matched_agent = None  # Will hold the matched agent dictionary if one fits the task.
    # Step 3 & 4: If agents exist, ask the LLM which agent id best fits and parse the reply.
    if agents:  # Only ask the LLM to match when there is at least one saved agent.
        agent_lines = [  # Build one readable summary line per agent for the matching prompt.
            f"id: {ag['id']} | name: {ag['name']} | description: {ag.get('description', '')}"  # Exact requested line format.
            for ag in agents  # Repeat for every agent dictionary in the database.
        ]  # Finish building the list of formatted agent lines.
        match_prompt = (  # Build the matching prompt asking Gemini to pick an id or say "none".
            "Here are the available agents:\n"  # Introduce the list of saved agents.
            + "\n".join(agent_lines)  # Join all agent lines with newlines.
            + f"\n\nTask: {task_text}\n\n"  # Include the user's task text.
            + "Which agent id best fits this task? Reply with ONLY the id number, or the word none."  # Exact question.
        )  # Finish building the matching prompt string.
        match_start = time.perf_counter()  # Start timer right before calling ask_llm for matching.
        try:  # Wrap ask_llm() in try/except so API errors print a full traceback.
            match_reply = ask_llm(match_prompt)  # Ask Gemini which agent id matches best.
        except Exception as error:  # Catch any unexpected error inside ask_llm.
            matching_time = time.perf_counter() - match_start  # Still measure elapsed time on failure.
            print(f"[main] Failed during agent matching: {error}")  # Print a clear step label for debugging.
            traceback.print_exc()  # Print the full traceback stack trace.
            match_reply = "none"  # Fall back to "none" so we can attempt creation or report cleanly.
        else:  # Run this block when ask_llm returned without raising an exception.
            matching_time = time.perf_counter() - match_start  # Measure how long the matching call took.
        try:  # Wrap reply parsing and get_agent lookup in try/except for safety.
            valid_ids = {ag["id"] for ag in agents if "id" in ag}  # Collect all valid agent ids currently in the list.
            matched_id = _parse_matched_id(match_reply, valid_ids)  # Parse the LLM reply into a valid id or None.
            if matched_id is not None:  # Check if the LLM returned a valid existing agent id.
                matched_agent = get_agent(matched_id)  # Fetch the fresh agent record from SQLite using get_agent.
        except Exception as error:  # Catch any parsing or lookup error.
            print(f"[main] Failed while parsing match reply: {error}")  # Print a clear step label for debugging.
            traceback.print_exc()  # Print the full traceback stack trace.
            matched_agent = None  # Treat as no match if parsing failed.
    # Step 5: If we found a matching agent, reuse and run it.
    if matched_agent is not None:  # Check if an existing agent matched the task.
        was_reused = True  # Mark that we reused an existing agent instead of creating a new one.
        creation_time = 0.0  # No creation happened, so creation_time is 0.
        test_time = 0.0  # No self-test happened, so test_time is 0.
        agent = matched_agent  # Set agent to the matched agent dictionary.
    # Step 6: Otherwise (empty registry or no match), create a new agent first.
    else:  # Handle the case where no existing agent matched or the registry was empty.
        was_reused = False  # Mark that a brand-new agent was created.
        try:  # Wrap create_agent() in try/except so any unexpected error prints a full traceback.
            agent, timings = create_agent(task_text)  # Generate, test, and save a new agent via factory.py.
        except Exception as error:  # Catch any unexpected exception inside create_agent.
            print(f"[main] Failed during create_agent: {error}")  # Print a clear step label for debugging.
            traceback.print_exc()  # Print the full traceback stack trace.
            return None  # Stop cleanly because agent creation crashed.
        if agent is None:  # Check if create_agent failed all retries and returned None.
            print("creation failed")  # Print the exact failure message requested.
            return None  # Return None since no working agent was created.
        creation_time = timings.get("creation_time", 0.0)  # Pull creation_time from the timings dictionary.
        test_time = timings.get("test_time", 0.0)  # Pull test_time from the timings dictionary.
    # Run the chosen (reused or newly created) agent on the task and measure execution_time.
    exec_start = time.perf_counter()  # Start a timer around run_agent as a backup in case of errors.
    try:  # Wrap run_agent() in try/except so runtime errors print a full traceback.
        answer, execution_time = run_agent(agent, task_text)  # Run the agent on task_text and get answer + seconds.
    except Exception as error:  # Catch any crash during agent execution.
        execution_time = time.perf_counter() - exec_start  # Measure elapsed time before the error happened.
        print(f"[main] Failed during run_agent: {error}")  # Print a clear step label for debugging.
        traceback.print_exc()  # Print the full traceback stack trace.
        return None  # Stop cleanly because running the agent failed.
    # Record this agent's usage in the SQLite registry.
    try:  # Wrap record_use() in try/except so database update errors print a full traceback.
        run_succeeded = bool(answer) and not answer.startswith("[LLM ERROR]") and answer != "[EMPTY RESPONSE]"  # Check reply health.
        record_use(agent["id"], success=run_succeeded)  # Increment times_used and update reliability_score in reagent.db.
    except Exception as error:  # Catch any database error while recording usage.
        print(f"[main] Failed during record_use: {error}")  # Print a clear step label for debugging.
        traceback.print_exc()  # Print the full traceback stack trace.
    # Step 7: Compute total_time and return the complete result dictionary.
    total_time = creation_time + test_time + matching_time + execution_time  # Sum all four timing values in seconds.
    return {  # Return all requested output fields and timings in one dictionary.
        "answer": answer,  # The agent's plain text reply to task_text.
        "was_reused": was_reused,  # True if an existing agent was reused, False if newly created.
        "agent_name": agent["name"],  # The name of the agent that answered the task.
        "creation_time": creation_time,  # Seconds spent designing the agent (0 if reused).
        "test_time": test_time,  # Seconds spent testing the new agent (0 if reused).
        "matching_time": matching_time,  # Seconds spent matching against existing agents (0 if registry was empty).
        "execution_time": execution_time,  # Seconds spent running the agent on task_text.
        "total_time": total_time,  # Sum of creation_time, test_time, matching_time, and execution_time.
    }  # Finish building the result dictionary.
# Standalone terminal entry point for running main.py directly.
if __name__ == "__main__":  # Only execute this block when running `python main.py` directly.
    task = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TASK  # Take task from sys.argv[1] if given, else use DEFAULT_TASK.
    print(f"Task: {task}\n")  # Print the task being run.
    result = run_task(task)  # Run the full ReAgent pipeline and collect the result dictionary.
    if result is not None:  # Check that run_task succeeded and returned a result dictionary.
        print("\n--- Result ---")  # Print a header before displaying the summary.
        print(f"was_reused    : {result['was_reused']}")  # Show whether an existing agent was reused.
        print(f"agent_name    : {result['agent_name']}")  # Show the name of the agent that handled the task.
        print(f"answer        : {result['answer'][:200]}")  # Show the first 200 characters of the agent's answer.
        print("\n--- Timings ---")  # Print a header before displaying the timing breakdown.
        print(f"matching_time : {result['matching_time']:.2f}s")  # Show matching time formatted to 2 decimal places.
        print(f"creation_time : {result['creation_time']:.2f}s")  # Show creation time formatted to 2 decimal places.
        print(f"test_time     : {result['test_time']:.2f}s")  # Show test time formatted to 2 decimal places.
        print(f"execution_time: {result['execution_time']:.2f}s")  # Show execution time formatted to 2 decimal places.
        print(f"total_time    : {result['total_time']:.2f}s")  # Show total time formatted to 2 decimal places.
    print("\n=== run complete ===")  # Always print the end marker when the run finishes.
