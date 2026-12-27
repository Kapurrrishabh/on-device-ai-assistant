#!/bin/sh
# Runs the 16 development questions (never the test questions) on every candidate model, one after the other.
cd "$(dirname "$0")/.." || exit 1
for model in granite4:micro llama3.2:3b phi4-mini:3.8b qwen3.5:2b-q4_K_M; do
  name=$(echo "$model" | tr ':.-' '___')
  .venv/bin/python -m evaluation.run --set dev --name "$name" --model "$model" --out evaluation/model_selection
  ollama stop "$model" 2>/dev/null
done
