import os  # Import the os module so we can access environment variables.
from dotenv import load_dotenv  # Import load_dotenv to read settings from a .env file.
import google.generativeai as genai  # Import the Google Gemini SDK and give it the short name genai.
# Load the API key and configure Gemini.
load_dotenv()  # Read the .env file and load its variables into the program's environment.
api_key = os.getenv("GEMINI_API_KEY")  # Look up the GEMINI_API_KEY value from the environment.
if not api_key:  # Check if the API key is missing or empty.
    raise ValueError("GEMINI_API_KEY not found in .env file.")  # Show an error message if the key was not found.
genai.configure(api_key=api_key)  # Give your API key to the Gemini SDK so it can make requests.
model = genai.GenerativeModel("gemini-1.5-flash")  # Select the gemini-1.5-flash model to use for replies.
# Define the helper function to ask the AI a question.
def ask_llm(prompt: str) -> str:  # Create a function called ask_llm that takes a string prompt and returns a string.
    """Send a text prompt to Gemini 1.5 Flash and return the plain text reply."""  # Describe what this function does.
    response = model.generate_content(prompt)  # Send your prompt to Gemini and store the full response object.
    return response.text  # Extract and return only the plain text reply from the response.
