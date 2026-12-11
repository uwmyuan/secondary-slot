"""
EoH runner for the second-position joint-assignment heuristic.

Requirements:
  - EoH package (already installed offline in the managed venv):
        C:\Users\admin\.workbuddy\binaries\python\envs\eoh312
  - A reachable LLM endpoint (OpenAI-compatible) OR a local server.

Usage:
  # remote (OpenAI-compatible, e.g. DeepSeek / GPT):
  python run_eoh.py --endpoint api.openai.com --key <KEY> --model gpt-4o

  # local server accepting POST and returning {"content": ["<text>"]}:
  python run_eoh.py --local http://127.0.0.1:11012/completions
"""
import argparse
import sys
import os

# Run with the EoH venv python:
#   C:\Users\admin\.workbuddy\binaries\python\envs\eoh312\Scripts\python.exe run_eoh.py ...
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eoh_second_position_prob import SecondPosProblem


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="api.openai.com")
    ap.add_argument("--key", default="")
    ap.add_argument("--model", default="gpt-4o")
    ap.add_argument("--local", default="")
    ap.add_argument("--pop_size", type=int, default=6)
    ap.add_argument("--n_pop", type=int, default=20)
    ap.add_argument("--out", default="./eoh_results")
    args = ap.parse_args()

    try:
        from eoh import EoH, LLMConfig
    except ImportError as e:
        print("EoH package not importable from this interpreter:", e)
        print("Use the EoH venv: "
              r"C:\Users\admin\.workbuddy\binaries\python\envs\eoh312\Scripts\python.exe")
        sys.exit(2)

    if args.local:
        llm = LLMConfig(use_local=True, local_url=args.local, timeout=180)
    else:
        if not args.key:
            print("ERROR: provide --key (remote) or --local <url>")
            sys.exit(2)
        llm = LLMConfig(api_endpoint=args.endpoint, api_key=args.key,
                        model=args.model, timeout=150)

    problem = SecondPosProblem()
    eo = EoH(llm=llm, problem=problem,
             pop_size=args.pop_size, n_pop=args.n_pop,
             operators=['e1', 'e2', 'm1', 'm2'],
             num_samplers=-1, num_evaluators=-1,
             output_dir=args.out)
    eo.run()
    print("EoH run complete. Best heuristic in", args.out)


if __name__ == "__main__":
    main()
