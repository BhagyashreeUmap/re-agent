from contextlib import contextmanager  # Import contextmanager so connections auto-commit and close cleanly.
from datetime import datetime, timezone  # Import datetime tools so we can record when an agent is created.
import os  # Import os so we can build the database file path in the same folder as this script.
import sqlite3  # Import Python's built-in sqlite3 library to talk to an SQLite database.
# Set the path where the SQLite database file will live.
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reagent.db")  # Put reagent.db next to registry.py.
# Helper function to open, commit, and close a database connection safely.
@contextmanager  # Turn _get_connection into a context manager for safe connection cleanup.
def _get_connection():  # Open a connection to reagent.db, yield it, then commit and close it.
    """Open a connection to reagent.db, commit changes, and close it cleanly."""  # Explain what this helper does.
    conn = sqlite3.connect(DB_PATH)  # Connect to (or create) the reagent.db file on disk.
    try:  # Ensure the connection always closes even if a query raises an error.
        with conn:  # Automatically commit on success or roll back on error.
            yield conn  # Provide the connection to the caller inside a 'with' block.
    finally:  # Always run cleanup when leaving the 'with' block.
        conn.close()  # Close the connection so Windows does not keep reagent.db locked.
# 1. Create the agents table if it does not exist yet.
def init_db() -> None:  # Initialize the database and create the agents table safely.
    """Create the agents table in reagent.db if it does not already exist."""  # Explain what init_db does.
    with _get_connection() as conn:  # Open a connection that automatically commits and closes when done.
        conn.execute(  # Run an SQL command to create the table only if it is missing.
            """
            CREATE TABLE IF NOT EXISTS agents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                system_prompt TEXT NOT NULL,
                output_format TEXT,
                test_input TEXT,
                test_expected_keywords TEXT,
                reliability_score REAL DEFAULT 1.0,
                times_used INTEGER DEFAULT 0,
                created_at TEXT
            )
            """  # Define all columns for the agents table using SQLite types and defaults.
        )  # Finish running the CREATE TABLE command.
# 2. Save a new agent row and return its new id.
def save_agent(  # Define save_agent with all 6 agent fields as parameters.
    name,  # The agent's short name (or a dict if passed directly by another module).
    description="",  # A short explanation of what the agent does.
    system_prompt="",  # The main instructions sent to the AI for this agent.
    output_format="",  # How the agent should format its reply.
    test_input="",  # A sample input used to test the agent.
    test_expected_keywords="",  # Keywords expected when running test_input.
) -> int:  # Return the integer id assigned by SQLite for the new row.
    """Insert a new agent into the agents table and return the new agent's id."""  # Explain what save_agent does.
    if isinstance(name, dict):  # Support passing a single agent dictionary as the first argument.
        agent_dict = name  # Keep a clear variable name for the dictionary.
        name = agent_dict.get("name", "")  # Read the agent's name from the dictionary.
        description = agent_dict.get("description", "")  # Read the description from the dictionary.
        system_prompt = agent_dict.get("system_prompt", "")  # Read the system prompt from the dictionary.
        output_format = agent_dict.get("output_format", "")  # Read the output format from the dictionary.
        test_input = agent_dict.get("test_input", "")  # Read the test input from the dictionary.
        test_expected_keywords = agent_dict.get("test_expected_keywords", "")  # Read test keywords from the dictionary.
    if isinstance(test_expected_keywords, list):  # Check if keywords were given as a Python list instead of text.
        test_expected_keywords = ", ".join(str(item) for item in test_expected_keywords)  # Join list items into one string.
    init_db()  # Make sure the agents table exists before we try to insert a row.
    created_at = datetime.now(timezone.utc).isoformat()  # Create a standard UTC timestamp string for right now.
    with _get_connection() as conn:  # Open a connection to reagent.db.
        cursor = conn.execute(  # Insert the new agent safely using ? placeholders.
            """
            INSERT INTO agents (
                name, description, system_prompt, output_format,
                test_input, test_expected_keywords, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,  # SQL statement that inserts one new row into the agents table.
            (name, description, system_prompt, output_format, test_input, test_expected_keywords, created_at),  # Values tuple.
        )  # Run the insert query and save the cursor so we can read the new id.
        return cursor.lastrowid  # Return the auto-generated integer id of the newly saved agent.
# 3. Return all agents as a list of dictionaries.
def list_agents() -> list[dict]:  # Fetch every row from the agents table and convert each to a dict.
    """Return a list of all agents stored in the database as dictionaries."""  # Explain what list_agents does.
    init_db()  # Make sure the agents table exists before querying it.
    with _get_connection() as conn:  # Open a connection to reagent.db.
        conn.row_factory = sqlite3.Row  # Tell SQLite to return rows with column names instead of plain tuples.
        rows = conn.execute("SELECT * FROM agents ORDER BY id").fetchall()  # Read all agent rows ordered by id.
        return [dict(row) for row in rows]  # Convert each sqlite3.Row object into a normal Python dictionary.
# 4. Return a single agent by id, or None if it does not exist.
def get_agent(agent_id: int) -> dict | None:  # Look up one agent row by its integer id.
    """Return one agent as a dictionary by id, or None if not found."""  # Explain what get_agent does.
    init_db()  # Make sure the agents table exists before querying it.
    with _get_connection() as conn:  # Open a connection to reagent.db.
        conn.row_factory = sqlite3.Row  # Return rows that can be converted into dictionaries with column names.
        row = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()  # Find the matching row.
        return dict(row) if row is not None else None  # Convert the row to a dict if found, otherwise return None.
# 5. Update usage count and reliability score after running an agent.
def record_use(agent_id: int, success: bool) -> None:  # Record one run of an agent and adjust its reliability score.
    """Increment times_used by 1 and adjust reliability_score (+0.1 on success up to 1.0, -0.1 on failure down to 0.0)."""  # Docstring.
    init_db()  # Make sure the agents table exists before updating it.
    with _get_connection() as conn:  # Open a connection to reagent.db.
        conn.row_factory = sqlite3.Row  # Allow reading columns by name from the fetched row.
        row = conn.execute(  # Look up the agent's current usage count and reliability score.
            "SELECT times_used, reliability_score FROM agents WHERE id = ?",  # SQL query to get current stats.
            (agent_id,),  # Pass agent_id safely as a 1-item tuple.
        ).fetchone()  # Fetch the matching row (or None if the id does not exist).
        if row is None:  # Check if no agent exists with this id.
            return  # Do nothing and exit cleanly if the agent id was not found.
        current_uses = row["times_used"] if row["times_used"] is not None else 0  # Default NULL times_used to 0.
        current_score = row["reliability_score"] if row["reliability_score"] is not None else 1.0  # Default NULL score to 1.0.
        new_uses = current_uses + 1  # Add 1 to the total number of times this agent was used.
        change = 0.1 if success else -0.1  # Pick +0.1 when the run succeeded, or -0.1 when it failed.
        new_score = round(max(0.0, min(1.0, current_score + change)), 4)  # Keep the score between 0.0 and 1.0 cleanly.
        conn.execute(  # Save the updated times_used and reliability_score back into the database.
            "UPDATE agents SET times_used = ?, reliability_score = ? WHERE id = ?",  # SQL UPDATE statement.
            (new_uses, new_score, agent_id),  # Provide the new count, new score, and target agent_id.
        )  # Run the update query (committed automatically when exiting the 'with' block).
# Standalone test block so you can run `python registry.py` directly.
if __name__ == "__main__":  # Only run this test code when registry.py is executed directly.
    init_db()  # Create the database and agents table if they do not exist yet.
    print("registry ready")  # Confirm that the database initialized successfully.
    dummy_id = save_agent(  # Save one sample dummy agent and store its returned id.
        name="dummy_greeter",  # Give the dummy agent a simple name.
        description="A sample agent that greets the user politely.",  # Describe what the dummy agent does.
        system_prompt="You are a friendly assistant. Always greet the user warmly.",  # Provide a sample system prompt.
        output_format="One short greeting sentence.",  # Describe the expected output format.
        test_input="Say hello to Alex.",  # Provide a short sample test input.
        test_expected_keywords="hello",  # Provide an expected keyword for testing.
    )  # Finish saving the dummy agent.
    print(f"Saved dummy agent with id: {dummy_id}")  # Show the new agent's database id.
    all_agents = list_agents()  # Fetch all agents currently stored in the database.
    print(all_agents)  # Print the list of agent dictionaries so you can inspect them.
