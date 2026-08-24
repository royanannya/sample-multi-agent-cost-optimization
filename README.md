# Horcrux Hunt: Agent Wars

A playable build of the **Horcrux Hunt** game from my
*AI Cost and Memory Optimization [Tokenomics]* talk and blog post
["My Multi-Agent AI Cost $1,847 in One Weekend"](https://dev.to/royanannya/my-multi-agent-ai-cost-1847-in-one-weekend-heres-the-fix-that-cut-it-82-3mi4) and ["Your Agent Doesn't Have a Reasoning Problem, It Has a Memory Problem"]([https://dev.to/royanannya/my-multi-agent-ai-cost-1847-in-one-weekend-heres-the-fix-that-cut-it-82-3mi4](https://dev.to/royanannya/your-agent-doesnt-have-a-reasoning-problem-it-has-a-memory-problem-49me)) .

Harry (hunting Horcruxes) and Voldemort (protecting them) are two real
Amazon Bedrock agents, built with the **Strands SDK**, playing across 15
locations for 7 Horcruxes. Play it once in **naive mode** and watch the
token/cost numbers, then flip on the optimization patterns from the talk
one at a time and watch real Bedrock usage drop.

Every number in the UI comes from a real `usage` block returned by Bedrock
-- nothing is estimated or hardcoded after the game starts.

## Architecture

```
Streamlit UI  →  orchestrator.run_game()  →  Strands Agent  →  Amazon Bedrock
                        │                                         (Claude Sonnet/Haiku,
                        ├─→ DynamoDB (game state, scratchpad,       Amazon Nova Lite)
                        │              per-call token metrics,
                        │              run summaries for the
                        │              dashboard)
                        │
                        └─→ same code path also runs inside
                            AWS Lambda (infra/template.yaml)
                            for a fully serverless deployment
```

* **Bedrock** -- Claude Sonnet 4.5 (naive baseline + strategic decisions),
  Claude Haiku 4.5 (tactical decisions), Amazon Nova Lite (intent
  classification), via cross-region inference profiles.
* **Strands SDK** -- `Agent` + `@tool` for Harry's and Voldemort's actions
  (`search`, `attack`, `use_ally`, `investigate`, `fortify`, `retreat` /
  `relocate`, `plant_decoy`, `corrupt_belief`, `reinforce`, `wait`).
* **DynamoDB** -- `horcrux_game_state`, `horcrux_token_metrics`,
  `horcrux_runs` (pay-per-request, no idle cost).
* **Lambda** -- `horcrux.lambda_handler.handler`, deployable via the SAM
  template in `infra/`. The Streamlit app runs the same orchestrator
  in-process by default so you can iterate without deploying anything.
* **Streamlit** -- game console + live dashboards.

## The optimization patterns

| Toggle | Source |
|---|---|
| Tiered Model Routing | Slide Pattern 1 / blog Fix 3 |
| Constraint Pruning | Blog Fix 1 -- "Bound the Problem" |
| Selective Context Passing | Slide Pattern 2 |
| Bayesian Belief Map + Shared Scratchpad | Blog Fix 2 + Slide Pattern 3 |
| Heuristic Decision Trees | Blog Fix 3 -- "Skip the LLM Call" |
| Token-Aware Prompting | Slide Pattern 4 |
| Bedrock Prompt Caching | Slide Pattern 5 |
| Kill Switches & Guardrails | Slide Pattern 6 |
| Semantic Compression | Slide's advanced pattern |
| Dynamic Tool Injection | Slide's advanced pattern |

## Quick start

```bash
make setup      # creates a venv, installs requirements.txt
make tables     # creates the 3 DynamoDB tables (idempotent, pay-per-request)
make run        # streamlit run app/streamlit_app.py
```

Then open `http://localhost:8501`.

### Requirements

* AWS credentials configured (`aws configure` / env vars / SSO) with
  permission to call Bedrock and DynamoDB.
* Bedrock model access enabled for Anthropic Claude and Amazon Nova models
  in your region (`aws bedrock list-inference-profiles --region <region>`
  to confirm which profile IDs are active in your account -- update
  `src/horcrux/config.py` or `.env` if yours differ from the defaults).
* Python 3.11+.

### Cost note

Every "Run" button in the app makes real Bedrock calls. A short (3-8 turn)
naive game typically costs a few cents; optimized games cost a fraction of
that. The UI shows a rough pre-run estimate and requires you to
acknowledge real spend before running. `PRICING_PER_1K` in
`src/horcrux/config.py` holds the published on-demand rates used to turn
real token counts into dollar figures -- verify against
[aws.amazon.com/bedrock/pricing](https://aws.amazon.com/bedrock/pricing)
if you're budgeting seriously.

## Deploying the Lambda + DynamoDB stack (optional)

The Streamlit app works entirely in-process against your AWS account by
default. If you want the "real" serverless architecture (Streamlit →
Lambda → Bedrock/DynamoDB) instead:

```bash
make deploy   # runs infra/deploy.sh, requires AWS SAM CLI
```

This provisions a Lambda function, an IAM execution role, and (if you
haven't already run `make tables`) the DynamoDB tables -- real, billable
AWS resources. Review `infra/template.yaml` before running it.

## Tests

```bash
make test
```

Covers the pure-logic modules (belief map, constraint pruning, heuristics,
guardrails, pricing math) -- no AWS calls, runs offline.

## Project layout

```
src/horcrux/
  config.py         model IDs, pricing table, game constants, PatternFlags
  game_state.py      DynamoDB-backed game state (Pattern 3: shared scratchpad)
  belief.py           Bayesian belief map (blog Fix 2)
  constraints.py      valid-action pruning (blog Fix 1)
  heuristics.py        Voldemort's rule-based decision tree (blog Fix 3)
  compression.py       sliding window + progressive summarization
  guardrails.py         kill switches / loop detection (Pattern 6)
  model_router.py        tiered model routing (Pattern 1)
  prompts.py               naive vs. token-aware system prompts (Pattern 4)
  tools.py                  Strands @tool functions for both agents
  metrics_store.py           real per-call token metrics -> DynamoDB
  pricing.py                   token counts -> USD
  orchestrator.py               wires it all together, makes the real Bedrock calls
  lambda_handler.py              AWS Lambda entry point
app/
  streamlit_app.py    the UI
  ui_helpers.py         chart builders
infra/
  template.yaml       SAM template (Lambda + DynamoDB + IAM)
  deploy.sh             deploy script
scripts/
  create_tables.py    idempotent table creation
tests/                pure-logic unit tests
```
