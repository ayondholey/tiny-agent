# Autonomous CLI Coding Agent (Built from Scratch in Python)

An autonomous, tool-calling AI coding agent built from scratch in Python using OpenAI-compatible function calling via [OpenRouter](https://openrouter.ai/). Given a natural-language task or bug report, the agent independently explores a sandboxed codebase, reads files, writes fixes, executes Python scripts/tests, and iterates in a feedback loop until the task is solved.

---

## Table of Contents
1. [Project Overview & Architecture](#1-project-overview--architecture)
2. [Directory Structure](#2-directory-structure)
3. [Available Agent Tools & Sandboxing](#3-available-agent-tools--sandboxing)
4. [Installation & Usage](#4-installation--usage)
5. [Engineering Retrospective: Challenges, Fixes & Lessons Learned](#5-engineering-retrospective-challenges-fixes--lessons-learned)

---

## 1. Project Overview & Architecture

Rather than relying on high-level agent frameworks (like LangChain or CrewAI), this agent implements the raw **ReAct / Tool-Use Loop** directly over chat completions:

1. **Prompt & Schema Injection:** `main.py` accepts a CLI prompt via `argparse`, loads the `OPENROUTER_API_KEY` from `.env`, and sends the conversation history alongside JSON tool declarations (`available_functions`) to the LLM.
2. **Tool Selection (`message.tool_calls`):** When the LLM needs external information or wants to modify code, it returns structured `tool_calls` instead of plain text (`message.content = None`).
3. **Sandboxed Dispatch (`call_function.py`):** `call_function()` parses the JSON arguments, injects a hidden `working_directory="./calculator"` constraint (preventing path-traversal escapes), dispatches the call to the matching local Python function, and wraps the string output in a `{"role": "tool", "tool_call_id": ..., "content": ...}` message.
4. **Iterative Agent Loop (`for _ in range(20)`):** Both the assistant's tool-call request and the tool's execution output are appended back into `messages` in strict order (`assistant -> tool -> assistant`). The loop repeats up to 20 turns until the LLM stops requesting tools and outputs a final natural-language answer (or exits with status code `1` if the iteration cap is reached).

### End-to-End Autonomous Bug-Fix Flow
When prompted with `"Fix the bug: 3 + 7 * 2 shouldn't be 20"`, the agent autonomously executes:
1. `get_files_info` $\rightarrow$ Discovers `main.py`, `tests.py`, and the `pkg/` directory.
2. `get_file_content` $\rightarrow$ Reads `main.py` and `pkg/calculator.py`, identifying that operator precedence for `+` was erroneously set to `3` instead of `1`.
3. `write_file` $\rightarrow$ Patches `pkg/calculator.py` to restore standard arithmetic precedence.
4. `run_python_file` $\rightarrow$ Executes `tests.py` and `main.py "3 + 7 * 2"` to verify the output is now `17` before reporting completion.

---

## 2. Directory Structure

```text
bootdev-agent-course/
├── main.py                     # CLI entrypoint, argparse config, and 20-step agent loop
├── call_function.py            # Function registry, JSON argument parser, and tool dispatcher
├── functions/                  # Sandboxed tool implementations + OpenAI JSON schemas
│   ├── get_files_info.py       # Lists directory contents and file sizes
│   ├── get_file_content.py     # Reads file contents safely (with character truncation)
│   ├── write_file.py           # Creates/overwrites files inside the working directory
│   └── run_python_file.py      # Executes .py files via subprocess.run() with a 30s timeout
├── calculator/                 # Target sandboxed codebase the agent inspects and repairs
│   ├── main.py
│   ├── tests.py
│   └── pkg/
│       └── calculator.py
├── pyproject.toml              # Project dependencies managed via uv
└── .env                        # Environment variables (OPENROUTER_API_KEY)


## 3. Available Agent Tools & Sandboxing

Every tool enforces strict path validation using `os.path.abspath()`, `os.path.normpath()`, and `os.path.commonpath()` so the LLM can never read, write, or execute files outside `./calculator`:

| Tool Name | Function Signature | Purpose & Security Guardrails |
| :--- | :--- | :--- |
| **`get_files_info`** | `(working_directory, directory=".")` | Lists files and subdirectories with byte sizes. Blocks traversal outside `working_directory` (e.g., `../`). |
| **`get_file_content`** | `(working_directory, file_path)` | Reads text files and truncates oversized outputs to prevent context-window overflow. |
| **`write_file`** | `(working_directory, file_path, content)` | Creates parent directories if needed and writes content exclusively inside `working_directory`. |
| **`run_python_file`** | `(working_directory, file_path, args=None)` | Validates `.py` extension, runs via `subprocess.run(..., cwd=working_dir_abs, capture_output=True, text=True, timeout=30)`, and returns formatted `STDOUT`, `STDERR`, and exit codes. |

---

## 4. Installation & Usage

### Prerequisites
* Python 3.12+
* [`uv`](https://docs.astral.sh/uv/) package manager
* An [OpenRouter API key](https://openrouter.ai/keys)

### Setup
```bash
git clone <your-repo-url>
cd bootdev-agent-course
uv sync
echo 'OPENROUTER_API_KEY="your_api_key_here"' > .env




### Running the Agent
**Standard mode** (shows tool names invoked and the final answer):
```bash
uv run main.py "how does the calculator render results to the console?"

### Verbose debug mode (prints user prompt, token usage, parsed function arguments, and raw tool outputs):

```bash
uv run main.py "Fix the bug: 3 + 7 * 2 shouldn't be 20." --verbose


# 5. Engineering Retrospective: Challenges, Fixes & Lessons Learned

Building this agent from first principles exposed several real-world failure modes in LLM tool-use systems. Below are the exact bottlenecks I encountered while building and debugging the project, how I resolved them, and what they taught me.

## 1. Ambiguous Tool Schemas Causing Tool-Selection Hesitation

### The Problem
When given a direct prompt like `"run main.py"`, the LLM intermittently called `get_files_info({'directory': ''})` instead of `run_python_file({'file_path': 'main.py'})`.

Because the schema description was too passive, the model doubted whether `main.py` existed and wasted a turn inspecting the directory first.

### How I Solved It
- Rewrote `schema_run_python_file` with explicit behavioral instructions:
  - "Directly executes a Python (.py) file..."
  - "Always call this immediately when the user asks to run or execute a Python file—do not list directory contents first."
- Lowered sampling randomness (temperature).

### Lesson Learned
In tool-calling agents, JSON schema descriptions are prompt engineering. Vague descriptions cause models to over-explore or pick safe read-only tools instead of taking decisive action.

---

## 2. Missing Function Imports in the Dispatch Registry (NameError)

### The Problem
While wiring `call_function.py`, I initially imported only the JSON schema dictionaries (`schema_get_files_info`, etc.) and forgot to import the underlying Python callables (`get_files_info`, `get_file_content`, `run_python_file`, `write_file`).

This triggered a `NameError` at runtime when building `function_map`.

### How I Solved It
- Separated the declarative layer (JSON schemas passed to the LLM API) from the execution layer.
- Maintained Python function references in `function_map: dict[str, Callable[..., str]]`.
- Imported both schemas and their corresponding functions explicitly.

### Lesson Learned
An LLM never executes code—it only emits structured JSON requests.

Keeping a clean boundary between:
- Schema declarations (what the model sees).
- Sandboxed callables (what the host OS runs with injected `working_directory` arguments).

This separation is critical for maintainability and security.

---

## 3. Understanding `--verbose` vs. Final Agent Responses & Conversation State

### The Problem
At first, it was easy to confuse the intermediate tool output printed under:

`if args.verbose: print(f"-> {result_message['content']}")`

with the LLM's final response.

It was also easy to overlook why `messages.append(message)` must happen before `messages.append(result_message)`.

### How I Solved It
I traced the exact lifecycle of a multi-turn loop:

- **Verbose mode:** A diagnostic window into local Python tool outputs being fed into the model (`-> ...`), plus token telemetry.
- **Final response:** `Response:\n{message.content}` executes only on the final iteration when `message.tool_calls` is empty.
- **Tool correlation:** Every tool response must reference the exact `tool_call.id` of the preceding assistant message so the model can correlate parallel or sequential tool results.

### Lesson Learned
An AI agent is fundamentally a `while` / bounded `for` loop managing an append-only message log:

`user → assistant [tool_calls] → tool [tool_call_id] → assistant [final text]`

---

## 4. Process Isolation & Exit Codes (`subprocess.run` and `sys.exit`)

### The Problem
Executing untrusted or buggy target scripts inside the agent required capturing both `stdout` and `stderr` without crashing the host agent.

It was also necessary to signal failure cleanly if the agent exceeded its 20-iteration budget.

### How I Solved It

**A. Process isolation**

Used:

`subprocess.run(..., cwd=working_dir_abs, capture_output=True, text=True, timeout=30)`

This ensures:
- Child scripts run in the target directory.
- Relative imports work correctly.
- Execution cannot hang indefinitely because of the 30-second timeout.

**B. Exit-code handling**

Used a Python `for ... else:` construct together with `sys.exit(1)`.

This ensures that hitting the 20-step ceiling without a `break` returns a non-zero exit code to the OS and CI/CLI test runners.

### Lesson Learned
Reliable CLI agents depend on OS-level contracts:
- **Timeouts** prevent infinite hangs in generated code.
- **Exit codes (0 vs. 1)** allow automated harnesses to verify success or failure programmatically.





## 🧪 Experiment Log: Multi-Step, Multi-Tool Checkpoint

**Goal:** Validate that the CLI agent can autonomously solve a 3-step task requiring 2+ tools using the prompt: *"Search the web for the population of Kolkata, read `notes.txt`, and compute population divided by the number in `notes.txt`."*

**Challenges Faced:**
* The existing toolset only supported local sandboxed operations (`get_file_content`, `get_files_info`, `write_file`, `run_python_file`) and lacked a web search tool.
* The function dispatcher (`call_function.py`) unconditionally injected `working_directory="./calculator"` into every tool call, which would raise a `TypeError` for external tools that do not accept a directory parameter.

**Changes Made:**
* Added a keyless DuckDuckGo search tool (`functions/web_search.py`) using `ddgs` (`uv add ddgs`) and registered its OpenAI-compatible tool schema.
* Updated `call_function.py` to scope `working_directory` injection exclusively to local file/Python tools via a `TOOLS_WITH_WORKING_DIR` set, and added `str(result)` casting for safe tool responses.
* Updated `prompts.py` to inform the agent of the new `web_search` capability and created `calculator/notes.txt` containing `1000`.

**Result:**
The agent passed the checkpoint by autonomously chaining **4 tools across 4 turns**:
1. `web_search` → fetched Kolkata's 2011 census population (`4,496,694`).
2. `get_file_content` → read `notes.txt` (`1000`).
3. `write_file` → generated `calculator/compute.py` to perform the division.
4. `run_python_file` → executed `compute.py` and returned the exact result: **`4496.694`**.

**Key Takeaways:**
* **Deterministic Computation:** Without a dedicated calculator tool, the agent reliably fell back to writing and executing a Python script rather than risking LLM arithmetic errors.
* **Dispatcher Isolation:** Separating sandboxed local tools from external API tools in the dispatcher keeps the architecture extensible as more tools are added.
* **Context Growth:** Prompt tokens scaled from `909` (turn 1) to `3,664` (final turn) as tool outputs accumulated in the message history—an important factor to monitor when scaling to longer multi-step tasks.