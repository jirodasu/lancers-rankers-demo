"""QA-104・106 の単体契約テスト（ヘッドレスのシミュレーション。実プレイではない）。
- ランク4：崩しが明けると崩せない反撃の予兆に入り、その間の通常突きは無効。槍が出たら解除。
- ランク3：懐で光槍を封じた次は懐撃ち（jab）になり、予兆の形と当たり判定が一致する。"""
import math
import random
import sys
from pathlib import Path

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rank8_tactics_sim as sim  # noqa: E402

DT = 1 / 60


def battle(rank):
    g = sim.App(auto_run=False, headless=True)
    g.update(sim.controls(command=f"rank{rank}_select"))
    g.update(sim.controls(command="battle"))
    assert g.rank == rank and g.mode == "battle"
    return g


def tap(g):
    dx, dy = g.bx - g.px, g.by - g.py
    d = math.hypot(dx, dy) or 1
    g.update(sim.controls(attack=True, x=dx / d * .2, y=dy / d * .2))
    g.update(sim.controls())


# --- ランク4 ---
g = battle(4)
g.px, g.py = g.bx, g.by + 20
g.state, g.timer = "idle", 2.0
tap(g)
assert g.state == "break", g.state
g.timer = DT / 2
g.update(sim.controls())
assert g.state == "prep" and g.rank4_guard_locked and abs(g.prep_total - .80) < 1e-9, (g.state, g.prep_total)
for _ in range(int(.4 / DT)):
    g.update(sim.controls())
g.lock = 0
bhp, poise = g.bhp, g.poise
tap(g)
assert g.state == "prep" and g.bhp == bhp, "rank 4: strike during the counter tell must be blocked"
for _ in range(int(.6 / DT)):
    g.update(sim.controls())
    if g.state == "attack":
        break
assert g.state == "attack" and not g.rank4_guard_locked, (g.state, g.rank4_guard_locked)
print("PASS rank 4: break -> unbreakable counter tell -> unlocked when the spear fires")

# --- ランク3 ---
g = battle(3)
g.px, g.py = g.bx, g.by + 20
g.state, g.timer = "idle", DT / 2
g.update(sim.controls())
assert g.state == "recover" and g.notice.startswith("INNER ZONE"), (g.state, g.notice)
assert g.rank3_answer
g.state, g.timer = "idle", DT / 2
g.update(sim.controls())
assert g.state == "prep" and g.tech == "jab" and abs(g.prep_total - .70) < 1e-9, (g.state, g.tech)
assert not g.rank3_answer
# 予兆の形（長さ48・半幅13のカプセル）と当たり判定の一致
rng = random.Random(3)
ox, oy = g.new_origin
dx, dy = math.cos(g.new_aim), math.sin(g.new_aim)
px, py = g.px, g.py
mismatch = 0
for _ in range(2000):
    x, y = ox + rng.uniform(-70, 70), oy + rng.uniform(-70, 70)
    g.px, g.py = x, y
    t = max(0, min(1, ((x - ox) * dx + (y - oy) * dy) / 48))
    capsule = math.hypot(x - (ox + dx * 48 * t), y - (oy + dy * 48 * t)) <= 13
    mismatch += capsule != g.new_boss_hit()
g.px, g.py = px, py
assert mismatch == 0, mismatch
print("PASS rank 3: inner-zone seal -> close-range jab, telegraph geometry == hit geometry")
