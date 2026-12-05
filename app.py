import base64  # Used to place logo.png inside the header HTML.
import io  # Save the cleaned logo in memory.
import html  # Escape any user or agent text before putting it inside HTML.
import os  # Check whether logo.png exists.
import re  # Remove markdown symbols from the short answer preview.
import pandas as pd  # Build clean tables.
import streamlit as st  # Web dashboard.
from PIL import Image, ImageChops  # Crop the empty space around the logo (installed with Streamlit).
from main import compare_runs, run_task  # Backend task runner and comparison helper.
from registry import init_db, list_agents, list_runs  # SQLite helpers.

st.set_page_config(page_title="ReAgent", layout="wide")

PREVIEW_ROWS = 5  # Most rows in a small table (short screens show 3); "Show all" opens the rest.

# ==============================================================================
# CSS
# ==============================================================================
CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background:#0B0F19 !important; color:#E2E8F0; font-family:'Inter',sans-serif;
}
/* Hide Streamlit's top bar and footer so the whole screen is ours */
[data-testid="stHeader"], [data-testid="stToolbar"], footer { display:none !important; }
.block-container { max-width:1700px !important; padding:0.75rem 1rem 0.5rem !important; }
.block-container > [data-testid="stVerticalBlock"] { gap:0.65rem !important; }
/* Style-only elements must not take up space */
[data-testid="stElementContainer"]:has(style) { display:none !important; }

/* Header: big logo on its own, tagline in a separate bar */
.ra-header { display:flex; align-items:center; gap:1rem; height:68px; }
.ra-header img { height:64px; width:auto; max-width:45%; object-fit:contain; flex:0 0 auto; }
.ra-brand { font-size:2.2rem; font-weight:700; color:#FFF; }
.ra-sub { flex:1; color:#CBD5E1; font-size:1.08rem; font-weight:500; text-align:right; }

/* Cards: same fixed height in a row, so tops and bottoms line up */
[class*="st-key-card_"] { background:#1E293B; border:1px solid #334155; border-radius:14px;
    padding:0.7rem 1rem; gap:0.45rem !important; overflow:hidden; flex-wrap:nowrap !important; }
[class*="st-key-card_"] { flex:0 0 auto !important; }
.st-key-card_input, .st-key-card_answer, .st-key-card_timing {
    height:clamp(290px, calc(100vh - 142px - clamp(228px, 40vh - 40px, 300px)), 500px) !important; }
.st-key-card_registry, .st-key-card_history { height:clamp(228px, 40vh - 40px, 300px) !important; }
[data-testid="stMarkdownContainer"]:has([class^="ra-"]) { margin-bottom:0 !important; }
/* Buttons at the bottom of cards */
[class*="st-key-show_"] { margin-top:auto !important; }
[class*="st-key-show_"] button { min-height:34px; padding:0.2rem 1rem; background:#0F172A;
    color:#C7D2FE; border:1px solid #475569; border-radius:9px; }
[class*="st-key-show_"] button:hover { border-color:#818CF8; color:#FFF; }

.ra-title { font-size:1.12rem; font-weight:600; color:#FFF; padding-bottom:0.4rem;
    border-bottom:1px solid #334155; line-height:1.4; }

/* Input */
[data-testid="stTextInput"] label p { color:#CBD5E1; }
[data-testid="stTextInput"] div[data-baseweb="input"], [data-testid="stTextInput"] input {
    background:#0F172A !important; color:#F8FAFC !important; }
.st-key-run_task_btn button { background:#6366F1; border:1px solid #6366F1; color:#FFF;
    border-radius:10px; font-weight:600; }
.st-key-run_task_btn button:hover { background:#4F46E5; border-color:#4F46E5; color:#FFF; }

/* Badges and agent text */
.ra-badges { display:flex; flex-wrap:wrap; gap:0.4rem; }
.ra-badge { padding:0.12rem 0.7rem; border-radius:999px; font-size:0.82rem; font-weight:600; border:1px solid; }
.green { color:#6EE7B7; border-color:#34D39977; background:#10B98129; }
.blue { color:#93C5FD; border-color:#60A5FA77; background:#3B82F629; }
.amber { color:#FCD34D; border-color:#FBBF2477; background:#F59E0B29; }
.purple { color:#C4B5FD; border-color:#A78BFA77; background:#8B5CF62E; }
.gray { color:#CBD5E1; border-color:#94A3B859; background:#94A3B829; }
.ra-agent { font-size:0.95rem; margin-top:0.45rem; overflow-wrap:anywhere; }
.ra-clamp { display:-webkit-box; -webkit-box-orient:vertical; overflow:hidden; overflow-wrap:anywhere; }
.ra-why { -webkit-line-clamp:2; color:#94A3B8; font-size:0.85rem; margin-top:0.2rem; line-height:1.45; }
.ra-preview { -webkit-line-clamp:6; white-space:pre-line; font-size:0.97rem; line-height:1.6; color:#E2E8F0; }
@media (min-height:700px) { .ra-preview { -webkit-line-clamp:8; } }
@media (min-height:850px) { .ra-preview { -webkit-line-clamp:12; } }

/* Empty-state box */
.ra-empty { background:#0F172A; border:1px dashed #334155; border-radius:10px;
    padding:0.8rem; color:#94A3B8; font-size:0.9rem; text-align:center; }

/* Timing tiles */
.ra-grid { display:grid; gap:0.3rem; margin-bottom:0.3rem; }
.two { grid-template-columns:1fr 1fr; }
.ra-tile { display:flex; justify-content:space-between; align-items:center; gap:0.4rem;
    background:#0F172A; border:1px solid #283548; border-radius:8px; padding:0.2rem 0.6rem; }
.ra-tile span { color:#94A3B8; font-size:0.82rem; }
.ra-tile b { color:#F8FAFC; font-size:0.92rem; font-variant-numeric:tabular-nums; }
.ra-tile.hi { background:#6366F129; border-color:#818CF880; }
.ra-tile.hi span { color:#E0E7FF; }
.ra-tile.hi b { color:#A5B4FC; font-size:1.15rem; }
.wide { grid-column:1 / -1; }
.ra-note { color:#94A3B8; font-size:0.76rem; text-align:center; }

/* Tables: fixed layout, so they can never scroll sideways */
.ra-table { width:100%; table-layout:fixed; border-collapse:collapse; background:#0F172A; margin:0; }
.ra-table th, .ra-table td { border:0 !important; border-bottom:1px solid #1E293B !important;
    padding:0.28rem 0.5rem !important; font-size:0.84rem; text-align:left; line-height:1.35; }
.ra-table th { color:#94A3B8; font-weight:600; background:#0B1120; }
.ra-table td { color:#E2E8F0; }
.ra-table.short th, .ra-table.short td { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ra-table.full th, .ra-table.full td { white-space:normal; overflow-wrap:break-word; vertical-align:top; }
.ra-table .num { text-align:right; font-variant-numeric:tabular-nums; }

/* Short screens show 3 table rows, tall screens show 5 */
@media (max-height:849px) { .ra-table.short tbody tr:nth-child(n+4) { display:none; } }
/* "Show all" page: grows with its content, every column fits the screen width */
.st-key-full_view { background:#1E293B; border:1px solid #334155; border-radius:14px; padding:1rem; }
.st-key-full_view :is(h1,h2,h3,h4,h5,h6,p,li,strong,em,td,summary) { color:#E2E8F0; }
.st-key-full_view pre, .st-key-full_view pre code { white-space:pre-wrap !important; overflow-wrap:anywhere;
    background:#0F172A !important; color:#E2E8F0 !important; }
.st-key-full_view [data-testid="stMarkdownContainer"] table { display:table; width:100%; table-layout:fixed;
    overflow-wrap:anywhere; }
.st-key-back_btn button { background:#6366F1; color:#FFF; border:1px solid #6366F1; border-radius:9px; }
[data-testid="stCaptionContainer"] p { color:#94A3B8; font-size:0.8rem; text-align:center; margin:0; }

/* Narrow screens (phones): let cards grow normally */
@media (max-width:640px) {
    [class*="st-key-card_"] { height:auto !important; }
    .ra-sub { display:none; }
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ==============================================================================
# HELPERS
# ==============================================================================
def show_html(markup: str) -> None:
    """Draw a piece of custom HTML."""
    st.markdown(markup, unsafe_allow_html=True)


def card_title(text: str) -> None:
    """Heading used at the top of every card."""
    show_html(f'<div class="ra-title">{html.escape(text)}</div>')


def empty_box(text: str) -> None:
    """Message shown when there is nothing to display yet."""
    show_html(f'<div class="ra-empty">{html.escape(text)}</div>')


def badges_html(was_reused: bool, match_method: str) -> str:
    """Colored Status and Match path badges."""
    method = (match_method or "").strip().lower()
    color = {"keyword": "amber", "llm": "purple", "created": "gray"}.get(method, "gray")
    label = method if method in ("keyword", "llm", "created") else "N/A"
    status, status_color = ("Reused", "green") if was_reused else ("Created", "blue")
    return (f'<div class="ra-badges"><span class="ra-badge {status_color}">{status}</span>'
            f'<span class="ra-badge {color}">Match: {label}</span></div>')


def tile(label: str, value: object, extra: str = "") -> str:
    """One small label/value box."""
    return (f'<div class="ra-tile {extra}"><span>{html.escape(label)}</span>'
            f"<b>{float(value or 0.0):.2f}s</b></div>")


def logo_data_uri(path: str) -> str:
    """Remove the logo's plain background and empty margins, so the logo itself looks big."""
    image = Image.open(path).convert("RGBA")
    corner = image.getpixel((0, 0))
    if corner[3] > 0:  # Solid background: make pixels that match the corner color see-through.
        diff = ImageChops.difference(image.convert("RGB"), Image.new("RGB", image.size, corner[:3]))
        r, g, b = diff.split()
        strength = ImageChops.lighter(ImageChops.lighter(r, g), b)
        alpha = strength.point(lambda v: 0 if v <= 6 else min(255, (v - 6) * 8))
        image.putalpha(ImageChops.multiply(alpha, image.getchannel("A")))
    box = image.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()  # Area with visible pixels.
    if box:
        image = image.crop(box)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def plain_preview(answer: object) -> str:
    """Turn the markdown answer into clean plain text for the short preview."""
    text = str(answer or "")
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)  # Remove heading marks.
    text = re.sub(r"(?m)^\s*[-*_]{3,}\s*$", "", text)  # Remove divider lines.
    text = re.sub(r"\*\*|__|`", "", text)  # Remove bold and code marks.
    text = re.sub(r"(?m)^\s*[*-]\s+", "• ", text)  # Neat bullets.
    text = re.sub(r"\n\s*\n+", "\n", text).strip()  # Remove blank lines.
    return html.escape(text[:2000])


def table_html(df: pd.DataFrame, widths: dict, kind: str) -> str:
    """Build a table that always fits its card. kind is "short" or "full"."""
    cols = [c for c in widths if c in df.columns]
    numeric = {c for c in cols if c.endswith("(s)") or c in ("Reliability", "Times used")}
    total = sum(widths[c] for c in cols) or 1
    group = "".join(f'<col style="width:{widths[c] * 100 / total:.2f}%">' for c in cols)
    head = "".join(f'<th class="{"num" if c in numeric else ""}">{html.escape(c)}</th>' for c in cols)
    body = ""
    for _, row in df.iterrows():
        cells = ""
        for c in cols:
            value = html.escape(" ".join(str(row[c]).split()))  # One clean line of safe text.
            cells += f'<td class="{"num" if c in numeric else ""}" title="{value}">{value}</td>'
        body += f"<tr>{cells}</tr>"
    return (f'<table class="ra-table {kind}"><colgroup>{group}</colgroup>'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")


def find_cold_and_reuse_runs(runs: list[dict]) -> tuple[dict | None, dict | None]:  # Find latest reuse and prior cold run.
    """Find the newest reuse run (was_reused == 1) and the newest earlier cold run (was_reused == 0)."""  # Docstring.
    reuse_run = None  # Start with no reuse run found yet.
    for run in runs:  # Walk through runs from newest to oldest (list_runs returns newest first).
        if run.get("was_reused") == 1:  # Check if this run reused an existing agent.
            reuse_run = run  # Save this newest reuse run.
            break  # Stop looking once we find the most recent reuse run.
    if reuse_run is None:  # Return early if there is no reuse run in the history yet.
        return None, None  # Signal that we cannot build a cold vs reuse comparison yet.
    reuse_id = reuse_run.get("id")  # Read the integer id of the chosen reuse run.
    if reuse_id is None:  # Guard against missing id fields so comparison never crashes.
        return None, reuse_run  # Return without a cold run if reuse_run lacks an id.
    cold_run = None  # Start with no cold run found yet.
    for run in runs:  # Walk through runs newest-first to find the closest cold run before reuse_run.
        run_id = run.get("id")  # Read this run's database id safely.
        if run.get("was_reused") == 0 and run_id is not None and run_id < reuse_id:  # Require cold run with lower id.
            cold_run = run  # Save the most recent cold run that happened before reuse_run.
            break  # Stop at the first matching cold run since runs are ordered newest first.
    return cold_run, reuse_run  # Return the (cold_run, reuse_run) pair.


def shorten_task_text(task_text: object, max_chars: int = 120) -> str:  # Trim oversized task strings for table display.
    """Collapse newlines and trim unusually long task strings so history rows stay tidy."""  # Brief docstring.
    cleaned = " ".join(str(task_text or "").split())  # Collapse extra whitespace and newlines into single spaces.
    if len(cleaned) <= max_chars:  # Keep normal task descriptions untouched.
        return cleaned  # Return the clean string as-is when within max_chars.
    return cleaned[: max_chars - 3] + "..."  # Add ellipsis when a pasted task exceeds max_chars.


def build_agents_dataframe(agents: list[dict]) -> pd.DataFrame:  # Format registry rows into a clean DataFrame.
    """Convert raw agent dictionaries into a display DataFrame with friendly column names."""  # Brief docstring.
    raw_df = pd.DataFrame(agents)  # Create a pandas DataFrame from the list of agent dicts.
    column_map = {  # Map internal SQLite column names to clean dashboard labels.
        "name": "Name",  # Agent identifier name.
        "description": "Description",  # Short explanation of what the agent does.
        "reliability_score": "Reliability",  # Agent reliability score from 0.0 to 1.0.
        "times_used": "Times used",  # Number of times this agent has run.
    }  # Finish defining the column rename mapping.
    available_cols = [col for col in column_map if col in raw_df.columns]  # Keep only columns that actually exist.
    clean_df = raw_df[available_cols].rename(columns=column_map)  # Select and rename existing columns cleanly.
    if "Reliability" in clean_df.columns:  # Format reliability scores neatly to 2 decimals when present.
        clean_df["Reliability"] = (  # Convert reliability values into clean two-decimal strings.
            pd.to_numeric(clean_df["Reliability"], errors="coerce")  # Coerce values to numbers safely.
            .fillna(0.0)  # Fill any missing values with 0.0.
            .round(2)  # Round reliability score to 2 decimal places.
            .map(lambda val: f"{val:.2f}")  # Format each score cleanly as two decimal digits.
        )  # Finish formatting the Reliability column.
    if "Times used" in clean_df.columns:  # Format usage counts as clean integers when present.
        clean_df["Times used"] = (  # Convert usage counts to integer strings without decimals.
            pd.to_numeric(clean_df["Times used"], errors="coerce")  # Coerce values to numbers safely.
            .fillna(0)  # Default any missing count to 0.
            .astype(int)  # Convert float counts to whole integers.
        )  # Finish formatting the Times used column.
    return clean_df  # Return the formatted Agent Registry DataFrame.


def build_runs_dataframe(runs: list[dict], shorten: bool = True) -> pd.DataFrame:  # Format run history rows into a clean DataFrame.
    """Convert raw run dictionaries into a display DataFrame with rounded timings and clean labels."""  # Docstring.
    raw_df = pd.DataFrame(runs)  # Create a pandas DataFrame from the list of run dicts.
    if shorten and "task" in raw_df.columns:  # Clean task text so multi-line pastes do not stretch the table vertically.
        raw_df["task"] = raw_df["task"].map(shorten_task_text)  # Keep normal tasks intact and trim huge pastes.
    if "match_method" in raw_df.columns:  # Clean up empty or missing match_method entries when present.
        raw_df["match_method"] = raw_df["match_method"].fillna("").astype(str).str.strip()  # Convert nulls to clean text.
        raw_df["match_method"] = raw_df["match_method"].replace("", "N/A")  # Replace empty strings with "N/A".
    if "was_reused" in raw_df.columns:  # Make the reuse flag clear to read in the table.
        raw_df["was_reused"] = raw_df["was_reused"].apply(lambda val: "Yes" if val == 1 else "No")  # Map 1/0 to Yes/No.
    time_columns = [  # List all timing columns that should be rounded to 2 decimal places.
        "creation_time",  # Seconds spent designing a new agent.
        "test_time",  # Seconds spent running self-tests on a new agent.
        "matching_time",  # Seconds spent finding an existing matching agent.
        "execution_time",  # Seconds spent running the chosen agent on the task.
        "total_time",  # Total elapsed seconds for the run.
    ]  # Finish listing the numeric timing columns.
    for time_col in time_columns:  # Loop over every timing column name.
        if time_col in raw_df.columns:  # Only round columns that really exist in the DataFrame.
            raw_df[time_col] = (  # Round each timing to 2 decimals and format cleanly for static table display.
                pd.to_numeric(raw_df[time_col], errors="coerce")  # Coerce values to floats safely.
                .fillna(0.0)  # Default any missing timing to 0.0.
                .round(2)  # Round timing to 2 decimal places.
                .map(lambda val: f"{val:.2f}")  # Format each timing as two decimal digits.
            )  # Finish formatting this timing column.
    column_map = {  # Map internal run column names to readable dashboard headers.
        "id": "ID",  # Run id number.
        "task": "Task",  # Task prompt text.
        "was_reused": "Reused",  # Whether an existing agent was reused.
        "agent_name": "Agent",  # Name of the agent that answered.
        "match_method": "Match path",  # Matching method used (keyword, llm, created, or N/A).
        "creation_time": "Creation (s)",  # Creation seconds.
        "test_time": "Testing (s)",  # Testing seconds.
        "matching_time": "Matching (s)",  # Matching seconds.
        "execution_time": "Execution (s)",  # Execution seconds.
        "total_time": "Total (s)",  # Total seconds.
    }  # Finish defining the Run History column mapping.
    available_cols = [col for col in column_map if col in raw_df.columns]  # Keep only columns that really exist.
    return raw_df[available_cols].rename(columns=column_map)  # Return the clean Run History DataFrame.


# ==============================================================================
# "SHOW ALL" PAGES
# ==============================================================================
def open_view(name: str) -> None:
    """Remember which page to show: "main", "answer", "registry" or "history"."""
    st.session_state["view"] = name


def answer_view() -> None:
    result = st.session_state.get("last_result") or {}
    card_title("Full Answer")
    st.markdown(f"**Agent:** {result.get('agent_name') or 'Unknown'}")
    reason = (result.get("match_reason") or "").strip()
    if reason:
        st.markdown(f"**Why:** {reason}")
    answer = result.get("answer")
    if isinstance(answer, str):
        st.markdown(answer)
    else:
        st.json(answer)


def registry_view() -> None:
    agents = list_agents()
    card_title(f"Agent Registry: all agents ({len(agents)})")
    if not agents:
        empty_box("No agents yet")
        return
    df = build_agents_dataframe(agents)
    show_html(table_html(df, {"Name": 24, "Description": 52, "Reliability": 12, "Times used": 12}, "full"))


def history_view() -> None:
    runs = list_runs(1000)
    card_title(f"Run History: all runs ({len(runs)})")
    if not runs:
        empty_box("No runs yet")
        return
    widths = {"ID": 4, "Task": 22, "Reused": 7, "Agent": 15, "Match path": 8, "Creation (s)": 9,
              "Testing (s)": 8, "Matching (s)": 9, "Execution (s)": 10, "Total (s)": 8}
    show_html(table_html(build_runs_dataframe(runs), widths, "full"))  # Long tasks are cut to 120 characters.
    long_tasks = {r.get("id"): str(r.get("task") or "") for r in runs
                  if len(" ".join(str(r.get("task") or "").split())) > 120}
    if long_tasks:
        with st.expander("View the full text of a long task"):
            picked = st.selectbox("Run ID", list(long_tasks), index=None, placeholder="Choose a run ID")
            if picked is not None:
                st.code(long_tasks[picked], language=None, wrap_lines=True)


# ==============================================================================
# HEADER
# ==============================================================================
if os.path.exists("logo.png"):
    brand = f'<img src="{logo_data_uri("logo.png")}" alt="ReAgent">'
else:
    brand = '<div class="ra-brand">ReAgent</div>'
show_html(f'<div class="ra-header">{brand}<div class="ra-sub">'
          "An agent registry that builds, verifies, and reuses agents.</div></div>")


VIEWS = {"answer": answer_view, "registry": registry_view, "history": history_view}
current_view = st.session_state.get("view", "main")
if current_view in VIEWS:
    st.button("← Back to dashboard", key="back_btn", on_click=open_view, args=("main",))
    with st.container(key="full_view"):
        VIEWS[current_view]()
    st.stop()


# ==============================================================================
# ROW 1
# ==============================================================================
col_input, col_answer, col_timing = st.columns([1, 1.3, 1], gap="small")

with col_input, st.container(key="card_input"):
    card_title("Task Input & Status")
    task = st.text_input("Task", value="", placeholder="Type your task here")
    if st.button("Run Task", type="primary", width="stretch", key="run_task_btn"):
        if not task.strip():
            st.warning("Please type a task first.")
        else:
            try:
                init_db()
                with st.spinner("Running..."):
                    result = run_task(task.strip())
                if result is None:
                    st.error("Agent creation failed. Check the terminal for the traceback.")
                else:
                    st.session_state["last_result"] = result
            except Exception as e:
                st.error(str(e))

    last_result = st.session_state.get("last_result")
    if last_result:
        reused = bool(last_result.get("was_reused"))
        name = html.escape(str(last_result.get("agent_name") or "Unknown"))
        prefix = "Reused agent" if reused else "Created new agent"
        reason = html.escape((last_result.get("match_reason") or "").strip())
        why = f'<div class="ra-clamp ra-why">Why: {reason}</div>' if reason else ""
        show_html(badges_html(reused, last_result.get("match_method"))
                  + f'<div class="ra-agent">{prefix}: <b>{name}</b></div>{why}')

with col_answer, st.container(key="card_answer"):
    card_title("Answer Output")
    if last_result:
        show_html(f'<div class="ra-clamp ra-preview">{plain_preview(last_result.get("answer"))}</div>')
        st.button("Show all", key="show_answer", width="stretch", on_click=open_view, args=("answer",))
    else:
        empty_box("Run a task to see the answer here.")

with col_timing, st.container(key="card_timing"):
    card_title("Timing & Comparison")
    if last_result:
        show_html('<div class="ra-grid two">'
                  + tile("Creation", last_result.get("creation_time"))
                  + tile("Testing", last_result.get("test_time"))
                  + tile("Matching", last_result.get("matching_time"))
                  + tile("Execution", last_result.get("execution_time"))
                  + tile("Total", last_result.get("total_time"), "wide")
                  + "</div>")
    else:
        empty_box("Run a task to see the timing breakdown here.")

    cold_run, reuse_run = find_cold_and_reuse_runs(list_runs(50))
    if cold_run is not None and reuse_run is not None:
        cmp = compare_runs(cold_run, reuse_run)
        older = html.escape(str(cmp.get("older_match_method") or "N/A"))
        newer = html.escape(str(cmp.get("newer_match_method") or "N/A"))
        show_html('<div class="ra-grid two">'
                  + tile("Net overhead saved", cmp.get("net_overhead_saved"), "hi wide")
                  + tile("Create+test saved", cmp.get("creation_test_saved"))
                  + tile("Matching added", cmp.get("matching_added"))
                  + f'</div><div class="ra-note">match path — cold: {older}, reuse: {newer}</div>')
    else:
        empty_box("Need at least one cold run and one reuse run to compare.")


# ==============================================================================
# ROW 2
# ==============================================================================
col_registry, col_history = st.columns(2, gap="small")

with col_registry, st.container(key="card_registry"):
    agents = list_agents()
    card_title(f"Agent Registry ({len(agents)})")
    if not agents:
        empty_box("No agents yet")
    else:
        df = build_agents_dataframe(agents).head(PREVIEW_ROWS)
        show_html(table_html(df, {"Name": 28, "Description": 40, "Reliability": 17, "Times used": 17}, "short"))
        st.button("Show all", key="show_registry", width="stretch", on_click=open_view, args=("registry",))

with col_history, st.container(key="card_history"):
    card_title("Run History")
    recent = list_runs(PREVIEW_ROWS)
    if not recent:
        empty_box("No runs yet")
    else:
        widths = {"ID": 7, "Task": 33, "Reused": 11, "Agent": 25, "Match path": 14, "Total (s)": 12}
        show_html(table_html(build_runs_dataframe(recent), widths, "short"))
        st.button("Show all", key="show_history", width="stretch", on_click=open_view, args=("history",))


st.caption(
    "On reuse, creation and testing are skipped entirely. Matching is the only added step — keyword matches are ~instant, LLM matches cost ~1s. Execution time varies with the live LLM, so overhead saved (not total time) is the reuse metric."
)
