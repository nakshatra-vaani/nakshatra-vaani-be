"""Comprehensive speedup estimate for soulmate pipeline optimizations."""

before = {
    'hours': 24, 'geos': 6, 'sim_budget': 30000, 'refine_budget': 30000,
    'nadi_reject': 0.0, 'per_eval_ms': 3.5,
    'exploration_dates': 200, 'exploration_hours': 6,
}
after = {
    'hours': 8, 'geos': 3, 'sim_budget': 12000, 'refine_budget': 12000,
    'nadi_reject': 0.224, 'per_eval_ms': 3.3,
    'exploration_dates': 200, 'exploration_hours': 6,
}

# Before
b_evals_per_win = 5 * before['hours'] * before['geos']
b_exploration = before['exploration_dates'] * before['exploration_hours'] * before['geos']
b_sim = min(40 * b_evals_per_win, before['sim_budget'])
b_refine = before['refine_budget']
b_total_evals = b_exploration + b_sim + b_refine
b_total_time = b_total_evals * before['per_eval_ms'] / 1000

# After
a_evals_per_win = 5 * after['hours'] * after['geos']
a_exploration = after['exploration_dates'] * after['exploration_hours'] * after['geos']
a_sim = min(40 * a_evals_per_win, after['sim_budget'])
a_refine = after['refine_budget']
a_total_evals = a_exploration + a_sim + a_refine
nadi_factor = 1.0 - after['nadi_reject']
a_effective_evals = a_total_evals * nadi_factor
a_total_time = a_effective_evals * after['per_eval_ms'] / 1000

print('=' * 50)
print('BEFORE optimization:')
print(f'  Evals/window:    {b_evals_per_win}')
print(f'  Exploration:     {b_exploration} evals')
print(f'  Simulation:      {b_sim} evals')
print(f'  Refinement:      {b_refine} evals')
print(f'  TOTAL evals:     {b_total_evals}')
print(f'  TOTAL time:      {b_total_time:.0f}s ({b_total_time/60:.1f} min)')

print()
print('AFTER optimization:')
print(f'  Evals/window:    {a_evals_per_win}')
print(f'  Exploration:     {a_exploration} evals')
print(f'  Simulation:      {a_sim} evals')
print(f'  Refinement:      {a_refine} evals')
print(f'  TOTAL evals:     {a_total_evals}')
nadi_pct = after['nadi_reject'] * 100
print(f'  After Nadi reject ({nadi_pct:.0f}%): {a_effective_evals:.0f} effective')
print(f'  TOTAL time:      {a_total_time:.0f}s ({a_total_time/60:.1f} min)')
print()
print(f'  SPEEDUP:         {b_total_time/a_total_time:.1f}x')
print(f'  Time saved:      {b_total_time - a_total_time:.0f}s')
