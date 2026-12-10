import os
import subprocess

schema_run_python_file = {
    "type": "function",
    "function": {
        "name": "run_python_file",
        "description": "Directly executes a Python (.py) file relative to the working directory with optional command-line arguments and returns its output. Always call this immediately when the user asks to run or execute a Python file—do not list directory contents first.",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "The path to the Python (.py) file to execute, relative to the working directory (e.g., 'main.py' or 'tests.py').",
                },
                "args": {
                    "type": "array",
                    "items": {
                        "type": "string",
                    },
                    "description": "Optional list of command-line arguments to pass to the Python script.",
                },
            },
            "required": ["file_path"],
        },
    },
}

def run_python_file(
    working_directory: str, file_path: str, args: list[str] | None = None
) -> str:
    try:
        working_dir_abs = os.path.abspath(working_directory)
        absolute_file_path = os.path.normpath(os.path.join(working_dir_abs, file_path))

        # 1. Reject paths outside the permitted working directory
        valid_target_file = (
            os.path.commonpath([working_dir_abs, absolute_file_path])
            == working_dir_abs
        )
        if not valid_target_file:
            return f'Error: Cannot execute "{file_path}" as it is outside the permitted working directory'

        # 2. Reject missing files or directories
        if not os.path.isfile(absolute_file_path):
            return f'Error: "{file_path}" does not exist or is not a regular file'

        # 3. Reject non-Python files
        if not file_path.endswith(".py"):
            return f'Error: "{file_path}" is not a Python file'

        # 4. Build command and extend with optional args
        command = ["python", absolute_file_path]
        if args:
            command.extend(args)

        # 5. Execute inside working_directory with a 30s timeout
        completed = subprocess.run(
            command,
            cwd=working_dir_abs,
            capture_output=True,
            text=True,
            timeout=30,
        )

        # 6. Format the CompletedProcess output
        output_parts = []
        if completed.returncode != 0:
            output_parts.append(f"Process exited with code {completed.returncode}")

        if not completed.stdout and not completed.stderr:
            output_parts.append("No output produced")
        else:
            if completed.stdout:
                output_parts.append(f"STDOUT:\n{completed.stdout}")
            if completed.stderr:
                output_parts.append(f"STDERR:\n{completed.stderr}")

        return "\n".join(output_parts)
    except Exception as e:
        return f"Error: executing Python file: {e}"



        