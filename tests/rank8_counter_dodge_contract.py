"""KI-06: ランク8「盾の反撃突き」が回避ボタンで必ず避けられることの契約テスト（ヘッドレスのシミュレーション）。
盾に一度弾かれた後、硬直が解けてから 0〜0.30 秒遅れて回避を押しても被弾しないこと（ST22以上）を、3武器で確認する。"""
import math
import sys
from pathlib import Path

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rank8_tactics_sim as sim  # noqa: E402

DT = 1 / 60
checked = 0
for weapon in (0, 1, 2):
    for delay in (0.0, 0.10, 0.20, 0.30):
        g = sim.App(auto_run=False, headless=True)
        for c in ("rank8_select", "select"):
            g.update(sim.controls(command=c, weapon=weapon))
        g.update(sim.controls(command="battle", weapon=weapon))
        # 盾の前まで寄せて、idle中に通常突きを1回当てる
        g.px, g.py = g.bx, g.by + 24
        g.state, g.timer = "idle", 2.0
        g.update(sim.controls(attack=True, x=0, y=-1))
        g.update(sim.controls(attack=False))
        assert g.rank8_counter_attack and g.state == "prep", (weapon, g.state, g.feedback)
        g.stamina = 100  # 回避ボタンの条件（ST22以上）をそろえる
        hp, waited, pressed = g.hp, 0.0, False
        for _ in range(240):
            c = sim.controls()
            if not g.lock:
                waited += DT
            if not pressed and not g.lock and waited >= delay:
                ax, ay = math.cos(g.rank8_aim), math.sin(g.rank8_aim)
                c.update(dodge=True, x=-ay, y=ax)
                pressed = True
            g.update(c)
            if not g.rank8_counter_attack:
                break
        assert pressed, (weapon, delay)
        assert g.hp == hp, f"weapon {weapon}: counter hit after dodging {delay:.2f}s after lock"
        checked += 1
print(f"PASS rank 8 shield counter is dodgeable ({checked} cases: 3 weapons x dodge 0-0.30s after lock)")
