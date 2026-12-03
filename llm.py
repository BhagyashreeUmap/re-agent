import os  # Import os so we can check if GEMINI_API_KEY is available in the environment.
import traceback  # Import traceback so we can print the full error stack trace if something goes wrong.
from dotenv import load_dotenv  # Import load_dotenv to load variables from your .env file into os.environ.
# OLD SDK: used `import google.generativeai as genai` (which is now deprecated and causes FutureWarning).
# NEW SDK: the new `google-genai` package uses `from google import genai` instead.
from google import genai  # Import the new official Google GenAI SDK cleanly without warnings.
from google.genai import types  # Import types so we can build GenerateContentConfig and ThinkingConfig objects.

# Load variables from .env (such as GEMINI_API_KEY) into the program's environment variables.
load_dotenv()  # Without this step, Python would not see keys stored inside your .env file.
if not os.getenv("GEMINI_API_KEY"):  # Check that GEMINI_API_KEY exists so beginners get a clear error if .env is missing it.
    raise ValueError("GEMINI_API_KEY not found in environment or .env file.")  # Stop early with a helpful message.

# OLD SDK: used `genai.configure(api_key=api_key)` and `model = genai.GenerativeModel("gemini-1.5-flash")`.
# NEW SDK: creates a Client object instead of global settings; it automatically reads GEMINI_API_KEY from os.environ.
client = genai.Client()  # Create one reusable Gemini client (no need to pass api_key manually).


def ask_llm(prompt: str) -> str:  # Keep the exact same function name and types so all other files still work.
    """Send a prompt to Gemini 1.5 Flash using the new google-genai SDK and return the plain text reply."""  # Docstring.
    # OLD SDK: called `model.generate_content(prompt)` on a GenerativeModel object.
    # NEW SDK: calls `client.models.generate_content(...)` and passes both `model` and `contents` by name.
    try:  # Wrap the API call in try/except so any error prints full details instead of crashing silently.
        response = client.models.generate_content(  # Ask the Gemini client to generate a reply for your prompt.
            model="gemini-3.5-flash-lite",  # Updated from "gemini-2.5-flash" to "gemini-3.5-flash-lite".
            contents=prompt,  # Pass your text prompt as `contents` (renamed from positional `prompt` in the old SDK).
            config=types.GenerateContentConfig(  # Pass extra generation settings using types.GenerateContentConfig.
                thinking_config=types.ThinkingConfig(thinking_level="MINIMAL")  # Use MINIMAL thinking level supported by gemini-3.5-flash-lite.
            ),  # Finish configuring the generate_content call.
        )  # Wait for Gemini to respond and store the result in `response`.
        candidates = getattr(response, "candidates", None) or []  # Safely get the list of candidate replies from response.
        finish_reason = getattr(candidates[0], "finish_reason", None) if candidates else None  # Read why generation stopped.
        usage_metadata = getattr(response, "usage_metadata", None)  # Read token usage details returned by the API.
        print(f"[llm] finish_reason={finish_reason}, usage_metadata={usage_metadata}", flush=True)  # Print key debug info.
        print(f"[llm] raw response={response!r}", flush=True)  # Print the raw response object so you can inspect everything returned.
        if not response.text or not response.text.strip():  # Check if response.text is None, empty, or only whitespace.
            return "[EMPTY RESPONSE]"  # Return a clear fallback string instead of empty output.
        return response.text  # Otherwise return Gemini's plain text answer.
    except Exception as error:  # Catch any API, network, or parsing exception during generate_content.
        traceback.print_exc()  # Print the full traceback error message to help you debug.
        return f"[LLM ERROR] {error}"  # Return a clear error string starting with "[LLM ERROR] ".
