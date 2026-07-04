# Model Optimization Plan

## Positioning
- A local model is not the whole product.
- OpenDoor improves first through better sources, learning objects, learner memory, prompt routing, retrieval, and evaluation.
- Do not claim training is done.
- Do not claim model quality improved unless eval results prove it.

## Optimize Retrieval First
- Prefer source-backed chunks over generic context.
- Trim irrelevant context before generation.
- Keep retrieved chunk budgets explicit.
- Show when no source chunks were used.
- Rank sources by trust and freshness.

## Optimize Structured Learning Objects
- Store learning content as typed objects instead of loose text.
- Include prerequisites, aliases, misconceptions, learning questions, practice tasks, source notes, and safety level.
- Do not dump thousands of random entries.

## Optimize Prompt Routing
- Route known answers, unknown answers, and unclear input differently.
- Avoid repeated topic output.
- Prefer quick-answer confidence routing before long lesson generation.

## Optimize Context Window Usage
- Estimate context budget before sending retrieved text.
- Trim chunks by relevance and source quality.
- Keep learner memory concise.

## Quantization And Local Runtime
- Use quantization where relevant for local inference speed or memory.
- Measure latency and output quality before treating quantization as an improvement.

## Fine-Tuning Later
- Use LoRA or QLoRA later when evaluation data proves the need.
- Use Qwen Coder, Llama, or Phi class models for small local experiments.
- Do not train on malware deployment, credential theft, stealth, persistence, or evasion.
- Authorized cyber data may include secure code review, log analysis, detection engineering, hardening checklists, incident response Q&A, CTF or lab explanations, and sanitized reports.

## Evaluation Before Claims
- Add evaluation prompts before claiming improvement.
- Store eval results under runtime/model_eval/.
- Keep runtime eval files out of git.
- Track hallucination, source use, repeated topic output, routing confidence, and refusal behavior.

## Overnight Learning Guardrails
- No uncontrolled browsing.
- No unbounded loops.
- Use source allowlists, max documents, max runtime, and loop guards.
- Stage candidates for review.
- Do not publish automatically.
- Do not train directly without review.
