# Skill Orchestrator

A platform-agnostic skill orchestrator that chains skills together as an interactive workflow.
Works in Hermes Agent, Cursor, GitHub Copilot, and Databricks.

## What It Does

- Asks the user one question at a time
- Detects available skills in the current environment
- Shows top 3 matching skills for any user direction
- Chains skills together as a continuous workflow
- Saves state automatically after each skill
- Supports resume across sessions and IDEs
- Recommends relevant outputs from previous skills as inputs to the next

## Installation

```bash
# Install via npm (copies to all detected IDE directories)
npx -p git+https://your-repo/skill-orchestrator.git skill-orchestrator

# Or install manually
git clone https://your-repo/skill-orchestrator.git
cd skill-orchestrator
node bin/install.mjs
```

## Usage

### Hermes Agent
```
/skill skill-orchestrator
```

### Cursor / GitHub Copilot
```
@skill-orchestrator
```

### CLI (Interactive)
```bash
python orchestrator/cli.py --workspace /path/to/your/project
```

### CLI (JSON Mode — Language Agnostic)
```bash
# Start a workflow
echo '{"project_name":"my-project","action":"start","workspace":".","payload":{"user_goal":"Build a data pipeline"}}' > input.json
python orchestrator/cli.py --input input.json --output output.json

# Search for skills
echo '{"project_name":"my-project","action":"search_skills","workspace":".","payload":{"direction":"analyze data"}}' > input.json
python orchestrator/cli.py --input input.json --output output.json

# Get current state
echo '{"project_name":"my-project","action":"get_state","workspace":".","payload":{}}' > input.json
python orchestrator/cli.py --input input.json --output output.json
```

## Workflow State

State is saved automatically to:
```
{workspace}/.orchestrator/{project-name}/state.json
```

Resume a workflow by starting the orchestrator and entering the same project name.

## Directory Structure

```
skill-orchestrator/
├── package.json              # npm package metadata
├── bin/install.mjs           # npm installer
├── SKILL.md                  # Main orchestrator skill (wrapper)
├── orchestrator/
│   ├── core.py               # Main orchestrator loop
│   ├── skill_detector.py     # Auto-detect skills by environment
│   ├── state_manager.py      # Save/load workflow state
│   ├── skill_executor.py     # Execute individual skills
│   ├── input_resolver.py     # Resolve skill inputs
│   ├── output_matcher.py     # Match outputs to inputs (LLM-based)
│   └── cli.py                # CLI entry point
├── schemas/
│   ├── skill.schema.json     # SKILL.md metadata schema
│   └── workflow.schema.json  # Workflow state schema
├── templates/
│   ├── workflow-state.json   # Empty workflow state template
│   └── skill-registry.json  # Empty skill registry template
├── examples/
│   └── workflow-data-pipeline.json
└── tests/
    ├── test_skill_detector.py
    ├── test_state_manager.py
    └── test_input_resolver.py
```

## Requirements

```bash
pip install pyyaml openai
```

## Running Tests

```bash
pip install pytest
pytest tests/ -q
```

## How Skill Discovery Works

1. Detects environment (Hermes, Cursor, Databricks, etc.)
2. Scans for SKILL.md files in environment-specific directories
3. Parses YAML frontmatter (name, description, tags, triggers)
4. Caches registry with 1-hour TTL
5. Matches user query against name, description, tags, triggers
6. Returns top 3 by relevance score

## License

MIT
