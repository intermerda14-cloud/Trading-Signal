# AGENTS.md

## Mission
- App: Signal Trader (Windows, XAUUSD) MVP.
- Goal: prove Plan A (v1) demo execution quality (fill/cost/parity). Not profit proof. Not live money.
- Source of truth for strategy rules: `docs/DOKUMENTASI_STRATEGI_V1_ECN.md`. If code/doc conflict, follow doc and report diff.

## Scope
- In: XAUUSD only, v1 Plan A plugin, MT5 data+demo execution, risk/journal/Telegram/dashboard, parity/causal tests, optional LLM/news/OTA/health.
- Out (MVP): BTCUSD, new strategies, Android, real money, VPS relay, multi-account.

## Safety / credentials
- Never log, print, commit, or expose credentials/tokens/keys. Keep secrets local (`config/telegram.json`, `config/llm.yaml`, `config/mt5_accounts.json` are local/gitignored).
- MT5 default `investor` (read). `trade` mode only demo, gated by flags + explicit confirm.
- Never auto-trade live. LIVE account detected => shadow/signal only.
- App mode default `shadow`.

## Architecture rules
- Backend = logic: MT5 connector, strategy engine, risk, journal, Telegram, LLM, scheduler, event bus.
- Frontend = UI only. No signal/risk logic in frontend.
- Shared contracts versioned (`/api/v1`).
- Strategies are plugins with same interface/output; do not hardcode strategy logic into core routes/UI.
- Event-driven: signals/orders/positions/status/news as events.

## Feature flags
- Every module behind flag (on/off), persisted; no restart.
- Risk manager + kill switch locked ON when auto-execution active.
- `[Rencana]`/preview/manual-plan flags must not auto-order.

## Risk / execution
- Default risk 0.20%/trade. Warn if >0.25%. Never exceed configured hard limits.
- Demo execution gated: confirm=true, balance provided, risk gate pass, dedupe, spread/session/news checks.
- Signal is pending limit order data (direction/zone/entry/SL/TP1/expiry/RR net/spread tier/reason). No 0-100 score, no probability claim.
- Respect news lane mutex: `PRE_NEWS`/`NO_TRADE`/`AFTER_NEWS` block DAILY; max 1 active lane per symbol.

## LLM rules
- LLM optional (`llm_layer` flag). App must work fully without LLM.
- LLM = explainer/summary only. May NOT set/change entry/SL/TP/lot/settings, may NOT trigger execution, may NOT claim certainty/profit.
- Use only safe context (no secrets). If data missing, say missing.
- Config source: Omniroute OpenAI-compatible endpoint (`config/llm.yaml`, local).

## Telegram rules
- Whitelist chat/user IDs; ignore others; rate-limit risky actions.
- Risky commands require confirmation.
- Send concise plain text; no secrets. Alerts must be deduped.

## UI/theme
- Match approved dark dashboard style (mockup reference). Keep layout: top status, sidebar, chart+zones/entry/SL/TP, active signal card, news panel, positions/signals table, feature controls.
- Show real v1 fields only (trend/trigger/RR net/spread tier/expiry). No fake score/probability.

## Data/journal
- Log signals, shadow trades, demo fills, manual notes; reconcile on startup.
- Track fill/slippage/cost/MAE/MFE when available; never invent metrics.

## Code discipline
- Smallest change that solves task. Reuse existing patterns.
- Run focused tests/checks for touched code before claiming done.
- Do not overwrite unrelated user changes.
