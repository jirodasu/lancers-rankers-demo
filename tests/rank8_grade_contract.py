"""QA-109: ランク8の評価秒数（S≤30/A≤40/B≤55、2026-12-01承認）が、結果画面の両方の計算箇所で
同じに使われ、ランク9（72/82/97）とランク10（40/50/65）は変わらないことの契約テスト（Node実行）。"""
import json, pathlib, re, subprocess

root = pathlib.Path(__file__).resolve().parents[1]
g3 = (root / "src/game03.txt").read_text(encoding="utf8")
fix = (root / "src/rank-timer-fix.txt").read_text(encoding="utf8")

hud = re.search(r"const clearRank=(s\.rank===9\?.*?);\n", g3).group(1)
m = re.search(r"const clearRank = (Number\(s\.rank\) === 9.*?);\n", fix, re.S)
late = m.group(1)
script = f"""
const out={{}};
for (const rank of [10,9,8,7,1]) for (const seconds of [25,30,30.1,40,40.1,50,50.1,55,55.1,65,65.1,72,72.1,82,82.1,97,97.1]) {{
  const s={{rank,seconds}};
  const a=({hud});
  const b=(()=>{{return {late};}})();
  out[rank+':'+seconds]=[a,b];
}}
console.log(JSON.stringify(out));
"""
out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)

def expect(rank, sec):
    s, a, b = {8: (30, 40, 55), 9: (72, 82, 97)}.get(rank, (40, 50, 65))
    return "S" if sec <= s else "A" if sec <= a else "B" if sec <= b else "C"

for key, (hud_grade, late_grade) in out.items():
    rank, sec = int(key.split(":")[0]), float(key.split(":")[1])
    assert hud_grade == late_grade == expect(rank, sec), (key, hud_grade, late_grade, expect(rank, sec))
print("PASS clear grades: rank 8 = 30/40/55, rank 9 = 72/82/97, others = 40/50/65 (both code paths)")

# GAME EDITOR の下書きも本編と同じ評価秒数（本編を正とする 2026-12-01 決定）
cfg = json.loads((root / "config/lancers-tuning.json").read_text(encoding="utf8"))
assert cfg["rankerFactory"]["drafts"]["8"]["clearRank"] == {"s": 30, "a": 40, "b": 55}, cfg["rankerFactory"]["drafts"]["8"]["clearRank"]
mirror = json.loads((root / "config/ranker-factory.json").read_text(encoding="utf8"))
assert mirror["drafts"]["8"]["clearRank"] == {"s": 30, "a": 40, "b": 55}
print("PASS editor rank 8 clearRank matches runtime (30/40/55)")
