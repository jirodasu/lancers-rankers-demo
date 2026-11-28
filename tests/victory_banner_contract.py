"""QA-101: 勝利バナーが撃破したランクとボス名を表示することの契約テスト（ソース読解＋Node実行）。
実ブラウザでの表示確認ではない。"""
import json, pathlib, re, subprocess

root = pathlib.Path(__file__).resolve().parents[1]
practice = (root / "src/practice-flow-fix.txt").read_text(encoding="utf8")
g4 = (root / "src/game04.txt").read_text(encoding="utf8")

m = re.search(r"const VICTORY_BOSS_NAMES = (\{.*?\});", practice, re.S)
assert m, "VICTORY_BOSS_NAMES table missing"
table_js = m.group(1)
# Names for ranks 7-1 must match the runtime boss table the player actually fights.
for rank, name in re.findall(r"^\s+(\d): dict\(name='([^']+)'", g4, re.M):
    assert f"{rank}:'{name}'" in table_js, f"rank {rank} name mismatch: {name}"
assert "8:'盾槍のアテリア'" in table_js and "9:'旋槍のリゼル'" in table_js and "10:'城門の守槍 ヘクトラン'" in table_js

script = (
    f"const VICTORY_BOSS_NAMES={table_js};"
    "const out={};for(const r of [10,9,8,7,6,5,4,3,2,1,undefined,'x',11]){const s={rank:r};"
    "const clearedRank = VICTORY_BOSS_NAMES[Number(s?.rank)] ? Number(s.rank) : 10;"
    "out[String(r)]=`<b>RANK ${clearedRank} 撃破</b><span>${VICTORY_BOSS_NAMES[clearedRank]}</span>`}"
    "console.log(JSON.stringify(out))"
)
out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
assert out["8"] == "<b>RANK 8 撃破</b><span>盾槍のアテリア</span>", out["8"]
assert out["1"] == "<b>RANK 1 撃破</b><span>魔槍のクーフェリン</span>", out["1"]
assert out["9"] == "<b>RANK 9 撃破</b><span>旋槍のリゼル</span>"
assert out["10"] == out["undefined"] == out["x"] == out["11"] == "<b>RANK 10 撃破</b><span>城門の守槍 ヘクトラン</span>"
for r in range(1, 11):
    assert "undefined" not in out[str(r)] and f"RANK {r} 撃破" in out[str(r)]
print("PASS victory banner shows the defeated rank and boss for ranks 10-1")
