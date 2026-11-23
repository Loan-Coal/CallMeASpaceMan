"""ESCO's skill hierarchy, re-keyed into OUR thesaurus (granularity rule, iteration 9).

ESCO is the more precise source: 640 groups (e.g. S5 > S5.1 > skills) and skill->skill links. We keep it:
- each ESCO group becomes our cmas:SkillGroup, key = its ESCO code slug ("S5.1" -> "s5-1"; codes are stable);
- the two roots "S" (skills) and "K" (knowledge) are dropped: they only say "this is a skill"; their children
  hang under our areas through area_crosswalk.csv instead;
- skill->skill and skill->group broader links are kept, with our keys. They are written in two arrays because
  the target IRI pattern differs (/skill/ vs /skill-group/) and an RML template would percent-encode a "/".
"""

from __future__ import annotations

from textnorm import slugify

DROPPED_ROOTS = {"S", "K"}


def group_keys(groups: list[dict]) -> dict[str, str]:
    return {g["uri"]: slugify(g["code"]) for g in groups if g["code"] not in DROPPED_ROOTS}


def hierarchy_rows(skills: list[dict], groups: list[dict], skill_key: dict[str, str],
                   group_key: dict[str, str]) -> dict[str, list[dict]]:
    to_skill, to_group, group_up = [], [], []
    for s in skills:
        for parent in s["broader"]:
            if parent in skill_key:
                to_skill.append({"key": skill_key[s["uri"]], "broader": skill_key[parent]})
            elif parent in group_key:
                to_group.append({"key": skill_key[s["uri"]], "broader": group_key[parent]})
    for g in groups:
        if g["uri"] in group_key:
            group_up += [{"key": group_key[g["uri"]], "broader": group_key[p]} for p in g["broader"] if p in group_key]
    return {"skillBroaderSkill": to_skill, "skillBroaderGroup": to_group, "groupBroader": group_up}
