#!/usr/bin/env node
/**
 * Cross-platform Python launcher for pnpm scripts.
 *
 * The interpreter is named differently per platform: `python3` on Linux, WSL
 * and macOS (where `python` may be absent or Python 2), `python` or the `py`
 * launcher on Windows (where `python3` may be the Microsoft Store stub). Node is
 * already required to run pnpm, so this picks the first working Python 3 and
 * runs the given script with it, propagating the exit code unchanged.
 *
 * Usage: node infrastructure/scripts/run-python.mjs <script.py> [args...]
 */
import { spawnSync } from 'node:child_process';

const candidates =
  process.platform === 'win32'
    ? [['python'], ['py', '-3'], ['python3']]
    : [['python3'], ['python']];

function works([command, ...prefix]) {
  const probe = spawnSync(
    command,
    [...prefix, '-c', 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'],
    {
      stdio: 'ignore',
    },
  );
  return probe.status === 0;
}

const interpreter = candidates.find(works);
if (!interpreter) {
  console.error('No Python 3.10+ interpreter found on PATH (tried python3, python, py -3).');
  process.exit(2);
}

const [command, ...prefix] = interpreter;
const result = spawnSync(command, [...prefix, ...process.argv.slice(2)], { stdio: 'inherit' });
process.exit(result.status ?? 1);
