# Plan: Strategy Refinement (Relative Entry & Trailing Grid)
Created: 2026-02-15
Status: 🟡 In Progress

## Overview
Implement "Relative Limit Start" (Entry = Current Price - X%) and "Trailing Grid" (Grid moves up with price) to optimize bot performance.

## Tech Stack
- Python (Core Logic)
- Config (JSON)

## Phases

| Phase | Name | Status |
|-------|------|--------|
| 01 | Config & Entry Logic | ⬜ Pending |
| 02 | Trailing Grid Logic | ⬜ Pending |
| 03 | Verification | ⬜ Pending |

## Phase Details

### Phase 01: Config & Entry Logic
- [ ] Update `config.json` schema to support `entry_settings` (mode, price_offset_percent).
- [ ] Refactor `OrderManager.perform_initial_purchase` to check entry condition.
- [ ] Add state management (WAITING_FOR_ENTRY vs ACTIVE).

### Phase 02: Trailing Grid Logic
- [ ] Update `config.json` for `dynamic_grid` mode (`trailing_up`).
- [ ] Modify `GridTradingStrategy.check_out_of_range` to handle trailing logic.
- [ ] Implement `GridManager.trail_up` to shift grids without full reset (if possible) or smart reset.

### Phase 03: Verification
- [ ] Dry run with `verify_fix.py`.
- [ ] Live test (User verification).

## Quick Commands
- Start Phase 1: `/code phase-01`
- Check progress: `/next`
