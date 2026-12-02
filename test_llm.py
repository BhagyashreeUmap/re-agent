from llm import ask_llm  # Import the ask_llm function from our llm.py file.
# Run a quick test when this script is executed directly.
if __name__ == "__main__":  # Check that this file is being run directly, not imported.
    prompt = "Hello! Explain what an API is in one simple sentence."  # Store a sample question to send to Gemini.
    reply = ask_llm(prompt)  # Call ask_llm with the prompt and save the returned text.
    print(reply)  # Display the AI's reply in the terminal.
