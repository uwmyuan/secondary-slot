"""临时诊断: 不依赖 torch, 检查 env pkl 中是否存在非整数时刻, 并打印相关栈的全部占用。"""
import pickle, sys, types, os

for name in ('torch', 'torch.nn', 'torch.nn.functional', 'torch.distributions'):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules['torch'].nn = sys.modules['torch.nn']
sys.modules['torch.distributions'].Categorical = object
sys.modules['torch.nn'].Module = object
sys.modules['torch.nn'].functional = sys.modules['torch.nn.functional']

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppo  # noqa

path = sys.argv[1] if len(sys.argv) > 1 else '_dbg_env_zero.pkl'
env = pickle.load(open(path, 'rb'))
print('pkl =', path)

bad = []
for (idx, ph), rec in sorted(env.assignments.items()):
    pos, a, l = rec
    if abs(a - round(a)) > 1e-9 or abs(l - round(l)) > 1e-9:
        bad.append((idx, ph, env.containers[idx].get('type'), pos, a, l))
print('NON-INTEGER assignment times:', len(bad))
for b in bad:
    print('   ', b)

print()
for stk in (('R', 3, 1), ('P', 2, 2)):
    print('--- stack %s occupancy by tier ---' % (stk,))
    for k in sorted({kk for (y, i, j, kk) in env.occupancy if (y, i, j) == stk}):
        print('   k=%d -> %s' % (k, sorted(env.occupancy[(stk[0], stk[1], stk[2], k)])))
    print('   assignments in this stack:')
    for idx, c2 in enumerate(env.containers):
        for ph in (1, 2):
            r = env.assignments.get((idx, ph))
            if r and tuple(r[0][:3]) == stk:
                print('     idx=%-3d type=%-3s m_id=%-4s ph=%d L=%-4s -> %s' % (
                    idx, c2.get('type'), c2.get('m_id'), ph, c2.get('L'), r))
    print()

c = env.containers[66]
print('c66 (M2 m_id=11):', {k: c.get(k) for k in ('type', 'A', 'L', 'm_id', 'initial_pos', 'require_second')})
