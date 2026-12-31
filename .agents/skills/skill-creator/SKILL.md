---
name: skill-creator
description: "Guided workflow for adding a new skill to the library with schema validation and overlap detection."
license: MIT
compatibility: opencode
when_to_use:
  - "adding a new skill to the library"
  - "creating a reusable prompt/agent for a recurring task"
when_not_to_use:
  - "editing an existing skill"
  - "writing a one-off prompt that will not be reused"
inputs:
  skill_name:
    type: string
    description: "Kebab-case name matching directory (e.g. 'my-new-skill')"
  description:
    type: string
    description: "One sentence ≤160 chars, no period at end"
  when_to_use_phrases:
    type: array
    items:
      type: string
    description: "≥1 trigger phrases from user intent"
  when_not_to_use_phrases:
    type: array
    items:
      type: string
    description: "≥1 exclusion phrases"
  inputs_schema:
    type: object
    additionalProperties:
      type: object
      properties:
        type:
          type: string
        description:
          type: string
    description: "Typed input schema (not free text)"
  outputs_schema:
    type: object
    additionalProperties:
      type: object
      properties:
        type:
          type: string
        description:
          type: string
    description: "Typed output schema"
  escalation:
    type: string
    description: "Behavior on invalid/ambiguous input (e.g. 'refuse and ask user to clarify')"
outputs:
  generated_skill_path:
    type: string
    description: "Path to generated SKILL.md"
  lint_result:
    type: object
    description: "PASS/WARN/FAIL from local lint check"
escalation: "If overlap > 60% with existing skill, refuse and ask user to extend existing skill or file router ambiguity rule."
---

# Skill: Skill Creator

> **Load trigger:** `"load skill-creator skill"` > **Token cost:** Low

## Purpose

Guide the user through creating a new skill that passes schema validation on first try.

## Process

1. **Collect the frontmatter fields** listed under `inputs`. Take what the request already says and ask only for what is missing, in one message.
2. **Check overlap** — Compute Jaccard similarity between new `when_to_use` phrases and all existing skills' `when_to_use`. If any overlap > 60%, **refuse** and say: "Overlaps >60% with <skill-name>. Extend that skill or file a router ambiguity rule instead."
3. **Generate SKILL.md** — Render `.agents/skills/_template/SKILL.template.md` with collected answers.
4. **Run lint locally** — Execute `python .agents/skills/_lint/check.py`. If FAIL, show errors and offer to fix. If PASS, commit the new skill.

## Escalation

If the new skill's `when_to_use` phrases overlap an existing skill's by > 60%, refuse and ask the user to either extend the existing skill or file a router ambiguity rule.
