# v35 D14 C23栈互斥修复函数
def _fix_c23_stack_exclusion(sol, data, alns, C, v):
    """修复C23栈互斥违反：同栈同时刻多个dep/arr操作冲突
    策略1: 给冲突容器之一分配second缩短dep（最优先）
    策略2: 移动first_position到其他栈"""
    for c23_round in range(20):
        c23_fixed = False
        stack_time_map = {}
        for c, fp in sol.first_position.items():
            if not isinstance(fp, tuple): continue
            stk = (fp[0], fp[1])
            if stk not in stack_time_map: stack_time_map[stk] = []
            stack_time_map[stk].append((c, fp, 'arrive', round(sol.arrival_time.get(c, 0))))
            stack_time_map[stk].append((c, fp, 'depart', round(sol.departure_time.get(c, 0))))
        for c, sp in sol.second_position.items():
            if not isinstance(sp, tuple): continue
            stk = (sp[0], sp[1])
            if stk not in stack_time_map: stack_time_map[stk] = []
            stack_time_map[stk].append((c, sp, '2nd_arrive', round(sol.second_arrival_time.get(c, 0))))
            stack_time_map[stk].append((c, sp, '2nd_depart', round(sol.second_departure_time.get(c, 0))))

        for stk, events in stack_time_map.items():
            if c23_fixed: break
            events.sort(key=lambda x: x[3])
            for i in range(len(events)):
                for j in range(i+1, len(events)):
                    if c23_fixed: break
                    c1, inst, oinst, t1 = events[i]
                    c2, cal, ocal, t2 = events[j]
                    if t1 != t2: break
                    if c1 == c2: continue
                    if oinst == 'arrive' and ocal == 'arrive': continue
                    # 策略1: dep-shorten
                    for cc in (c1, c2):
                        if c23_fixed: break
                        ctype = cc[0]
                        fp_cc = sol.first_position.get(cc)
                        if not isinstance(fp_cc, tuple): continue
                        if cc in sol.second_position: continue
                        if ctype in ('N1', 'M1') and fp_cc[0] > 4: continue
                        if ctype in ('N2', 'M2') and fp_cc[0] <= 4 and fp_cc[1] <= 2: continue
                        oid = sol.container_type_map.get(cc, {}).get('original_id', cc[1])
                        if ctype in ('N1', 'M1'):
                            L_val = float(data.get('Limp_n' if ctype=='N1' else 'Limp_m', {}).get(oid, 0))
                        else:
                            L_val = float(data.get('Lexp_n' if ctype=='N2' else 'Lexp_m', {}).get(oid, 0))
                        max_possible_dep = float(int(L_val) - 4)
                        if max_possible_dep < t1 - 1:
                            needed_dep = max_possible_dep
                        else:
                            needed_dep = float(t1 - 1)
                        if needed_dep <= sol.arrival_time.get(cc, 0): continue
                        sarr = needed_dep + 1
                        sdep = float(int(L_val) - 2)
                        if sdep < sarr + 1: continue
                        if ctype in ('N1', 'M1') and fp_cc[0] <= 4:
                            sp_yard = list(range(5, 9)); sp_js = list(range(1, 5))
                        elif ctype in ('N2', 'M2') and fp_cc[0] > 4:
                            sp_yard = list(range(1, 5)); sp_js = list(range(1, 5))
                        elif ctype == 'N2':
                            sp_yard = list(range(5, 9)); sp_js = list(range(1, 5))
                        elif ctype == 'N1':
                            sp_yard = list(range(5, 9)); sp_js = list(range(1, 5))
                        else: continue
                        best_sp = None; best_score = float('inf')
                        for syi in sp_yard:
                            for ssj in sp_js:
                                for ssk in range(1, 4):
                                    sp_pos = (syi, ssj, ssk)
                                    if sp_pos == fp_cc: continue
                                    ok = True
                                    for c2t, calt in sol.first_position.items():
                                        if c2t == cc or not isinstance(calt, tuple): continue
                                        if calt == sp_pos:
                                            a2t,d2t = sol.arrival_time.get(c2t,0), sol.departure_time.get(c2t,0)
                                            if sarr < d2t+0.01 and sdep > a2t-0.01: ok=False; break
                                            if abs(sdep-a2t)<0.01 or abs(d2t-sarr)<0.01: ok=False; break
                                    if not ok: continue
                                    for c2t, calt in sol.second_position.items():
                                        if c2t == cc or not isinstance(calt, tuple): continue
                                        if calt == sp_pos:
                                            a2t,d2t = sol.second_arrival_time.get(c2t,0), sol.second_departure_time.get(c2t,0)
                                            if sarr < d2t+0.01 and sdep > a2t-0.01: ok=False; break
                                            if abs(sdep-a2t)<0.01 or abs(d2t-sarr)<0.01: ok=False; break
                                    if not ok: continue
                                    if ssk >= 2:
                                        lp = (syi, ssj, ssk-1)
                                        lc = False
                                        for c2t, calt in sol.first_position.items():
                                            if calt == lp:
                                                a2t,d2t = sol.arrival_time.get(c2t,0), sol.departure_time.get(c2t,0)
                                                if a2t <= sarr+0.01 and d2t >= sdep-0.01: lc=True; break
                                        if not lc:
                                            for c2t, calt in sol.second_position.items():
                                                if isinstance(calt,tuple) and calt==lp:
                                                    a2t,d2t = sol.second_arrival_time.get(c2t,0), sol.second_departure_time.get(c2t,0)
                                                    if a2t<=sarr+0.01 and d2t>=sdep-0.01: lc=True; break
                                        if not lc: continue
                                    try: s = alns._get_distance(fp_cc, sp_pos) + alns._get_distance(sp_pos, 'train' if ctype in ('N1','M1') else 'ship')
                                    except: s = 100
                                    if s < best_score: best_score = s; best_sp = sp_pos
                        if best_sp is not None:
                            print(f"  [D14-C23-dep-shorten] {cc} second={best_sp} dep={sol.departure_time.get(cc,0)}->{needed_dep} (C23 at stack {stk} t={t1})")
                            sol.departure_time[cc] = needed_dep
                            sol.second_position[cc] = best_sp
                            sol.second_arrival_time[cc] = sarr
                            sol.second_departure_time[cc] = sdep
                            c23_fixed = True; break
                    if c23_fixed: continue
                    # 策略2: 移动first_position
                    for cc in (c1, c2):
                        if c23_fixed: break
                        ctype = cc[0]
                        fp_cc = sol.first_position.get(cc)
                        if not isinstance(fp_cc, tuple): continue
                        if ctype in ('M1', 'M2'): continue
                        cc_arr = sol.arrival_time.get(cc, 0)
                        cc_dep = sol.departure_time.get(cc, 0)
                        yard_range = list(range(1, 5)) if fp_cc[0] <= 4 else list(range(5, 9))
                        best_move = None; best_score = float('inf')
                        for new_yi in yard_range:
                            max_sj = 5 if new_yi <= 4 else 3
                            for new_sj in range(1, max_sj):
                                if (new_yi, new_sj) == (fp_cc[0], fp_cc[1]): continue
                                for new_sk in range(1, 4):
                                    new_pos = (new_yi, new_sj, new_sk)
                                    if new_sk >= 2:
                                        lp = (new_yi, new_sj, new_sk-1)
                                        lc = False
                                        for c2t, calt in sol.first_position.items():
                                            if calt == lp:
                                                a2t,d2t = sol.arrival_time.get(c2t,0), sol.departure_time.get(c2t,0)
                                                if a2t <= cc_arr+0.01 and d2t >= cc_dep-0.01: lc=True; break
                                        if not lc:
                                            for c2t, calt in sol.second_position.items():
                                                if isinstance(calt,tuple) and calt==lp:
                                                    a2t,d2t = sol.second_arrival_time.get(c2t,0), sol.second_departure_time.get(c2t,0)
                                                    if a2t<=cc_arr+0.01 and d2t>=cc_dep-0.01: lc=True; break
                                        if not lc: continue
                                    ok = True
                                    for c2t, calt in sol.first_position.items():
                                        if c2t == cc or not isinstance(calt, tuple): continue
                                        if calt == new_pos:
                                            a2t,d2t = sol.arrival_time.get(c2t,0), sol.departure_time.get(c2t,0)
                                            if cc_arr < d2t+0.01 and cc_dep > a2t-0.01: ok=False; break
                                            if abs(cc_dep-a2t)<0.01 or abs(d2t-cc_arr)<0.01: ok=False; break
                                    if not ok: continue
                                    for c2t, calt in sol.second_position.items():
                                        if c2t == cc or not isinstance(calt, tuple): continue
                                        if calt == new_pos:
                                            a2t,d2t = sol.second_arrival_time.get(c2t,0), sol.second_departure_time.get(c2t,0)
                                            if cc_arr < d2t+0.01 and cc_dep > a2t-0.01: ok=False; break
                                            if abs(cc_dep-a2t)<0.01 or abs(d2t-cc_arr)<0.01: ok=False; break
                                    if not ok: continue
                                    try:
                                        s = alns._get_distance(('ship' if ctype in ('N1','M1') else 'train'), new_pos) + alns._get_distance(new_pos, 'train' if ctype in ('N1','M1') else 'ship')
                                    except: s = 100
                                    if s < best_score: best_score = s; best_move = new_pos
                        if best_move is not None:
                            print(f"  [D14-C23-move] {cc} {fp_cc}->{best_move}")
                            sol.first_position[cc] = best_move
                            c23_fixed = True; break
        if not c23_fixed: break
