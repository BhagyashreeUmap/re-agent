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
# 1. Create the agents and runs tables if they do not exist yet.
def init_db() -> None:  # Initialize the database and create both tables safely.
    """Create the agents and runs tables in reagent.db if they do not already exist."""  # Explain what init_db does.
    with _get_connection() as conn:  # Open a connection that automatically commits and closes when done.
        conn.execute(  # Run an SQL command to create the agents table only if it is missing.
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
        )  # Finish running the CREATE TABLE command for agents.
        conn.execute(  # Run an SQL command to create the runs table only if it is missing.
            """
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task TEXT,
                was_reused INTEGER,
                agent_id INTEGER,
                agent_name TEXT,
                creation_time REAL,
                test_time REAL,
                matching_time REAL,
                execution_time REAL,
                total_time REAL,
                match_method TEXT,
                created_at TEXT
            )
            """  # Define all columns for the runs table so every task run and its timings can be saved.
        )  # Finish running the CREATE TABLE command for runs.
        run_columns = {row[1] for row in conn.execute("PRAGMA table_info(runs)").fetchall()}  # Check existing runs columns.
        if "match_method" not in run_columns:  # If an older reagent.db exists without match_method, add it safely.
            conn.execute("ALTER TABLE runs ADD COLUMN match_method TEXT")  # Add match_method column to existing runs table.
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
# 6. Log one completed run into the runs table and return its new id.
def log_run(  # Save details and timing metrics for one task run in the runs table.
    task: str,  # The task text that was executed.
    was_reused: bool | int,  # Whether an existing agent was reused (stored as 1) or newly created (0).
    agent_id: int | None,  # The database id of the agent that ran the task.
    agent_name: str,  # The name of the agent that ran the task.
    creation_time: float,  # Seconds spent creating the agent (0.0 if reused).
    test_time: float,  # Seconds spent testing the new agent (0.0 if reused).
    matching_time: float,  # Seconds spent matching the task to existing agents.
    execution_time: float,  # Seconds spent running the agent on the task.
    total_time: float,  # Total seconds taken across all steps.
    match_method: str = "",  # How the agent was chosen ("keyword", "llm", or "created").
) -> int:  # Return the auto-generated integer id of the newly logged run.
    """Insert one run record into the runs table and return the new run's id."""  # Explain what log_run does.
    init_db()  # Make sure both tables exist before inserting a run row.
    was_reused_int = 1 if was_reused else 0  # Convert True/False or integer into 1 or 0 for SQLite.
    created_at = datetime.now(timezone.utc).isoformat()  # Create a standard UTC timestamp string for right now.
    with _get_connection() as conn:  # Open a connection to reagent.db.
        cursor = conn.execute(  # Insert the run row safely using ? placeholders.
            """
            INSERT INTO runs (
                task, was_reused, agent_id, agent_name,
                creation_time, test_time, matching_time, execution_time, total_time, match_method, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,  # SQL statement that inserts one new row into the runs table.
            (  # Pack all 11 column values into a tuple matching the ? placeholders above.
                task,  # Store the task text.
                was_reused_int,  # Store 1 if reused, 0 if newly created.
                agent_id,  # Store the agent's id.
                agent_name,  # Store the agent's name.
                float(creation_time),  # Store creation time as a float number.
                float(test_time),  # Store test time as a float number.
                float(matching_time),  # Store matching time as a float number.
                float(execution_time),  # Store execution time as a float number.
                float(total_time),  # Store total time as a float number.
                str(match_method or ""),  # Store which matching path was used ("keyword", "llm", or "created").
                created_at,  # Store the UTC timestamp when this run was logged.
            ),  # Finish building the values tuple.
        )  # Run the insert query and save the cursor so we can read the new id.
        return cursor.lastrowid  # Return the auto-generated integer id of the newly saved run.
# 7. Return the most recent runs as a list of dictionaries, newest first.
def list_runs(limit: int = 20) -> list[dict]:  # Fetch up to `limit` recent runs ordered from newest to oldest.
    """Return the most recent runs from the runs table as a list of dictionaries, newest first."""  # Docstring.
    init_db()  # Make sure the runs table exists before querying it.
    with _get_connection() as conn:  # Open a connection to reagent.db.
        conn.row_factory = sqlite3.Row  # Tell SQLite to return rows with column names so we can convert to dict.
        rows = conn.execute(  # Query the runs table ordered from highest id (newest) to lowest.
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?",  # SQL query for newest runs first.
            (int(limit),),  # Safely pass the maximum number of rows to return.
        ).fetchall()  # Fetch all matching rows from the query.
        return [dict(row) for row in rows]  # Convert each sqlite3.Row object into a normal Python dictionary.
# Standalone test block so you can run `python registry.py` directly.
if __name__ == "__main__":  # Only run this test code when registry.py is executed directly.
    init_db()  # Create the database and both tables (agents and runs) if they do not exist yet.
    run_id = log_run(  # Log one fake test run and store its returned id.
        task="Fake test task: summarize AI news",  # Sample task description.
        was_reused=False,  # Pretend a new agent was created for this fake run.
        agent_id=1,  # Pretend the agent had id 1.
        agent_name="fake-summarizer",  # Sample agent name.
        creation_time=1.25,  # Fake creation time in seconds.
        test_time=0.80,  # Fake test time in seconds.
        matching_time=0.00,  # Fake matching time in seconds.
        execution_time=0.95,  # Fake execution time in seconds.
        total_time=3.00,  # Fake total time in seconds.
    )  # Finish logging the fake run.
    print(f"Logged fake run with id: {run_id}")  # Print the id of the fake run we just saved.
    print(list_runs())  # Fetch and print the most recent runs from the database.
