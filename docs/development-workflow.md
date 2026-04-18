# Development Workflow

This document exists to keep bb-sim stable across Windows and WSL during the renovation pass.

## Intended Local Workflow

bb-sim can be worked on from either:
- Windows PowerShell / Command Prompt
- WSL / bash

But you must treat frontend dependencies as environment-specific.

## Frontend Rule

Do not reuse the same `frontend/node_modules` install across Windows and WSL.

Why:
- the frontend toolchain uses native optional dependencies
- those dependencies can install differently per OS/runtime
- reusing a Windows install from WSL can break `npm run build`

If you switch environments:
1. delete `frontend/node_modules`
2. run `npm install` again in the environment you are actually using

## Backend Rule

Backend dependencies are simpler, but still easier to reason about if each environment uses its own virtual environment.

Recommended:
- Windows: `venv/`
- WSL: `.venv/`

## Renovation Baseline

During this cleanup pass, the verified baseline was:
- backend tests passing locally
- frontend build/lint expected to run after reinstalling frontend dependencies in the active environment
- README updated to reflect current routes, scope, and file names

## Practical Advice

Pick one environment for a given work session and stay there.

That means:
- do not bounce back and forth between Windows npm and WSL npm on the same install
- do not assume a dirty working tree proves the app is broken
- rerun validation after reinstalling dependencies when switching environments
