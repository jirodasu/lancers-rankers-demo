"""QA-102a / QA-109: ランク8（盾槍のアテリア）の戦法比較ヘッドレス計測。

本編 src/*.txt を本番と同じ順で結合し、ブラウザUI部分を除いた Pyxel ゲーム本体を
描画・音をスタブにした pyxel 上で動かす。入力はブラウザ入力ブリッジと同じ形式
（x/y/attack/dodge/heal）を毎フレーム App.update() に渡す。

これは **シミュレーション** であり実プレイではない：
- ボットはボスの内部状態（state・timer・tech）を直接読む＝人間より有利。
- index.html の文字列パッチ（紅牙の3連突き・BGM）は未適用。武器は白銀・岩穿のみ計測。
- 画面の見やすさ・手触り・タッチ操作は評価しない。

使い方：python tests/rank8_tactics_sim.py [戦数]   （既定 20 戦／条件）
終了コード：全戦闘が勝敗確定まで進み、例外が無く、
「隙を突く戦法は全勝・回避なしの密着は過半数で負け」が保たれていれば 0。
KI-06 対策（盾の反撃突き）後は「盾への連打は、勝てても隙を突く戦法より遅い」も確認する。
run_battle(rank=10/9) で他ランクも同じボットで計測できる（評価秒数の比較用）。
"""
import math
import random
import statistics
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ["game01", "game02", "layout-fix", "practice-flow-fix", "balance-ui-fix", "rank-timer-fix",
         "game03", "game04", "game05", "game06", "game07"]
DT = 1 / 60


class _Any:
    """何を呼んでも何も起きない描画・音用スタブ。"""
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return _Any()
    def __getattr__(self, name): return _Any()
    def __getitem__(self, key): return _Any()
    def __setattr__(self, name, value): pass
    def __iter__(self): return iter(())
    def __int__(self): return 0
    def __bool__(self): return False


def make_pyxel():
    mod = types.ModuleType("pyxel")
    mod.channels = []
    mod.sounds = [_Any() for _ in range(64)]
    mod.musics = [_Any() for _ in range(8)]
    mod.colors = [0] * 16
    mod.Channel = _Any
    mod.btn = lambda *a: False
    mod.btnp = lambda *a: False
    mod.frame_count = 0
    mod.screen = _Any()

    def _getattr(name):
        if name.startswith("KEY_") or name.startswith("MOUSE_") or name.startswith("GAMEPAD"):
            return 0
        return _Any()
    mod.__getattr__ = _getattr
    return mod


def load_app_class():
    source = "\n".join((ROOT / f"src/{p}.txt").read_text(encoding="utf-8") for p in PARTS)
    marker = "del _browser_window\n"
    assert marker in source, "browser UI marker not found"
    game = source.split(marker, 1)[1]
    game = game.split("\nif __name__ == '__main__':", 1)[0]
    sys.modules["pyxel"] = make_pyxel()
    sys.modules.pop("js", None)
    ns = {"__name__": "lancers_sim"}
    exec(compile(game, "<lancers-runtime>", "exec"), ns)
    return ns


NS = load_app_class()
App = NS["App"]


def controls(**k):
    base = dict(x=0, y=0, attack=False, dodge=False, heal=False)
    base.update(k)
    return base


class Bot:
    """ボス内部状態を読む戦法ボット。reaction は判断の揺らぎ（秒）。"""

    def __init__(self, tactic, rng, reaction):
        self.tactic, self.rng, self.reaction = tactic, rng, reaction
        self.hold = 0          # 溜め中の残りフレーム
        self.tap_release = False
        self.dodge_armed = None  # (attack_index) に対して1回だけ回避
        self.lead = None
        self.prev_state = None
        self.prep_count = 0

    def step(self, g):
        if g.state == "prep" and self.prev_state != "prep":
            self.prep_count += 1
        self.prev_state = g.state
        dx, dy = g.bx - g.px, g.by - g.py
        dist = math.hypot(dx, dy) or 1
        ux, uy = dx / dist, dy / dist
        c = controls()
        # 攻撃ボタン：溜め保持／タップ解除
        if self.hold > 0:
            self.hold -= 1
            c["attack"] = self.hold > 0
            c["x"], c["y"] = ux, uy
            return c
        if self.tap_release:
            self.tap_release = False
            return c
        if g.hp < 45 and g.potions > 0 and g.state in ("recover", "idle") and dist > 40 and not g.lock:
            c["heal"] = True
            return c

        danger = g.state == "prep"
        if self.tactic != "facetank" and danger:
            # 予兆ごとに1回だけ回避（盾の反撃突きは予兆の途中で割り込むので狙い・起点も見る）
            idx = (self.prep_count, round(g.rank8_aim, 3) if g.rank == 8 else 0,
                   tuple(round(v, 1) for v in g.rank8_origin) if g.rank == 8 else 0)
            if self.dodge_armed != idx:
                self.dodge_armed = idx
                self.lead = max(0.0, 0.10 + self.rng.uniform(-self.reaction, self.reaction))
                if self.tactic == "early_dodge":
                    self.lead = g.timer - self.rng.uniform(0.05, 0.15)
            if g.rank == 8 and g.stamina < 22 and not g.lock:
                # ST不足：回避ボタンが使えないので、狙いの線から横へ歩いて逃げる
                ax, ay = math.cos(g.rank8_aim), math.sin(g.rank8_aim)
                sx, sy = -ay, ax
                if (g.px - g.bx) * sx + (g.py - g.by) * sy < 0:
                    sx, sy = -sx, -sy
                c.update(x=sx, y=sy)
                return c
            if g.timer <= self.lead and g.stamina >= 22 and not g.lock:
                aim = g.rank8_aim if g.rank == 8 else g.ba
                ax, ay = math.cos(aim), math.sin(aim)
                if g.rank == 8 and g.tech == "sweep":
                    # 半月払い：外側（72超）か内側（36未満）へ逃げる
                    ox, oy = g.rank8_origin
                    rd = math.hypot(g.px - ox, g.py - oy) or 1
                    rx, ry = (g.px - ox) / rd, (g.py - oy) / rd
                    sx, sy = (rx, ry) if rd > 50 else (-rx, -ry)
                else:
                    # 突き・突進：狙いの線から横へ
                    sx, sy = -ay, ax
                    if (g.px - g.bx) * sx + (g.py - g.by) * sy < 0:
                        sx, sy = -sx, -sy
                c.update(dodge=True, x=sx, y=sy)
                return c

        if self.tactic in ("punish", "punish_charge", "early_dodge"):
            if g.state in ("recover", "break"):
                # 攻撃後の隙：接近して攻撃
                if dist > 26:
                    c["x"], c["y"] = ux, uy
                    return c
                if not g.lock and not g.charging:
                    if self.tactic == "punish_charge" and g.timer > g.weapon["charge"] + 0.15:
                        self.hold = int(g.weapon["charge"] / DT) + 2
                    else:
                        self.tap_release = True
                    c["attack"] = True
                    c["x"], c["y"] = ux, uy
                return c
            # 盾構え中は打たず、中距離を保つ
            want = 58
            if dist < want - 4:
                c["x"], c["y"] = -ux, -uy
            elif dist > want + 8:
                c["x"], c["y"] = ux, uy
            return c
        # mash：盾構え中も打ち込むが、予兆の終わりは回避を優先（回避ボタンを使う連打勢）
        if self.tactic == "mash" and g.state == "prep" and g.timer < 0.45:
            c["x"], c["y"] = -ux, -uy
            return c
        # mash / facetank：常に接近して通常突き
        if dist > 24:
            c["x"], c["y"] = ux, uy
        elif not g.lock and not g.charging:
            self.tap_release = True
            c["attack"] = True
            c["x"], c["y"] = ux, uy
        return c


def run_battle(tactic, weapon, seed, reaction, limit=180.0, rank=8):
    rng = random.Random(seed)
    g = App(auto_run=False, headless=True)
    g.update(controls(command=f"rank{rank}_select"))
    g.update(controls(command="select", weapon=weapon))
    g.update(controls(weapon=weapon))
    g.update(controls(command="battle", weapon=weapon))
    assert g.rank == rank and g.mode == "battle", (g.rank, g.mode)
    # 開始位置を少し揺らす（ボスAIに乱数が無いため）
    g.px += rng.uniform(-6, 6)
    g.py += rng.uniform(-4, 4)
    bot = Bot(tactic, rng, reaction)
    hits = guards = 0
    last_hp, clear = g.hp, None
    frames = 0
    while g.mode == "battle" and frames < limit * 60:
        before_feedback = g.feedback_time
        g.update(bot.step(g))
        frames += 1
        if frames % 30 == 0:
            g.draw()  # 描画経路の例外検出（ピクセルは未検証）
        if g.hp < last_hp:
            hits += 1
        last_hp = g.hp
        # 盾に弾かれた回数（本編の say('GUARD! 盾に弾かれた') が出た回数）
        if g.feedback_time > before_feedback and g.feedback.startswith('GUARD!'):
            guards += 1
        if clear is None and g.bhp <= 0:
            clear = round(g.elapsed, 1)
    # 撃破演出の後に勝利画面へ
    extra = 0
    while g.mode == "battle" and clear is not None and extra < 600:
        g.update(controls())
        extra += 1
    result = "win" if g.mode == "victory" else "lose" if g.mode == "defeat" else "timeout"
    return dict(result=result, seconds=clear, hits=hits, guards=guards, attacks=bot.prep_count,
                hp=g.hp, potions=g.potions)


def grade(sec, s=30, a=40, b=55):
    return "S" if sec <= s else "A" if sec <= a else "B" if sec <= b else "C"


def calibrate(n):
    """評価秒数の比較用：ランク9（S≤72確定）とランク8を同じボット・同じ種で計測する。"""
    print(f"評価秒数の比較（シミュレーション）：隙に通常突き、各 {n} 戦、種＝i（0〜{n-1}）")
    print("| ランク | 武器 | 揺らぎ | 勝率 | 撃破秒 中央値 | 四分位（25%〜75%） |")
    print("|---|---|---|---|---|---|")
    for rank in (9, 8):
        for wi, wname in ((0, "白銀"), (1, "岩穿")):
            for react in (0.04, 0.12):
                rs = [run_battle("punish", wi, i, react, rank=rank, limit=240) for i in range(n)]
                secs = sorted(r["seconds"] for r in rs if r["result"] == "win")
                if secs:
                    q = statistics.quantiles(secs, n=4) if len(secs) > 1 else [secs[0]] * 3
                    print(f"| {rank} | {wname} | ±{react:.2f} | {len(secs)}/{n} | {statistics.median(secs):.1f} | {q[0]:.1f}〜{q[2]:.1f} |")
                else:
                    print(f"| {rank} | {wname} | ±{react:.2f} | 0/{n} | — | — |")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "calibrate":
        calibrate(int(sys.argv[2]) if len(sys.argv) > 2 else 40)
        return
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    tactics = [("punish", "固有：隙に通常突き"), ("punish_charge", "固有：隙に溜め突き"),
               ("early_dodge", "早回避＋隙に通常突き"), ("mash", "連打（盾に打ち込む・回避あり）"),
               ("facetank", "密着・回避なし")]
    skills = [("上級", 0.04), ("中級", 0.12)]
    weapons = [(0, "白銀"), (1, "岩穿")]
    print("ランク8 盾槍のアテリア — ヘッドレス戦法比較（シミュレーション。実プレイではない）")
    print(f"各条件 {n} 戦。秒＝撃破の瞬間の経過時間（本編の記録方式と同じ）。ランク8評価 S≤30/A≤40/B≤55\n")
    print("| 武器 | 腕前 | 戦法 | 勝/負/時間切れ | 撃破秒 中央値（最速〜最遅） | 被弾 平均 | 盾に弾かれ 平均 | 評価の分布 |")
    print("|---|---|---|---|---|---|---|---|")
    failures = 0
    ref_median = {}
    for wi, wname in weapons:
        for sname, react in skills:
            for tac, tname in tactics:
                rs = []
                for i in range(n):
                    try:
                        rs.append(run_battle(tac, wi, 1000 * wi + 100 * i + int(react * 1000), react))
                    except Exception as e:  # noqa: BLE001
                        failures += 1
                        print("例外:", tac, wname, sname, repr(e))
                wins = [r for r in rs if r["result"] == "win"]
                secs = sorted(r["seconds"] for r in wins)
                if tac == "punish" and secs:
                    ref_median[wi] = statistics.median(secs)
                med = f"{statistics.median(secs):.1f}（{secs[0]:.1f}〜{secs[-1]:.1f}）" if secs else "—"
                dist = {}
                for sec in secs:
                    dist[grade(sec)] = dist.get(grade(sec), 0) + 1
                gd = " ".join(f"{k}{dist[k]}" for k in "SABC" if k in dist) or "—"
                lose = sum(r["result"] == "lose" for r in rs)
                to = sum(r["result"] == "timeout" for r in rs)
                if tac != "mash":
                    failures += to  # 盾を叩き続けるボットの時間切れはボット側の癖として記録のみ
                print(f"| {wname} | {sname} | {tname} | {len(wins)}/{lose}/{to} | {med} | "
                      f"{statistics.mean(r['hits'] for r in rs):.1f} | {statistics.mean(r['guards'] for r in rs):.1f} | {gd} |")
                # ランク8の設計意図の回帰チェック：攻撃後の隙を突けば勝てる／盾に打ち込むと勝てない
                if tac in ("punish", "punish_charge") and len(wins) < n:
                    failures += 1
                    print(f"FAIL 固有戦法で負けた: {wname} {sname} {tname}")
                if tac == "facetank" and len(wins) > n // 2:
                    failures += 1
                    print(f"FAIL 回避なしの密着で勝ててしまう: {wname} {sname} {tname}")
                # KI-06 対策後：盾への連打は勝てても遅い（隙を突く戦法の中央値より速ければ逸脱）
                if tac == "mash" and secs and statistics.median(secs) < ref_median.get(wi, 1e9):
                    failures += 1
                    print(f"FAIL 盾への連打が隙を突く戦法より速い: {wname} {sname} {tname}")
    if failures:
        print(f"\nFAIL: 例外・時間切れ・設計意図からの逸脱 {failures} 件")
        sys.exit(1)
    print("\nPASS rank 8 tactics simulation（全戦闘が勝敗確定まで進行）")


if __name__ == "__main__":
    main()
