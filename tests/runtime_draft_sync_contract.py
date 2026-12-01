"""KI-01/KI-02: GAME EDITOR の下書き（config）と本編ボス表の名前・HPが一致することの契約テスト。
2026-12-01 ユーザー決定：本編の値を正とする。どちらかを変えたら両方を揃えること。
ソース読解のみ（実プレイではない）。"""
import json, pathlib, re

root = pathlib.Path(__file__).resolve().parents[1]
drafts = json.loads((root / "config/lancers-tuning.json").read_text(encoding="utf-8"))["rankerFactory"]["drafts"]
g4 = (root / "src/game04.txt").read_text(encoding="utf-8")

runtime = {int(r): (n, int(h)) for r, n, h in re.findall(r"^  (\d): dict\(name='([^']+)', hp=(\d+)", g4, re.M)}
assert sorted(runtime) == [1, 2, 3, 4, 5, 6, 7], runtime
m = re.search(r"self\.boss_max = .* else (\d+)\s*$", g4, re.M)
assert m, "rank 8 HP expression not found"
runtime[8] = ("盾槍のアテリア", int(m.group(1)))

for rank, (name, hp) in runtime.items():
    d = drafts[str(rank)]
    assert d["displayName"] == name, f"rank {rank} name: editor={d['displayName']} runtime={name}"
    assert d["hp"] == hp, f"rank {rank} hp: editor={d['hp']} runtime={hp}"
print("PASS editor drafts match runtime boss names and HP for ranks 8-1")
