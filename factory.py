import json  # Import json so we can parse and save JSON data.
import os  # Import os so we can build safe file paths for the registry file.
import time  # Import time so we can measure how long agent creation takes.
from llm import ask_llm  # Import ask_llm from llm.py to talk to Gemini.
import runner  # Import runner.py so we can run the new agent using runner.run_agent.
# Define the required fields every generated agent dictionary must contain.
REQUIRED_FIELDS = ("name", "description", "system_prompt", "output_format")  # Store the 4 required agent field names.
REGISTRY_FILE = os.path.join(os.path.dirname(__file__), "registry.json")  # Path to registry.json in the same folder as factory.py.
# Helper function to safely extract and parse a JSON object from LLM text.
def _parse_json_safely(raw_text: str) -> dict:  # Define a helper that finds and parses JSON even if extra text surrounds it.
    """Extract the first valid JSON object from raw_text, ignoring extra text."""  # Explain what this helper does.
    if not isinstance(raw_text, str) or not raw_text.strip():  # Make sure the LLM returned non-empty text.
        raise ValueError("LLM returned an empty response instead of JSON.")  # Raise a clear error when nothing was returned.
    decoder = json.JSONDecoder()  # Create a JSON decoder capable of reading a JSON object starting at any index.
    index = 0  # Start searching for an opening curly brace from the beginning of the text.
    while True:  # Keep scanning until we find valid JSON or run out of braces.
        brace_pos = raw_text.find("{", index)  # Find the next '{' character in the response text.
        if brace_pos == -1:  # Check if there are no more '{' characters left to try.
            break  # Exit the loop because no valid JSON object was found.
        try:  # Try decoding a JSON value starting at this '{' position.
            parsed, _ = decoder.raw_decode(raw_text[brace_pos:])  # Parse one complete JSON object and ignore trailing text.
            if isinstance(parsed, dict):  # Confirm the parsed JSON is a dictionary (JSON object), not a list or number.
                return parsed  # Return the successfully parsed dictionary.
        except json.JSONDecodeError:  # Catch invalid JSON syntax at this '{' position.
            pass  # Ignore this '{' and keep searching later in the text.
        index = brace_pos + 1  # Move past this '{' to search for the next candidate.
    raise ValueError(f"Could not find valid JSON in LLM output: {raw_text[:200]!r}")  # Show a snippet of raw_text to help debug.
# Helper function to check whether the agent's test output matches expected keywords.
def _check_keywords(output_text: str, keywords: list[str]) -> tuple[bool, list[str]]:  # Return (passed, missing_keywords).
    """Check that output_text is non-empty and contains all expected keywords."""  # Explain what this helper checks.
    if not isinstance(output_text, str) or not output_text.strip():  # Check if the test output is blank.
        return False, list(keywords)  # Fail the test because the agent produced no text.
    lowered_output = output_text.lower()  # Convert output to lowercase for case-insensitive keyword matching.
    missing = [kw for kw in keywords if kw.strip() and kw.strip().lower() not in lowered_output]  # Collect any missing keywords.
    return len(missing) == 0, missing  # Pass only when zero expected keywords are missing.
# Helper function to save a passing agent to a registry module or registry.json.
def _save_to_registry(agent: dict) -> None:  # Save the agent using registry.py if available, otherwise registry.json.
    """Save the validated agent to registry.py (if present) or registry.json."""  # Explain how saving works.
    try:  # Check if a separate registry.py module exists in the project.
        import registry  # Try importing the optional registry module.
        for fn_name in ("save_agent", "add_agent", "register_agent"):  # Look for common save function names in registry.py.
            save_fn = getattr(registry, fn_name, None)  # Try getting the function from the registry module.
            if callable(save_fn):  # Check if that function exists and can be called.
                save_fn(agent)  # Save the agent using the registry module's function.
                return  # Stop here since the agent is already saved.
    except ImportError:  # Handle the case where registry.py has not been created yet.
        pass  # Fall back to saving in registry.json below.
    agents = []  # Start with an empty list of agents in case registry.json does not exist yet.
    if os.path.exists(REGISTRY_FILE):  # Check if registry.json already exists on disk.
        try:  # Try reading existing agents so we do not overwrite previous ones.
            with open(REGISTRY_FILE, "r", encoding="utf-8") as file:  # Open registry.json for reading.
                loaded = json.load(file)  # Parse the JSON contents of registry.json.
                if isinstance(loaded, list):  # Make sure the file holds a JSON list.
                    agents = loaded  # Keep the existing list of saved agents.
        except (OSError, json.JSONDecodeError) as err:  # Handle unreadable or corrupted registry.json gracefully.
            print(f"[factory] Warning: could not read existing registry.json ({err}); starting fresh.")  # Log a warning for debugging.
    agents = [existing for existing in agents if existing.get("name") != agent["name"]]  # Remove any old entry with the same name.
    agents.append(agent)  # Add the newly created agent to the list.
    with open(REGISTRY_FILE, "w", encoding="utf-8") as file:  # Open registry.json for writing.
        json.dump(agents, file, indent=2)  # Write the updated agent list neatly formatted as JSON.
# Main factory function to generate, test, retry, save, and return an AI agent.
def create_agent(task_text: str, test_input: str | None = None, expected_keywords: list[str] | None = None) -> dict:  # Create and verify an agent.
    """Generate an agent from task_text, test it, save to registry on pass, and return agent + timings."""  # Document create_agent.
    if not isinstance(task_text, str) or not task_text.strip():  # Ensure task_text is a non-empty string.
        raise ValueError("task_text must be a non-empty string.")  # Stop early with a clear message for invalid input.
    max_retries = 2  # Allow up to 2 retries after the initial attempt (3 attempts total).
    last_error = None  # Keep track of the most recent error so we can report it if all attempts fail.
    for attempt in range(1, max_retries + 2):  # Loop through attempt 1, 2, and 3.
        try:  # Catch errors inside each attempt so we can print debug info and retry gracefully.
            creation_prompt = (  # Build the instruction prompt asking Gemini to design the agent as JSON only.
                "You are an AI agent designer. Create a specialized agent for the following task.\n"  # Explain the LLM's role.
                "Return ONLY valid JSON with no markdown, no code fences, and no extra text.\n"  # Strictly demand ONLY JSON.
                "The JSON object must have these exact keys:\n"  # List all required keys clearly.
                '- "name": short snake_case agent name\n'  # Describe the name field.
                '- "description": one-sentence summary of what the agent does\n'  # Describe the description field.
                '- "system_prompt": clear instructions telling the agent how to do the task and follow output_format\n'  # Describe system_prompt.
                '- "output_format": description of the expected output structure\n'  # Describe output_format.
                '- "test_input": a short 1-sentence sample input to test this agent\n'  # Ask for a short test input.
                '- "expected_keywords": list of 1 to 2 short words or labels that system_prompt requires in every reply\n\n'  # Ask for test keywords.
                f"Task: {task_text}"  # Insert the user's task description at the end of the prompt.
            )  # Finish building the creation prompt string.
            creation_start = time.perf_counter()  # Record start time before calling ask_llm to create the agent.
            raw_reply = ask_llm(creation_prompt)  # Ask Gemini to generate the JSON definition for the new agent.
            creation_time = time.perf_counter() - creation_start  # Measure how many seconds agent creation took.
            parsed = _parse_json_safely(raw_reply)  # Safely extract and parse the JSON object from the LLM response.
            missing_fields = [f for f in REQUIRED_FIELDS if not isinstance(parsed.get(f), str) or not parsed[f].strip()]  # Check required fields.
            if missing_fields:  # Verify none of the 4 required fields are missing or empty.
                raise ValueError(f"Generated JSON is missing required fields: {missing_fields}")  # Fail this attempt if fields are missing.
            agent = {  # Build a clean agent dictionary containing the 4 required fields.
                "name": parsed["name"].strip(),  # Store the cleaned agent name.
                "description": parsed["description"].strip(),  # Store the cleaned agent description.
                "system_prompt": parsed["system_prompt"].strip(),  # Store the cleaned system prompt.
                "output_format": parsed["output_format"].strip(),  # Store the cleaned output format description.
            }  # Finish building the agent dictionary.
            sample_input = test_input or parsed.get("test_input") or f"Give a short example response for: {task_text}"  # Pick a short test input.
            raw_keywords = expected_keywords if expected_keywords is not None else parsed.get("expected_keywords", [])  # Pick expected keywords.
            if isinstance(raw_keywords, str):  # Handle the case where the LLM returned keywords as a single string.
                keywords = [kw.strip() for kw in raw_keywords.split(",") if kw.strip()]  # Split comma-separated keywords into a list.
            elif isinstance(raw_keywords, list):  # Handle the normal case where keywords is already a list.
                keywords = [str(kw).strip() for kw in raw_keywords if str(kw).strip()]  # Clean each keyword as a string.
            else:  # Handle any unexpected type for expected_keywords safely.
                keywords = []  # Default to an empty keyword list if the type is invalid.
            test_output, test_time = runner.run_agent(agent, str(sample_input))  # Run the new agent on the short test input via runner.py.
            passed, missing_keywords = _check_keywords(test_output, keywords)  # Verify the test output is non-empty and contains expected keywords.
            if not passed:  # Check if the keyword verification failed.
                raise ValueError(f"Test output failed keyword check. Missing: {missing_keywords}. Output: {test_output[:150]!r}")  # Trigger a retry.
            _save_to_registry(agent)  # Save the verified agent to the registry because the test passed.
            return {  # Return the verified agent and both timing measurements.
                "agent": agent,  # Include the created agent dictionary.
                "creation_time": creation_time,  # Include the time taken to generate the agent JSON in seconds.
                "test_time": test_time,  # Include the time taken to run the agent test in seconds.
            }  # Finish building the return dictionary.
        except Exception as error:  # Catch any creation, parsing, or test failure in this attempt.
            last_error = error  # Save the error so we can include it if all retries fail.
            print(f"[factory] Attempt {attempt}/{max_retries + 1} failed: {error}")  # Print a clear debug message for this failed attempt.
    raise RuntimeError(f"Failed to create a working agent after {max_retries + 1} attempts. Last error: {last_error}")  # Report final failure.
