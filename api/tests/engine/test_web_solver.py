"""The website's solver, which works out offline games, against the engine."""

import itertools
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine import generate_graded
from engine.solver import solve

WEB = Path(__file__).parents[3] / "web/src/offline/solver.ts"
PER_DIFFICULTY = 25

SCRIPT = """
import { readFileSync } from 'node:fs'
const { solve } = await import(process.argv[1])
const puzzles = JSON.parse(readFileSync(0, 'utf8'))
let slowest = 0
const solutions = puzzles.map((puzzle) => {
  const start = performance.now()
  const solution = solve(puzzle)
  slowest = Math.max(slowest, performance.now() - start)
  return solution
})
console.log(JSON.stringify({ solutions, slowest }))
"""


def graded(difficulty):
    made = (generate_graded(seed, difficulty) for seed in itertools.count(2026))
    return itertools.islice(filter(None, made), PER_DIFFICULTY)


def test_the_browser_solves_like_the_engine():
    node = shutil.which("node")
    able = "process.exit(process.features.typescript ? 0 : 1)"
    if not node or subprocess.run([node, "-e", able]).returncode != 0:
        pytest.skip("needs a Node that runs TypeScript")
    puzzles = [
        puzzle.clues
        for difficulty in ("easy", "medium", "hard", "expert")
        for puzzle in graded(difficulty)
    ]
    done = subprocess.run(
        [node, "--input-type=module", "-e", SCRIPT, "--", WEB.as_uri()],
        input=json.dumps(puzzles),
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    answer = json.loads(done.stdout)
    assert answer["solutions"] == [solve(puzzle) for puzzle in puzzles]
    # Milliseconds here, so no trouble for a phone many times slower.
    assert answer["slowest"] < 100
