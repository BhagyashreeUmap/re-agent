import json  # Import json so we can turn the LLM's JSON text into a Python dictionary.
import time  # Import time so we can measure how many seconds creation and testing take.
import traceback  # Import traceback so we can print full error details when something goes wrong.
from llm import ask_llm  # Import ask_llm from llm.py to ask Gemini to design an agent.
from registry import init_db, save_agent  # Import database setup and save functions from registry.py.
from runner import run_agent  # Import run_agent from runner.py to test the newly created agent.
# Define the required keys that the LLM must include in its JSON reply.
REQUIRED_KEYS = ("name", "description", "system_prompt", "output_format")  # The 4 fields every agent needs.
TEST_INPUT = "Test task: list 3 bullet points about AI."  # Simple fixed test prompt used to verify every new agent.
TEST_EXPECTED_KEYWORDS = "3 lines or 3 bullet characters (-, *, •)"  # Description of what the test output must contain.
# Helper function to find the first { ... } JSON object inside text and parse it safely.
def _extract_and_parse_json(reply_text: str) -> dict | None:  # Return a parsed dict, or None if parsing fails.
    """Extract the first {...} JSON block from reply_text and parse it with json.loads."""  # Explain what this helper does.
    if not isinstance(reply_text, str) or not reply_text.strip():  # Check that the reply is non-empty text.
        print("[factory] Reply was empty, cannot parse JSON.")  # Tell the user why parsing failed.
        return None  # Return None so create_agent knows to retry.
    start = reply_text.find("{")  # Find the index of the very first '{' character in the reply.
    if start == -1:  # Check if there is no '{' at all in the reply.
        print(f"[factory] No JSON object found in reply: {reply_text[:200]!r}")  # Print a preview for debugging.
        return None  # Return None so create_agent knows to retry.
    depth = 0  # Track how many '{' braces are currently open so we find the matching '}'.
    in_string = False  # Track whether we are currently inside double quotes "..." in the JSON.
    escape_next = False  # Track whether the previous character was a backslash '\' inside a string.
    end = -1  # Will store the index of the matching closing '}' character.
    for idx in range(start, len(reply_text)):  # Loop through every character starting from the first '{'.
        ch = reply_text[idx]  # Read the current character.
        if escape_next:  # If the previous character was '\', this character is escaped.
            escape_next = False  # Reset the escape flag and move on.
            continue  # Skip normal brace/quote checks for this escaped character.
        if ch == "\\" and in_string:  # Check if we hit a backslash inside a JSON string.
            escape_next = True  # Mark that the next character is escaped.
            continue  # Continue scanning the next character.
        if ch == '"':  # Check if we hit a double-quote character.
            in_string = not in_string  # Flip between inside-string and outside-string mode.
            continue  # Continue scanning after the quote.
        if not in_string:  # Only count curly braces when we are outside quoted strings.
            if ch == "{":  # Found an opening brace.
                depth += 1  # Increase the brace nesting depth by 1.
            elif ch == "}":  # Found a closing brace.
                depth -= 1  # Decrease the brace nesting depth by 1.
                if depth == 0:  # When depth reaches 0, we found the matching closing '}' for the first '{'.
                    end = idx  # Save the ending index of the JSON block.
                    break  # Stop scanning because we have the complete first { ... } block.
    if end == -1:  # Check if we never found a matching closing '}'.
        print(f"[factory] Incomplete JSON object in reply: {reply_text[:200]!r}")  # Print a debug preview.
        return None  # Return None so create_agent knows to retry.
    json_block = reply_text[start : end + 1]  # Slice out only the first { ... } block, ignoring extra text.
    try:  # Try parsing the extracted JSON string into a Python dictionary.
        parsed = json.loads(json_block)  # Convert the JSON text into Python data.
    except json.JSONDecodeError as error:  # Catch invalid JSON syntax errors gracefully.
        print(f"[factory] JSON parsing error: {error}")  # Print the exact JSON error for debugging.
        traceback.print_exc()  # Print the full traceback so it is easy to see where parsing failed.
        return None  # Return None so create_agent knows to retry.
    if not isinstance(parsed, dict):  # Make sure the parsed JSON is a dictionary object.
        print("[factory] Parsed JSON was not an object/dict.")  # Log why it was rejected.
        return None  # Return None so create_agent knows to retry.
    missing = [k for k in REQUIRED_KEYS if not isinstance(parsed.get(k), str) or not parsed[k].strip()]  # Check required keys.
    if missing:  # Check if any required key is missing or blank.
        print(f"[factory] Agent JSON is missing required keys: {missing}")  # Print which keys were missing.
        return None  # Return None so create_agent knows to retry.
    return {  # Return a clean dictionary containing only the 4 expected agent keys.
        "name": parsed["name"].strip(),  # Clean up extra spaces around the agent name.
        "description": parsed["description"].strip(),  # Clean up extra spaces around the description.
        "system_prompt": parsed["system_prompt"].strip(),  # Clean up extra spaces around the system prompt.
        "output_format": parsed["output_format"].strip(),  # Clean up extra spaces around the output format.
    }  # Finish returning the clean agent dictionary.
# Helper function to check whether the agent's test output passes our simple check.
def _passes_test_check(output_text: str) -> bool:  # Return True if output has >= 3 lines or >= 3 bullet characters.
    """Return True if output_text is valid and has at least 3 lines or 3 bullet characters."""  # Explain the check.
    if not isinstance(output_text, str) or not output_text.strip():  # Reject empty or non-string output.
        return False  # Test fails when the agent returned nothing.
    if output_text.startswith("[LLM ERROR]") or output_text == "[EMPTY RESPONSE]":  # Reject llm.py error markers.
        return False  # Test fails when the LLM call failed or returned empty.
    lines = [line for line in output_text.splitlines() if line.strip()]  # Count non-empty lines in the output.
    bullet_count = sum(output_text.count(symbol) for symbol in ("-", "*", "•"))  # Count bullet characters in the output.
    return len(lines) >= 3 or bullet_count >= 3  # Pass if there are at least 3 lines or 3 bullet characters.
# Main factory function: design an agent with the LLM, test it, save it on pass, and return (agent, timings).
def create_agent(task_text: str) -> tuple[dict | None, dict[str, float]]:  # Create, test, and save an agent.
    """Design an agent for task_text, test it, save it to the registry, and return (agent_or_None, timings)."""  # Docstring.
    total_creation_time = 0.0  # Track total seconds spent in all ask_llm creation calls.
    total_test_time = 0.0  # Track total seconds spent in all run_agent test calls.
    prompt = (  # Build the instruction prompt asking the LLM to return ONLY a JSON object.
        "Design a new AI agent for the following task.\n"  # Tell the LLM what we want it to do.
        "Reply with ONLY a JSON object (no markdown, no code fences, no extra text) with exactly these keys:\n"  # Demand ONLY JSON.
        '- "name": short kebab-case name like "competitor-research"\n'  # Describe the name key.
        '- "description": one sentence\n'  # Describe the description key.
        '- "system_prompt": detailed instructions for the agent\n'  # Describe the system_prompt key.
        '- "output_format": one sentence describing the expected output shape\n\n'  # Describe the output_format key.
        f"Task: {task_text}"  # Insert the user's task at the end of the prompt.
    )  # Finish building the prompt string.
    max_attempts = 3  # Initial attempt plus up to 2 retries = 3 total attempts.
    for attempt in range(1, max_attempts + 1):  # Try up to 3 times if parsing, testing, or saving fails.
        print(f"[factory] Attempt {attempt}/{max_attempts}: designing agent...", flush=True)  # Show progress in terminal.
        creation_start = time.perf_counter()  # Start the timer before calling ask_llm.
        try:  # Wrap ask_llm in try/except so any unexpected error prints a full traceback.
            raw_reply = ask_llm(prompt)  # Call Gemini to generate the JSON definition for the new agent.
        except Exception as error:  # Catch any crash raised by ask_llm.
            total_creation_time += time.perf_counter() - creation_start  # Add elapsed time even when the call failed.
            print(f"[factory] ask_llm failed on attempt {attempt}: {error}")  # Print a short error summary.
            traceback.print_exc()  # Print the full traceback to help with debugging.
            continue  # Retry from the beginning on the next attempt.
        total_creation_time += time.perf_counter() - creation_start  # Add this creation call's duration to total_creation_time.
        agent = _extract_and_parse_json(raw_reply)  # Safely extract the first { ... } block and parse it with json.loads.
        if agent is None:  # Check if JSON extraction or validation failed.
            print(f"[factory] JSON check failed on attempt {attempt}; retrying...")  # Log the retry reason.
            continue  # Retry the whole creation from step 1.
        print(f"[factory] Testing agent '{agent['name']}'...", flush=True)  # Show which agent is being tested.
        test_start = time.perf_counter()  # Record a backup start time in case run_agent raises an exception.
        try:  # Wrap run_agent in try/except so any runtime error prints a full traceback.
            test_output, single_test_time = run_agent(agent, TEST_INPUT)  # Run the new agent on the short test input.
            total_test_time += single_test_time  # Add the test duration returned by run_agent.
        except Exception as error:  # Catch any crash inside run_agent.
            total_test_time += time.perf_counter() - test_start  # Still count the elapsed test time on failure.
            print(f"[factory] run_agent failed on attempt {attempt}: {error}")  # Print a short error summary.
            traceback.print_exc()  # Print the full traceback to help with debugging.
            continue  # Retry the whole creation on the next attempt.
        if not _passes_test_check(test_output):  # Check if the test output passed our 3-lines or 3-bullets rule.
            print(f"[factory] Test failed on attempt {attempt}. Output was:\n{test_output}")  # Print output for debugging.
            continue  # Retry the whole creation on the next attempt.
        try:  # Wrap save_agent in try/except so database errors print a full traceback.
            new_id = save_agent(  # Save the passing agent to reagent.db via registry.py.
                agent["name"],  # Pass the agent's kebab-case name.
                agent["description"],  # Pass the agent's one-sentence description.
                agent["system_prompt"],  # Pass the agent's detailed instructions.
                agent["output_format"],  # Pass the agent's output format description.
                TEST_INPUT,  # Save the test input used to verify this agent.
                TEST_EXPECTED_KEYWORDS,  # Save the test rule description.
            )  # Receive the new integer id assigned by SQLite.
            agent["id"] = new_id  # Add the database id into the agent dictionary.
        except Exception as error:  # Catch any database error raised by save_agent.
            print(f"[factory] save_agent failed on attempt {attempt}: {error}")  # Print a short error summary.
            traceback.print_exc()  # Print the full traceback to help with debugging.
            continue  # Retry on the next attempt.
        timings = {  # Build the timings dictionary with both total durations in seconds.
            "creation_time": total_creation_time,  # Total seconds spent in ask_llm design calls.
            "test_time": total_test_time,  # Total seconds spent in run_agent test calls.
        }  # Finish building the timings dictionary.
        return agent, timings  # Return the saved agent dictionary and the timings dictionary.
    timings = {  # Build the timings dictionary even when all 3 attempts failed.
        "creation_time": total_creation_time,  # Total seconds spent in all ask_llm attempts.
        "test_time": total_test_time,  # Total seconds spent in all run_agent test attempts.
    }  # Finish building the timings dictionary.
    return None, timings  # Return None and the collected timings because all attempts failed.
# Standalone test block so you can run `python factory.py` directly.
if __name__ == "__main__":  # Only run this test block when factory.py is executed directly.
    init_db()  # Make sure the SQLite database and agents table exist before creating an agent.
    created_agent, run_timings = create_agent("Research competitors for a food delivery startup")  # Try creating an agent.
    if created_agent is not None:  # Check if agent creation and testing succeeded.
        print("\n--- Created Agent ---")  # Print a clear header before the agent dictionary.
        print(json.dumps(created_agent, indent=2))  # Print the returned agent dictionary nicely formatted.
    else:  # Handle the case where all 3 creation attempts failed.
        print("\ncreation failed")  # Print the exact failure message requested.
    print("\n--- Timings ---")  # Print a clear header before the timings.
    print(f"creation_time: {run_timings['creation_time']:.2f}s")  # Print total creation time in seconds.
    print(f"test_time    : {run_timings['test_time']:.2f}s")  # Print total test time in seconds.
