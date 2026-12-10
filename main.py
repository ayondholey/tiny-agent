import os
import argparse
from dotenv import load_dotenv
from openai import OpenAI
from prompts import system_prompt
import json
from call_function import available_functions, call_function
import sys

parser = argparse.ArgumentParser(description="Chatbot")
parser.add_argument("user_prompt", type=str, help="User prompt")
parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
args = parser.parse_args()


load_dotenv()
api_key = os.environ.get("OPENROUTER_API_KEY")

if api_key is None:
    raise RuntimeError("OPENROUTER_API_KEY environment variable not found")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=api_key,
)

messages = [
    {"role": "system", "content": system_prompt},
    {"role": "user", "content": args.user_prompt},
]



# Make sure `import sys` is at the top of main.py

for _ in range(20):
    response = client.chat.completions.create(
        model="openrouter/free",
        messages=messages,
        temperature=0.5,
        tools=available_functions,
    )

    if response.usage is None:
        raise RuntimeError(
            "API request failed: usage metadata is missing from the response"
        )

    if args.verbose:
        print(f"User prompt: {args.user_prompt}")
        print(f"Prompt tokens: {response.usage.prompt_tokens}")
        print(f"Response tokens: {response.usage.completion_tokens}")

    message = response.choices[0].message
    messages.append(message)

    if message.tool_calls:
        for tool_call in message.tool_calls:
            result_message = call_function(tool_call, verbose=args.verbose)
            if not result_message.get("content"):
                raise RuntimeError("Tool call returned empty content")
            messages.append(result_message)
            if args.verbose:
                print(f"-> {result_message['content']}")
    else:
        print(f"Response:\n{message.content}")
        break
else:
    print("Error: Maximum iterations (20) reached without a final response.")
    sys.exit(1)