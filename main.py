import json  # Import json in case we want to format or inspect dictionary data as JSON.
import sys  # Import sys so we can read a task passed in sys.argv[1] from the terminal.
import time  # Import time so we can measure matching and execution durations in seconds.
import traceback  # Import traceback so we can print full error details if any step fails.
from factory import create_agent  # Import create_agent from factory.py to build a new agent when needed.
from llm import ask_llm  # Import ask_llm from llm.py to ask Gemini which saved agent fits the task.
from registry import get_agent, init_db, list_agents, list_runs, log_run, record_use  # Import database helpers from registry.py.
from runner import run_agent  # Import run_agent from runner.py to run an agent on the task.
# Define the default task used when no task is provided on the command line.
DEFAULT_TASK = "Research competitors for a food delivery startup"  # Sample task for quick terminal testing.
# Helper function to safely parse MATCH and REASON lines from the LLM's matching reply.
def _parse_matched_reply(reply_text: str, valid_ids: set[int]) -> tuple[int | None, str]:  # Return (id_or_None, reason_text).
    """Parse the two-line MATCH/REASON reply and return (valid_agent_id_or_None, reason_string)."""  # Docstring.
    if not isinstance(reply_text, str) or not reply_text.strip():  # Make sure the reply is non-empty text.
        return None, ""  # Treat empty or non-text replies as no match and empty reason.
    match_value = ""  # Will hold the text after "MATCH:".
    reason_value = ""  # Will hold the text after "REASON:".
    for raw_line in reply_text.splitlines():  # Read each line of the LLM's reply one by one.
        line = raw_line.strip()  # Remove leading and trailing whitespace on this line.
        upper_line = line.upper()  # Use uppercase only to check prefixes case-insensitively.
        if upper_line.startswith("MATCH:"):  # Check if this line starts with "MATCH:".
            match_value = line.split(":", 1)[1].strip().strip("`\"'.,")  # Grab the id or "none" after "MATCH:".
        elif upper_line.startswith("REASON:"):  # Check if this line starts with "REASON:".
            reason_value = line.split(":", 1)[1].strip()  # Grab the one-sentence reason after "REASON:".
    lowered_match = match_value.lower()  # Lowercase the parsed MATCH value to check for "none" or digits.
    if not lowered_match or "none" in lowered_match or lowered_match.startswith("[llm error]") or lowered_match == "[empty response]":  # No-match cases.
        return None, reason_value  # Return None for id so we fall through to creation.
    if lowered_match.isdigit():  # Check if MATCH is a clean integer like "2".
        candidate = int(lowered_match)  # Convert the digit string into an integer id.
        return (candidate, reason_value) if candidate in valid_ids else (None, reason_value)  # Accept only if valid.
    digits_only = "".join(ch if ch.isdigit() else " " for ch in lowered_match).split()  # Pull integer tokens if extra words exist.
    for token in digits_only:  # Check each number found on the MATCH line.
        candidate = int(token)  # Convert the number token into an integer id.
        if candidate in valid_ids:  # Confirm this id actually exists in our database list.
            return candidate, reason_value  # Return the matching id and reason sentence.
    return None, reason_value  # Fall back to None if the MATCH line was unparseable or not a valid id.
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
    match_reason = ""  # Will store the LLM's short matching reason (stays "" if we create a new agent).
    match_method = "created"  # Track how the agent was chosen ("keyword", "llm", or "created").
    # Step 3 & 4: If agents exist, first run a fast keyword pre-check, then fall back to the LLM matcher.
    if agents:  # Only run matching when there is at least one saved agent.
        keyword_start = time.perf_counter()  # Start timer for the fast keyword pre-check.
        keyword_time = 0.0  # Will store how many seconds the keyword check took.
        try:  # Wrap keyword matching in try/except so weird data falls back to the LLM matcher.
            clean_task = "".join(ch if ch.isalnum() else " " for ch in task_text.lower())  # Replace punctuation with spaces.
            task_words = {word for word in clean_task.split() if len(word) >= 4}  # Keep task words of length >= 4.
            best_agent = None  # Track the agent with the largest keyword overlap.
            best_shared = set()  # Track the shared words for the best-matching agent.
            for ag in agents:  # Check every saved agent from list_agents().
                agent_text = f"{ag.get('name', '')} {ag.get('description', '')}".lower()  # Combine name and description.
                clean_agent = "".join(ch if ch.isalnum() else " " for ch in agent_text)  # Replace hyphens/punctuation with spaces.
                agent_words = {word for word in clean_agent.split() if len(word) >= 4}  # Keep agent words of length >= 4.
                shared_words = task_words & agent_words  # Find words that appear in both task_words and agent_words.
                if len(shared_words) >= 2 and len(shared_words) > len(best_shared):  # Require at least 2 shared words.
                    best_agent = ag  # Remember this agent because it has the most overlap so far.
                    best_shared = shared_words  # Remember its shared words.
            keyword_time = time.perf_counter() - keyword_start  # Measure elapsed time of the keyword pre-check.
            if best_agent is not None:  # Check if the keyword pre-check found a strong match (>= 2 shared words).
                matched_agent = best_agent  # Use the matched agent directly without calling the LLM.
                matching_time = keyword_time  # Record only the keyword pre-check elapsed time.
                match_reason = f"keyword overlap: {', '.join(sorted(best_shared))}"  # Record which words matched.
                match_method = "keyword"  # Record that this agent was matched by the fast keyword pre-check.
        except Exception as error:  # Catch any unexpected error during the keyword pre-check.
            keyword_time = time.perf_counter() - keyword_start  # Record elapsed time before the error.
            print(f"[main] Failed during keyword pre-check: {error}")  # Print a clear step label for debugging.
            traceback.print_exc()  # Print the full traceback and fall back to the LLM matcher.
            matched_agent = None  # Ensure we fall back to the LLM matcher.
        if matched_agent is None:  # Only call the LLM matcher if the keyword pre-check found no match.
            agent_lines = [  # Build one readable summary line per agent for the matching prompt.
                f"id: {ag['id']} | name: {ag['name']} | description: {ag.get('description', '')}"  # Exact requested line format.
                for ag in agents  # Repeat for every agent dictionary in the database.
            ]  # Finish building the list of formatted agent lines.
            match_prompt = (  # Build the matching prompt with clear reuse rules and two-line output format.
                "Here are the available agents:\n"  # Introduce the list of saved agents.
                + "\n".join(agent_lines)  # Join all agent lines with newlines.
                + f"\n\nTask: {task_text}\n\n"  # Include the user's task text.
                + "Two tasks are the SAME KIND OF WORK if they ask for the same type of output "  # Explain when to reuse an agent.
                + "(e.g., competitor research, pitch writing, summarization), even if the industry, "  # Give examples across industries.
                + "company, or specific subject differs. Only reply 'none' if no agent does the same kind of work.\n\n"  # Prevent unnecessary new agents.
                + "Reply in exactly this format on two lines:\n"  # Specify exact two-line reply format.
                + "MATCH: <id or none>\n"  # First line gives the matching agent id or "none".
                + "REASON: <one short sentence>"  # Second line gives a short explanation.
            )  # Finish building the matching prompt string.
            match_start = time.perf_counter()  # Start timer right before calling ask_llm for matching.
            try:  # Wrap ask_llm() in try/except so API errors print a full traceback.
                match_reply = ask_llm(match_prompt)  # Ask Gemini which agent id matches best.
            except Exception as error:  # Catch any unexpected error inside ask_llm.
                matching_time = keyword_time + (time.perf_counter() - match_start)  # Measure total matching time on failure.
                print(f"[main] Failed during agent matching: {error}")  # Print a clear step label for debugging.
                traceback.print_exc()  # Print the full traceback stack trace.
                match_reply = "MATCH: none\nREASON: Matching failed."  # Fall back cleanly so we try creation.
            else:  # Run this block when ask_llm returned without raising an exception.
                matching_time = keyword_time + (time.perf_counter() - match_start)  # Measure keyword + LLM matching time.
            try:  # Wrap reply parsing and get_agent lookup in try/except so weird replies never crash.
                valid_ids = {ag["id"] for ag in agents if "id" in ag}  # Collect all valid agent ids currently in the list.
                matched_id, parsed_reason = _parse_matched_reply(match_reply, valid_ids)  # Parse both MATCH and REASON lines.
                if matched_id is not None:  # Check if MATCH gave a valid existing agent id.
                    matched_agent = get_agent(matched_id)  # Fetch the fresh agent record from SQLite using get_agent.
                    if matched_agent is not None:  # Confirm the agent was found in the database.
                        match_reason = parsed_reason  # Keep the LLM's reason string only when reusing a matched agent.
                        match_method = "llm"  # Record that this agent was matched by the LLM fallback matcher.
            except Exception as error:  # Catch any parsing or lookup error.
                print(f"[main] Failed while parsing match reply: {error}")  # Print a clear step label for debugging.
                traceback.print_exc()  # Print the full traceback stack trace.
                matched_agent = None  # Fall back to creation if parsing failed.
                match_reason = ""  # Reset match_reason to empty string when falling back to creation.
    # Step 5: If we found a matching agent, reuse and run it.
    if matched_agent is not None:  # Check if an existing agent matched the task.
        was_reused = True  # Mark that we reused an existing agent instead of creating a new one.
        creation_time = 0.0  # No creation happened, so creation_time is 0.
        test_time = 0.0  # No self-test happened, so test_time is 0.
        agent = matched_agent  # Set agent to the matched agent dictionary.
    # Step 6: Otherwise (empty registry or no match), create a new agent first.
    else:  # Handle the case where no existing agent matched or the registry was empty.
        was_reused = False  # Mark that a brand-new agent was created.
        match_reason = ""  # Store an empty string when a brand-new agent is created.
        match_method = "created"  # Record that no match succeeded and a new agent was created.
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
    # Step 7: Compute total_time, log the run, and return the complete result dictionary.
    total_time = creation_time + test_time + matching_time + execution_time  # Sum all four timing values in seconds.
    try:  # Wrap log_run() in try/except so a logging error does not stop us from returning the result.
        log_run(  # Save this completed run and its timing numbers into the runs table.
            task=task_text,  # Store the task text that was executed.
            was_reused=int(was_reused),  # Convert was_reused boolean (True/False) into an int (1 or 0).
            agent_id=agent["id"],  # Store the id of the agent that handled the task.
            agent_name=agent["name"],  # Store the name of the agent that handled the task.
            creation_time=creation_time,  # Store the agent creation time in seconds.
            test_time=test_time,  # Store the agent self-test time in seconds.
            matching_time=matching_time,  # Store the agent matching time in seconds.
            execution_time=execution_time,  # Store the task execution time in seconds.
            total_time=total_time,  # Store the sum of all four timings in seconds.
            match_method=match_method,  # Store how the agent was selected ("keyword", "llm", or "created").
        )  # Finish logging this run in reagent.db.
    except Exception as error:  # Catch any error while saving the run log.
        print(f"[main] Failed during log_run: {error}")  # Print a clear label explaining which step failed.
        traceback.print_exc()  # Print the full traceback for debugging, but keep going to return the result.
    overhead_time = creation_time + test_time + matching_time  # Sum the three setup/matching times (everything except execution).
    return {  # Return all requested output fields and timings in one dictionary.
        "answer": answer,  # The agent's plain text reply to task_text.
        "was_reused": was_reused,  # True if an existing agent was reused, False if newly created.
        "match_method": match_method,  # How the agent was chosen ("keyword", "llm", or "created").
        "match_reason": match_reason,  # Short explanation from the matcher (or empty string if newly created).
        "agent_name": agent["name"],  # The name of the agent that answered the task.
        "creation_time": creation_time,  # Seconds spent designing the agent (0 if reused).
        "test_time": test_time,  # Seconds spent testing the new agent (0 if reused).
        "matching_time": matching_time,  # Seconds spent matching against existing agents (0 if registry was empty).
        "overhead_time": overhead_time,  # Seconds spent on creation + test + matching overhead.
        "execution_time": execution_time,  # Seconds spent running the agent on task_text.
        "total_time": total_time,  # Sum of creation_time, test_time, matching_time, and execution_time.
    }  # Finish building the result dictionary.
# Compare overhead timings between an older run and a newer run.
def compare_runs(older_run: dict, newer_run: dict) -> dict:  # Compare two run dicts from list_runs().
    """Compare overhead timings between an older run and a newer run, rounded to 2 decimals."""  # Docstring.
    older_creation = float(older_run.get("creation_time") or 0.0)  # Read older creation_time safely as a float.
    older_test = float(older_run.get("test_time") or 0.0)  # Read older test_time safely as a float.
    older_matching = float(older_run.get("matching_time") or 0.0)  # Read older matching_time safely as a float.
    newer_creation = float(newer_run.get("creation_time") or 0.0)  # Read newer creation_time safely as a float.
    newer_test = float(newer_run.get("test_time") or 0.0)  # Read newer test_time safely as a float.
    newer_matching = float(newer_run.get("matching_time") or 0.0)  # Read newer matching_time safely as a float.
    older_overhead = older_creation + older_test + older_matching  # Total overhead for the older run.
    newer_overhead = newer_creation + newer_test + newer_matching  # Total overhead for the newer run.
    creation_test_saved = (older_creation + older_test) - (newer_creation + newer_test)  # Time saved by skipping create+test.
    matching_added = newer_matching - older_matching  # Extra time spent matching in the newer run.
    net_overhead_saved = older_overhead - newer_overhead  # Net overhead seconds saved overall.
    return {  # Return all comparison values rounded to 2 decimal places plus both match methods.
        "creation_test_saved": round(creation_test_saved, 2),  # Creation + test seconds saved, rounded to 2 decimals.
        "matching_added": round(matching_added, 2),  # Matching seconds added, rounded to 2 decimals.
        "net_overhead_saved": round(net_overhead_saved, 2),  # Net overhead seconds saved, rounded to 2 decimals.
        "older_overhead": round(older_overhead, 2),  # Older run's total overhead, rounded to 2 decimals.
        "newer_overhead": round(newer_overhead, 2),  # Newer run's total overhead, rounded to 2 decimals.
        "older_match_method": older_run.get("match_method") or "",  # How the older run chose its agent.
        "newer_match_method": newer_run.get("match_method") or "",  # How the newer run chose its agent.
    }  # Finish returning the comparison dictionary.
# Standalone terminal entry point for running main.py directly.
if __name__ == "__main__":  # Only execute this block when running `python main.py` directly.
    task = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TASK  # Take task from sys.argv[1] if given, else use DEFAULT_TASK.
    print(f"Task: {task}\n")  # Print the task being run.
    result = run_task(task)  # Run the full ReAgent pipeline and collect the result dictionary.
    if result is not None:  # Check that run_task succeeded and returned a result dictionary.
        print("\n--- Result ---")  # Print a header before displaying the summary.
        print(f"was_reused    : {result['was_reused']}")  # Show whether an existing agent was reused.
        print(f"match_method : {result['match_method']}")  # Show how the agent was chosen ("keyword", "llm", or "created").
        print(f"match_reason : {result['match_reason']}")  # Show why the matcher picked this agent (blank if created new).
        print(f"agent_name    : {result['agent_name']}")  # Show the name of the agent that handled the task.
        print(f"answer        : {result['answer'][:200]}")  # Show the first 200 characters of the agent's answer.
        print("\n--- Timings ---")  # Print a header before displaying the timing breakdown.
        print(f"matching_time : {result['matching_time']:.2f}s")  # Show matching time formatted to 2 decimal places.
        print(f"creation_time : {result['creation_time']:.2f}s")  # Show creation time formatted to 2 decimal places.
        print(f"test_time     : {result['test_time']:.2f}s")  # Show test time formatted to 2 decimal places.
        print(f"execution_time: {result['execution_time']:.2f}s")  # Show execution time formatted to 2 decimal places.
        print(f"total_time    : {result['total_time']:.2f}s")  # Show total time formatted to 2 decimal places.
    print("\n--- Recent Runs (last 5) ---")  # Print a header before listing the last 5 logged runs.
    for run in list_runs(5):  # Load the 5 newest runs from reagent.db and loop over each one.
        print(f"id={run['id']} | was_reused={run['was_reused']} | agent_name={run['agent_name']} | total_time={(run['total_time'] or 0.0):.2f}s")  # Print one readable line per run.
    all_runs = list_runs(50)  # Load up to 50 recent runs from the database (ordered newest first).
    reuse_index = None  # Remember the list position of the most recent reuse run.
    reuse_run = None  # Will hold the newest run where an existing agent was reused (was_reused == 1).
    for index, run in enumerate(all_runs):  # Loop from newest to oldest to find the latest reuse run.
        if run.get("was_reused") == 1:  # Check if this run reused an existing agent.
            reuse_index = index  # Save its index so we only look at older runs after it.
            reuse_run = run  # Save this reuse run dictionary.
            break  # Stop at the first match since all_runs is sorted newest first.
    if reuse_run is None:  # Check if no reuse run exists in the history yet.
        print("\nNo reuse run yet — run a similar task twice.")  # Tell the user why comparison was skipped.
    else:  # A reuse run was found, so now find the most recent cold run before it.
        cold_run = None  # Will hold the closest earlier run where a new agent was created (was_reused == 0).
        for run in all_runs[reuse_index + 1 :]:  # Search only runs that appear AFTER reuse_run (older runs).
            if run.get("was_reused") == 0:  # Check if this older run was a cold-start creation run.
                cold_run = run  # Save this cold-start run dictionary.
                break  # Stop at the first cold run found after reuse_run.
        if cold_run is None:  # Check if there was no cold-start run before this reuse run.
            print("\nNo cold-start run before this reuse run — cannot compare.")  # Tell the user why comparison was skipped.
        else:  # We have both a cold run and a newer reuse run, so compare them.
            comparison = compare_runs(cold_run, reuse_run)  # Compare older cold run against newer reuse run.
            print("\n=== Overhead comparison (cold vs reuse) ===")  # Print the section heading for the comparison.
            print(json.dumps(comparison, indent=2))  # Print the comparison dictionary nicely formatted as JSON.
            print(  # Print a simple one-line summary comparing cold vs reuse overhead.
                f"Overhead: cold={comparison['older_overhead']:.2f}s -> reuse={comparison['newer_overhead']:.2f}s | "  # Cold vs reuse overhead.
                f"creation+test saved={comparison['creation_test_saved']:.2f}s | "  # Time saved by skipping creation and testing.
                f"matching added={comparison['matching_added']:.2f}s | "  # Extra time spent matching against existing agents.
                f"net saved={comparison['net_overhead_saved']:.2f}s"  # Total net overhead seconds saved.
            )  # Finish printing the human-readable summary line.
    print("\n=== run complete ===")  # Always print the end marker when the run finishes.
