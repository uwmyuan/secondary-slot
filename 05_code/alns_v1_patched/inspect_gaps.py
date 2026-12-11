"""Inspect the post-cascade solution to diagnose why C24 gaps resist repair."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import (_detect_stacking_violations, _is_position_safe, _safe_place_first,
                 _try_swap_for_c24, _resolve_one_c24, ConstraintChecker, _recalculate_all_times)

with open('sol_before_repair.pkl', 'rb') as f:
    import pickle as _pk
    sol, data, alns = _pk.load(f)

C, v = 0.0, 1.0
_recalculate_all_times(sol, data, alns, C, v)

gaps = _detect_stacking_violations(sol, C)
print(f"num gaps = {len(gaps)}")
for upper_pos, upper_c in gaps:
    k = upper_pos[2]
    lower_pos = (upper_pos[0], upper_pos[1], k - 1)
    up_arr = sol.arrival_time.get(upper_c, 0)
    up_dep = sol.departure_time.get(upper_c, 100)
    # lower occupant?
    low_fp = [c for c, p in sol.first_position.items() if isinstance(p, tuple) and p == lower_pos]
    low_sp = [c for c, p in sol.second_position.items() if isinstance(p, tuple) and p == lower_pos]
    print("=" * 60)
    print(f"GAP upper={upper_c}@{upper_pos} win=[{up_arr:.0f},{up_dep:.0f})")
    print(f"  lower={lower_pos} first_occ={low_fp} second_occ={low_sp}")
    for c in low_fp:
        print(f"    lower first {c}: arr={sol.arrival_time.get(c,0):.0f} dep={sol.departure_time.get(c,0):.0f} locked={sol.container_type_map.get(c,{}).get('locked_first',False)}")
    for c in low_sp:
        print(f"    lower second {c}: sarr={sol.second_arrival_time.get(c,0):.0f} sdep={sol.second_departure_time.get(c,0):.0f}")
    # A: downgrade
    safeA, rA = _is_position_safe(sol, upper_c, lower_pos, data)
    print(f"  A downgrade->{lower_pos}: safe={safeA} reason={rA}")
    # B: fill lower with covering container
    fill_ok = False
    for c, fp in sol.first_position.items():
        if not isinstance(fp, tuple) or fp == lower_pos:
            continue
        if c[0] in ('M1','M2') and sol.container_type_map.get(c,{}).get('locked_first', False):
            continue
        a = sol.arrival_time.get(c,0); d = sol.departure_time.get(c,100)
        if (a+1) <= (up_arr+1) and (d+1) >= (up_dep+1):
            sf, rs = _is_position_safe(sol, c, lower_pos, data)
            if sf:
                fill_ok = True
                print(f"    B fill candidate {c}@{fp} safe at lower ok")
                break
    print(f"  B fill possible={fill_ok}")
    # C: any safe relocation
    safe_cnt = 0
    for yi in range(1,9):
        yjr = range(1,5) if yi<=4 else range(1,3)
        for yj in yjr:
            for yk in alns._get_ks(yi):
                pp=(yi,yj,yk)
                if pp==upper_pos: continue
                if _safe_place_first(sol, upper_c, pp, data, alns, C, v):
                    safe_cnt+=1
    print(f"  C safe_reloc_count={safe_cnt}")
    # D: swap
    swap_ok = _try_swap_for_c24(sol, data, alns, C, v, upper_pos, upper_c)
    print(f"  D swap ok={swap_ok}")
