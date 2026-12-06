# Architecture

```text
Natural language wish / model output
              |
              v
       Wish DSL (JSON)
              |
              v
  deterministic planner + safety boundary
       |          |          |
       v          v          v
 requirements    BOM     workflows
       |
       v
  future EDA adapter -> schematic / PCB / manufacturing files
```

The language model is not a circuit editor. It proposes a structured Wish DSL. The deterministic planner checks the DSL before any future EDA tool call. This makes component selection, budgets, locked constraints and high-risk actions inspectable.

## Locked constraints

A design can mark board outline, logic voltage, connector locations, mounting holes and power limits as locked. An incremental change must produce a diff and rerun the relevant checks.

## Safety boundary

The starter project only plans low-voltage sensing and signaling. Gas valves, mains switching, door locks and medication dispensing are blocked until a separate safety review and hardware architecture are available.
