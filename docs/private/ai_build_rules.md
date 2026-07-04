# OpenDoor AI Build Rules

These rules exist to prevent OpenDoor from becoming generic AI slop.

## 1. Problem first, technology second

Do not add a database, animation, model, agent, or frontend framework unless it solves a named product problem.

Bad:
- "Let's move to React because it sounds better."

Good:
- "We need React because users validated the branch UI and Streamlit cannot support the interaction."

## 2. No fake confidence

OpenDoor must never pretend it knows.

Known:
- Answer directly.

Unknown:
- Admit missing content and offer next actions.

Unclear:
- Ask clarification.

## 3. No generic AI copy

Avoid:
- unlock your potential
- seamless experience
- cutting-edge
- revolutionary
- digital landscape
- empower learners
- robust solution

Use:
- specific product language
- concrete learning behavior
- direct next steps

## 4. No AI-slop UI

Avoid:
- pointless purple gradients
- generic three-card SaaS layouts
- glowing buttons that do nothing
- random hover effects
- decorative motion that adds no clarity

Use:
- OpenDoor identity
- door/tree/realm metaphor
- readable sections
- lightweight routing
- clear next action

## 5. Lightweight first load

The Home page should not load every heavy component.

Render:
- shell
- active branch
- selected view

Do not render:
- all profiles
- all achievements
- all source chunks
- all lesson components
- all chat history

## 6. Every feature needs a test

Each push needs:
- test prompt
- expected output
- failure condition

## 7. Structured learning data only

Do not dump thousands of random text entries.

Each learning object needs:
- id
- domain
- category
- topic
- type
- aliases
- source notes
- safety level
- next step

## 8. Maintenance matters

Every feature should be:
- modular
- logged when useful
- easy to disable
- easy to replace later
