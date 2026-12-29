# -*- coding: utf-8 -*-
import json, pathlib
out = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W8_replay")
d = json.loads((out / "results.json").read_text(encoding="utf-8"), parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
print("strict json ok")
for a in d["r24_persisted_replay"]["arms"]:
    print(a["arm"], "far", round(a["far"], 5), "diff_pp", round(a["abs_diff_pp"], 3),
          "exceeds", a["drift_exceeds_radius"])
print("supp keys", list(d["supplementary_replay"].keys()))
print("layer sum", d["r812_frame_account"]["e3t_persisted"]["layer_sum"])
