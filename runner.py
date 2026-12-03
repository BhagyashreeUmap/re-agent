import time  # Import the time module to measure how long the AI takes to reply.
from llm import ask_llm  # Import the ask_llm function from llm.py.
print("=== runner.py started ===")

def run_agent(agent, task_text: str) -> tuple[str, float]:  # Define run_agent taking an agent and task text, returning (answer, elapsed_seconds).
    """Run an agent on task_text and return (answer, elapsed_seconds)."""  # Describe what this function does.
    system_prompt = agent["system_prompt"] if isinstance(agent, dict) else agent.system_prompt  # Read system_prompt whether agent is a dict or an object.
    prompt = f"{system_prompt}\n\n{task_text}" if system_prompt else task_text  # Combine the agent's system prompt and the task text into one prompt.
    start_time = time.perf_counter()  # Record the exact start time before calling the AI.
    answer = ask_llm(prompt)  # Send the combined prompt to the AI and store the text reply.
    elapsed_seconds = time.perf_counter() - start_time  # Calculate how many seconds passed while waiting for the reply.
    return answer, elapsed_seconds  # Return both the AI's answer and the elapsed time in seconds.
