"""QA-102a: ランク7〜1の戦法比較ヘッドレス計測（現状値を基準として記録）。

本編 src/*.txt を本番順に結合し、描画・音をスタブにして App.update() に入力を与える
**シミュレーション**（tests/rank8_tactics_sim.py と同じ土台）。実プレイではない。
- ボットはボスの内部状態（state・timer・tech・狙い）を読み、回避先は本編の当たり判定
  new_boss_hit() で「回避後の位置で当たらないか」を確かめて選ぶ＝人間より有利。
- 紅牙は index.html の文字列パッチ未適用のため対象外。既定は白銀。

使い方：
  python tests/ranks_7_to_1_tactics_sim.py [戦数]            … 現状値の表（既定10戦）
  python tests/ranks_7_to_1_tactics_sim.py [戦数] --proposals … QA-104〜108 の修正案を
      シミュレーター上だけで当てた場合の比較（src は変更しない）
終了コード：例外が無く、各ランクの固有戦法が過半数で勝てば 0（基準の記録用）。
"""
import math
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_argv = sys.argv
sys.argv = sys.argv[:1]
import rank8_tactics_sim as base  # noqa: E402
sys.argv = _argv

App, controls, DT = base.App, base.controls, base.DT
NS = base.NS
CX, CY, R = NS["CX"], NS["CY"], NS["R"]

TACTICS = [
    ("unique", "固有"),
    ("react", "見て反応（ランク2：LOCK表示の0.20秒後に回避）"),
    ("generic", "汎用"),
    ("facetank", "密着"),
    ("early", "早回避"),
    ("walk", "横歩き"),
]


def unit(x, y):
    d = math.hypot(x, y) or 1
    return x / d, y / d


def hit_at(g, x, y):
    """本編の当たり判定を、プレイヤーが (x, y) にいた場合で評価する。"""
    px, py = g.px, g.py
    g.px, g.py = x, y
    try:
        return g.new_boss_hit()
    finally:
        g.px, g.py = px, py


def clamp_arena(x, y, margin=5):
    d = math.hypot(x - CX, y - CY)
    if d > R - margin:
        ux, uy = unit(x - CX, y - CY)
        return CX + ux * (R - margin), CY + uy * (R - margin)
    return x, y


def safe_direction(g, travel):
    """回避後（travel px 先）に当たらない方向。ボスから離れすぎない方向を優先。"""
    best, best_score = None, None
    for k in range(16):
        a = k * math.pi / 8
        dx, dy = math.cos(a), math.sin(a)
        x, y = clamp_arena(g.px + dx * travel, g.py + dy * travel)
        if hit_at(g, x, y) or hit_at(g, (g.px + x) / 2, (g.py + y) / 2):
            continue
        dist = math.hypot(x - g.bx, y - g.by)
        score = abs(dist - 30)
        if best_score is None or score < best_score:
            best, best_score = (dx, dy), score
    if best is None:  # どこも危険なら狙いの横へ
        ax, ay = math.cos(g.new_aim), math.sin(g.new_aim)
        best = (-ay, ax)
    return best


class Bot:
    def __init__(self, tactic, rng, reaction=0.06):
        self.tactic, self.rng, self.reaction = tactic, rng, reaction
        self.hold = 0
        self.tap_release = False
        self.armed = None
        self.prep_seen = 0
        self.prev_state = None
        self.lead = 0.1

    def press_attack(self, g, charge):
        dx, dy = unit(g.bx - g.px, g.by - g.py)
        if charge:
            self.hold = int(g.weapon["charge"] / DT) + 2
        else:
            self.tap_release = True
        return controls(attack=True, x=dx * 0.2, y=dy * 0.2)

    def stance(self, g):
        if g.rank == 1:
            return getattr(g, "new_stance", "")
        return {6: "wall", 4: "guard", 2: "oracle", 3: "inner", 5: "mirror", 7: "fire"}[g.rank]

    def step(self, g):
        if g.state == "prep" and self.prev_state != "prep":
            self.prep_seen += 1
            self.prep_start = g.timer
        self.prev_state = g.state
        if self.hold > 0:
            self.hold -= 1
            dx, dy = unit(g.bx - g.px, g.by - g.py)
            return controls(attack=self.hold > 0, x=dx * 0.2, y=dy * 0.2)
        if self.tap_release:
            self.tap_release = False
            return controls()
        dxb, dyb = g.bx - g.px, g.by - g.py
        dist = math.hypot(dxb, dyb)
        ux, uy = unit(dxb, dyb)
        st = self.stance(g)
        t = self.tactic

        if g.hp < 45 and g.potions > 0 and g.state in ("recover", "idle", "break") and not g.lock:
            return controls(heal=True)

        # --- 横歩き：予兆の間ずっとボスの周りを横へ歩く（回避ボタンを使わない） ---
        if t == "walk" and g.state in ("prep", "attack") and not g.lock:
            return controls(x=-uy, y=ux)
        # --- 回避 ---
        if g.state == "prep" and t not in ("facetank", "walk"):
            if self.armed != self.prep_seen:
                self.armed = self.prep_seen
                if t == "early" or t == "generic":
                    # 予兆が出てから 0.25 秒前後で反応する癖（ランク10/9で通用する動き）
                    self.lead = max(0.0, self.prep_start - 0.25 + self.rng.uniform(-self.reaction, self.reaction))
                    if t == "early":
                        self.lead = max(0.0, self.prep_start - 0.12)
                else:
                    self.lead = max(0.02, 0.10 + self.rng.uniform(-self.reaction, self.reaction))
            if t == "react":
                # 人に近い反応：LOCK が表示されてから 0.20 秒後に回避（ランク2専用の比較）
                lock_at = getattr(g, "_lock_at", 0.17) if g.rank == 2 else 0.30
                if g.timer <= lock_at - 0.20 and self.lead != -1 and not g.lock and g.stamina >= 22:
                    self.lead = -1
                    dx, dy = safe_direction(g, 31)
                    return controls(dodge=True, x=dx, y=dy)
                if g.timer > lock_at - 0.20 or self.lead == -1:
                    pass
            special = (t == "unique" and ((st == "inner") or (st == "guard"))) or t == "react"
            # 修正案で増えた「崩せない反撃」「懐撃ち」は固有戦法でも回避する
            if getattr(g, "rank4_guard_locked", False) or g.tech == "jab":
                special = False
            if not special and g.timer <= self.lead:
                if g.stamina < 22:
                    if not g.lock:
                        dx, dy = safe_direction(g, 56 * max(g.timer, 0.2))
                        return controls(x=dx, y=dy)
                elif not g.lock:
                    self.lead = -1  # 1回だけ
                    dx, dy = safe_direction(g, 31)
                    return controls(dodge=True, x=dx, y=dy)

        # --- 攻撃 ---
        if g.state in ("recover", "break"):
            if dist > 22:
                return controls(x=ux, y=uy)
            if not g.lock and not g.charging:
                charge = t in ("unique",) and g.timer > g.weapon["charge"] + 0.15
                return self.press_attack(g, charge)
            return controls()

        if t == "facetank":
            if dist > 20:
                return controls(x=ux, y=uy)
            if not g.lock and not g.charging:
                return self.press_attack(g, False)
            return controls()

        if t == "unique":
            if st == "guard" and g.state in ("idle", "prep") and not getattr(g, "rank4_guard_locked", False):
                # 盾の構え中：通常突きで崩す（ランク4／ランク1守護）
                if dist > 22:
                    return controls(x=ux, y=uy)
                if not g.lock and not g.charging:
                    return self.press_attack(g, False)
                return controls()
            if st == "inner":
                # 懐に入り続ける（ランク3）
                if dist > 16:
                    return controls(x=ux, y=uy)
                return controls()
            if st == "wall" and g.state in ("idle", "prep"):
                # 外周を背にして、ボスの延長線上に壁が来る位置へ
                ox, oy = unit(g.px - g.bx, g.py - g.by)
                tx, ty = CX + ox * (R - 12), CY + oy * (R - 12)
                if math.hypot(tx - g.px, ty - g.py) > 4:
                    vx, vy = unit(tx - g.px, ty - g.py)
                    return controls(x=vx, y=vy)
                return controls()
        # 中距離を保つ
        want = 40
        if dist < want - 6:
            return controls(x=-ux, y=-uy)
        if dist > want + 10:
            return controls(x=ux, y=uy)
        return controls()


def run_battle(rank, tactic, seed, weapon=0, limit=180.0, patch=None):
    rng = random.Random(seed)
    g = App(auto_run=False, headless=True)
    if patch:
        patch(g)
    g.update(controls(command=f"rank{rank}_select"))
    g.update(controls(command="select", weapon=weapon))
    g.update(controls(weapon=weapon))
    g.update(controls(command="battle", weapon=weapon))
    assert g.rank == rank and g.mode == "battle"
    g.px += rng.uniform(-6, 6)
    g.py += rng.uniform(-4, 4)
    bot = Bot(tactic, rng)
    hits, last_hp, clear, frames = 0, g.hp, None, 0
    events = {"wall": 0, "fake": 0, "open": 0, "inner": 0, "boss_attacks": 0}
    prev_notice, prev_feedback_time = g.notice, g.feedback_time
    prev_state = g.state
    while g.mode == "battle" and frames < limit * 60:
        g.update(bot.step(g))
        frames += 1
        if frames % 30 == 0:
            g.draw()
        if g.hp < last_hp:
            hits += 1
        last_hp = g.hp
        if g.state == "attack" and prev_state != "attack":
            events["boss_attacks"] += 1
        prev_state = g.state
        if g.notice != prev_notice:
            if "WALL" in g.notice or "壁に刺さった" in g.notice:
                events["wall"] += 1
            if g.notice.startswith("GUARD OPEN"):
                events["open"] += 1
            if g.notice.startswith("INNER ZONE"):
                events["inner"] += 1
            prev_notice = g.notice
        if g.feedback_time > prev_feedback_time and g.feedback.startswith("FAKE"):
            events["fake"] += 1
        prev_feedback_time = g.feedback_time
        if clear is None and g.bhp <= 0:
            clear = round(g.elapsed, 1)
    extra = 0
    while g.mode == "battle" and clear is not None and extra < 600:
        g.update(controls())
        extra += 1
    result = "win" if g.mode == "victory" else "lose" if g.mode == "defeat" else "timeout"
    return dict(result=result, seconds=clear, hits=hits, **events)


def summarize(rs):
    wins = [r for r in rs if r["result"] == "win"]
    secs = sorted(r["seconds"] for r in wins)
    lose = sum(r["result"] == "lose" for r in rs)
    to = sum(r["result"] == "timeout" for r in rs)
    med = f"{statistics.median(secs):.1f}" if secs else "—"
    mean = lambda k: statistics.mean(r[k] for r in rs)  # noqa: E731
    return dict(wins=len(wins), lose=lose, timeout=to, median=med,
                hits=mean("hits"), attacks=mean("boss_attacks"), wall=mean("wall"),
                fake=mean("fake"), open=mean("open"), inner=mean("inner"))


def table(n, patches=None, ranks=(7, 6, 5, 4, 3, 2, 1)):
    print("| ランク | 戦法 | 勝/負/時間切れ | 撃破秒 中央値 | 被弾 | ボス攻撃回数 | 特殊（壁/OPEN/INNER/FAKE） |")
    print("|---|---|---|---|---|---|---|")
    out, failures = {}, 0
    for rank in ranks:
        patch = (patches or {}).get(rank)
        for tac, name in TACTICS:
            rs = []
            for i in range(n):
                try:
                    rs.append(run_battle(rank, tac, 100 * rank + i, patch=patch))
                except Exception as e:  # noqa: BLE001
                    failures += 1
                    print("例外:", rank, tac, repr(e))
            s = summarize(rs)
            out[(rank, tac)] = s
            print(f"| {rank} | {name} | {s['wins']}/{s['lose']}/{s['timeout']} | {s['median']} | {s['hits']:.1f} | "
                  f"{s['attacks']:.1f} | {s['wall']:.1f}/{s['open']:.1f}/{s['inner']:.1f}/{s['fake']:.1f} |")
            if rank in (4, 3) and tac in ("unique", "facetank") and s["attacks"] == 0 and not patches:
                failures += 1
                print(f"FAIL ランク{rank}でボスが一度も攻撃しない（QA-104/106 のハメの再発）")
            if tac == "unique" and s["wins"] <= n // 2:
                failures += 1
                print(f"FAIL ランク{rank}の固有戦法が過半数で勝てない")
    return out, failures


# ---- QA-104〜108 の修正案（シミュレーター上でのみ適用。src は変更しない） ----
def _bind(g, name, fn):
    import types
    setattr(g, name, types.MethodType(fn, g))


def proposal_rank4(g):
    """QA-104 案：ガード崩し（break）が明けたら、すぐ反撃の予兆に入る。その予兆中は盾を崩せない
    （通常突きは GUARD で弾かれる）。崩す→溜め突き→反撃を避ける、の1周に必ず回避が入る。"""
    boss = type(g).rank4_guard_duel
    attack = type(g).player_attack

    def patched_boss(self):
        if self.state == "break" and self.timer - DT <= 0:
            self.timer -= DT
            self._unique_begin("lane", 0.80, "聖盾の反撃：横へ避けろ")
            self._r4_guard_locked = True
            return
        boss(self)
        if self.state == "attack":
            self._r4_guard_locked = False

    def patched_attack(self):
        if getattr(self, "_r4_guard_locked", False) and self.state in ("idle", "prep"):
            # シミュレーター上の近似：ランク8の「GUARD!」と同じ扱い（ダメージ0、崩れない）
            self.rank = 8
            try:
                attack(self)
            finally:
                self.rank = 4
                self.rank8_counter = False
            return
        attack(self)
    _bind(g, "rank4_guard_duel", patched_boss)
    _bind(g, "player_attack", patched_attack)


def proposal_rank3(g):
    """QA-106 案：懐（35未満）で発射を封じられた（INNER）次の予兆は、懐でも撃てる短い突き
    （長さ48・半幅13、予兆0.70秒）にする。懐→隙→懐撃ちを避ける→遠距離、と交互になる。"""
    boss = type(g).rank3_inner_range
    hit = type(g).new_boss_hit

    def patched_boss(self):
        if self.state == "idle" and getattr(self, "_r3_answer", False) and self.timer - DT <= 0:
            self.timer -= DT
            self._r3_answer = False
            self._unique_begin("lane", 0.70, "懐撃ち：横へ避けろ")
            self._r3_short = True
            return
        if self.state == "prep" and getattr(self, "_r3_short", False):
            self.timer -= DT
            if self.timer <= 0:
                self._unique_strike(.30)
            return
        before = self.state
        boss(self)
        if self.state == "recover" and before in ("idle", "prep") and self.notice.startswith("INNER ZONE"):
            self._r3_answer = True
        if before == "attack" and self.state != "attack":
            self._r3_short = False

    def patched_hit(self):
        if getattr(self, "_r3_short", False):
            dx, dy = math.cos(self.new_aim), math.sin(self.new_aim)
            ox, oy = self.new_origin
            return NS["segment_hit"](self.px, self.py, ox, oy, ox + dx * 48, oy + dy * 48, 13)
        return hit(self)
    _bind(g, "rank3_inner_range", patched_boss)
    _bind(g, "new_boss_hit", patched_hit)


def proposal_rank2(g):
    """QA-107 案：LOCK（狙いの固定）を最後の 0.17 秒 → 0.12 秒に短縮。
    歩き 56px/s×0.12秒≒6.7px ＜ 槍の判定半径9px なので、歩きでは外れず回避が必要になる。"""
    boss = type(g).rank2_oracle_lock

    def patched(self):
        if self.state == "prep" and .12 < self.timer - DT <= .17:
            self.timer -= DT
            self.new_aim = math.atan2(self.py - self.by, self.px - self.bx)
            self.ba = self.new_aim
            self.new_origin = (self.bx, self.by)
            return
        boss(self)
    _bind(g, "rank2_oracle_lock", patched)


def proposal_rank6(g):
    """QA-108 案：突進が壁に当たった隙（WALL BREAK）以外は、槍が鎧に弾かれてダメージ半分。
    壁誘導の価値を上げ、被弾覚悟の密着（DPS勝負）を遅くする。"""
    attack = type(g).player_attack

    def patched(self):
        before = self.bhp
        attack(self)
        dealt = before - self.bhp
        if dealt > 0 and not (self.state == "recover" and self.timer > .5):
            self.bhp = min(self.boss_max, self.bhp + dealt // 2)
    _bind(g, "player_attack", patched)


def proposal_armor(g):
    """共通案：ランク7〜1は「攻撃後の隙（recover）・崩し（break）」以外ではダメージ半分。
    ランク8の「盾構え中は通らない」をゆるくした共通ルール。"""
    attack = type(g).player_attack

    def patched(self):
        before, state = self.bhp, self.state
        attack(self)
        dealt = before - self.bhp
        if dealt > 0 and state not in ("recover", "break"):
            self.bhp = min(self.boss_max, self.bhp + dealt // 2)
    _bind(g, "player_attack", patched)


def combine(*fns):
    def patch(g):
        for f in fns:
            f(g)
    return patch


# QA-104（ランク4）・QA-106（ランク3）は 2026-12-01 に本編へ採用済み（proposal_rank4/3 は記録として残す）
def proposal_rank2_visible(g, lock_at=0.30, radius=18):
    """QA-107 案2：LOCK を攻撃の 0.30 秒前に表示（人が見てから反応できる長さ）。
    歩きで外れないよう槍の判定半径を 9→18px に広げる（歩き 56px/s×0.30≒17px ＜ 18、回避 31px ＞ 18）。"""
    boss = type(g).rank2_oracle_lock
    hit = type(g).new_boss_hit
    g._lock_at = lock_at

    def patched(self):
        if self.state == "prep" and lock_at >= self.timer - DT > .17:
            self.timer -= DT
            if self.new_prep_stage == 0:
                self.new_prep_stage = 1
                self.notice = "LOCK! 今なら回避できる"
            return
        if self.state == "prep" and self.timer - DT <= .17 and self.new_prep_stage == 1:
            self.timer -= DT
            if self.timer <= 0:
                self._unique_strike(.28)
            return
        boss(self)

    def patched_hit(self):
        if self.tech == "lane":
            dx, dy = math.cos(self.new_aim), math.sin(self.new_aim)
            ox, oy = self.new_origin
            return NS["segment_hit"](self.px, self.py, ox, oy, ox + dx * 106, oy + dy * 106, radius)
        return hit(self)
    _bind(g, "rank2_oracle_lock", patched)
    _bind(g, "new_boss_hit", patched_hit)


PROPOSALS = {2: proposal_rank2, 6: proposal_rank6}
PROPOSALS_R2 = {2: proposal_rank2_visible}


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 10
    print(f"ランク7〜1 戦法比較（シミュレーション、白銀、各{n}戦）\n")
    _, failures = table(n)
    if "--rank2" in sys.argv:
        print(f"\nランク2 案2（LOCK表示を攻撃の0.30秒前に、判定半径9→18px）（各{n}戦）\n")
        table(n, PROPOSALS_R2, ranks=(2,))
    if "--armor" in sys.argv:
        print(f"\n共通案（隙以外はダメージ半分）＋各ランクの修正案（各{n}戦）\n")
        patches = {r: combine(proposal_armor, *( [PROPOSALS[r]] if r in PROPOSALS and r != 6 else [])) for r in (7, 6, 5, 4, 3, 2, 1)}
        table(n, patches)
    if "--proposals" in sys.argv:
        print(f"\n修正案をシミュレーター上だけで当てた場合（ランク6・2、各{n}戦）\n")
        table(n, PROPOSALS, ranks=(6, 2))
    if failures:
        print(f"\nFAIL {failures} 件")
        sys.exit(1)
    print("\nPASS ranks 7-1 tactics simulation（基準の記録）")


if __name__ == "__main__":
    main()
