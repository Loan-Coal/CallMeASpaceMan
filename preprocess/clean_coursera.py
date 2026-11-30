"""Step B — clean the Coursera Kaggle CSV into two tidy CSVs for RML.

Usage:  .venv/Scripts/python preprocess/clean_coursera.py

Difficulties addressed (each one is a report line):
1. Same course repeated once per category (8,370 rows, 6,093 URLs) -> one row per URL, categories joined with "|".
2. "Not specified" used as a value       -> empty (= missing), so RML emits no triple for it.
3. Several skills in one cell ("A, B, C") -> one row per (course, skill) in course_skill.csv
   (RML cannot split a cell without FnO).
4. Duration in hours as a float           -> ISO 8601 duration "PT20H" (Schema.org timeRequired expects a Duration).
5. Level "Beginner level"                 -> code "beginner" (used in the level IRI).
6. Rating "0.0" with 0 reviews             -> missing: a course nobody rated is not rated 0/5
   (it would drag every average down).
7. Courses in many languages (langdetect on title + description) -> keep the 5 thesaurus languages
   (langs.py), drop the rest; each course keeps its language code (it tags its skill labels).
8. Bullet-point sentences scraped into the skills column ("•	Practice navigating ...") -> dropped
   (more than MAX_SKILL_WORDS words, or starting with a bullet).
9. Course URL -> (kind, name) = ("learn", "fashion-design"): the stable key of the course IRI.
   The dataset mixes 4 kinds (learn / specializations / projects / professional certificates) and the same
   name can exist under two kinds, so the name alone is NOT unique: the IRI uses {kind}/{name}.
   (Two separate columns: RML templates percent-encode a "/" inside a value.)
10. Provider key: the slug drops non-Latin characters, so a co-provided course ("Fudan University, 上海戏剧学院")
   collided with its main provider (2 cases, found by V1_Ouss) -> hash suffix on collision.
Outputs: data/clean/courses.csv, data/clean/course_skill_raw.csv (input of build_thesaurus.py)
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import pandas as pd

from langs import LANGS, detect_lang
from textnorm import normalize, slugify

ROOT = Path(__file__).resolve().parent.parent
RAW_ZIP = ROOT / "data" / "raw" / "coursera" / "coursera-kaggle.zip"
MEMBER = "CourseraDataset-Clean.csv"
CLEAN = ROOT / "data" / "clean"
MISSING = "Not specified"
MAX_SKILL_WORDS = 6
BULLETS = ("•", "-", "*", "·")
URL_PATTERN = r"^https://www\.coursera\.org/(?P<kind>[a-z-]+)/(?P<name>[A-Za-z0-9-]+)/?$"
KIND_CODES = {"learn": "course", "specializations": "specialization", "projects": "project",
              "professional-certificates": "professional-certificate",
              "professional-certificate": "professional-certificate"}

COLUMNS = {
    "Course Title": "title", "What you will learn": "learn", "Rating": "rating", "Level": "level_raw", "Skill gain": "skills",
    "Offered By": "provider", "Keyword": "category", "Course Url": "url",
    "Duration to complete (Approx.)": "hours", "Number of Review": "reviews",
}


def load() -> pd.DataFrame:
    with zipfile.ZipFile(RAW_ZIP) as archive, archive.open(MEMBER) as handle:
        df = pd.read_csv(handle, dtype=str, keep_default_na=False)
    df = df[list(COLUMNS)].rename(columns=COLUMNS)
    return df.apply(lambda col: col.str.strip().replace(MISSING, ""))


def dedupe(df: pd.DataFrame) -> pd.DataFrame:
    """One row per course URL; the only column that differs between duplicates is the category."""
    categories = df.groupby("url")["category"].agg(lambda c: "|".join(sorted(set(filter(None, c)))))
    first = df.drop_duplicates("url").set_index("url").drop(columns="category")
    return first.join(categories).reset_index()


def iso_duration(hours: str) -> str:
    try:
        value = float(hours)
    except ValueError:
        return ""
    return f"PT{value:g}H" if value > 0 else ""


def provider_slugs(providers: pd.Series) -> pd.Series:
    """Provider name -> IRI key. slugify() drops non-Latin characters, so "Fudan University, 上海戏剧学院"
    (co-provided) and "Fudan University" gave the same key -> one provider with two names.
    Within a colliding group the shortest name keeps the plain slug, the others get a hash suffix."""
    names = sorted(set(filter(None, providers)), key=lambda n: (len(n), n))
    key_of, used = {}, set()
    for name in names:
        slug = slugify(name)
        key_of[name] = slug if slug not in used else f"{slug}-{hashlib.sha1(name.encode('utf-8')).hexdigest()[:6]}"
        used.add(key_of[name])
    return providers.map(lambda p: key_of.get(p, ""))


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    parts = df["url"].str.extract(URL_PATTERN)
    return df.assign(
        kind=parts["kind"].map(KIND_CODES),
        name=parts["name"],
        level=df["level_raw"].str.lower().str.removesuffix(" level"),
        duration=df["hours"].map(iso_duration),
        rating=df["rating"].where(pd.to_numeric(df["reviews"], errors="coerce").fillna(0) > 0, ""),
        provider_slug=provider_slugs(df["provider"]),
        lang=[detect_lang(t, d, s) for t, d, s in zip(df["title"], df["learn"], df["skills"])],
    )


def is_skill(raw: str) -> bool:
    return bool(raw) and not raw.startswith(BULLETS) and len(raw.split()) <= MAX_SKILL_WORDS and bool(normalize(raw))


def explode_skills(df: pd.DataFrame) -> pd.DataFrame:
    rows = [
        {"kind": kind, "name": name, "lang": lang, "raw_skill": raw, "norm_skill": normalize(raw)}
        for kind, name, lang, cell in zip(df["kind"], df["name"], df["lang"], df["skills"])
        for raw in (s.strip() for s in cell.split(","))
        if is_skill(raw)
    ]
    return pd.DataFrame(rows).drop_duplicates(["kind", "name", "norm_skill"])


def count_noise(df: pd.DataFrame) -> int:
    return sum(1 for cell in df["skills"] for raw in (s.strip() for s in cell.split(",")) if raw and not is_skill(raw))


def check(df: pd.DataFrame) -> None:
    """Fail fast if an assumption about the data is wrong."""
    unknown = df[df["kind"].isna() | df["name"].isna()]
    if len(unknown):
        raise ValueError(f"{len(unknown)} URLs do not match the expected pattern, e.g. {unknown['url'].iloc[0]}")
    if df.duplicated(["kind", "name"]).any():
        raise ValueError("duplicate (kind, name) after dedupe")


def main() -> None:
    raw = load()
    detected = enrich(dedupe(raw))
    check(detected)
    courses = detected[detected["lang"].isin(LANGS)]
    skills = explode_skills(courses)
    CLEAN.mkdir(parents=True, exist_ok=True)
    keep = ["kind", "name", "lang", "title", "url", "provider", "provider_slug", "level", "rating", "reviews", "duration", "category"]
    courses[keep].to_csv(CLEAN / "courses.csv", index=False)
    skills.to_csv(CLEAN / "course_skill_raw.csv", index=False)
    print(f"raw rows {len(raw):,} -> courses {len(detected):,} -> in {LANGS}: {len(courses):,}")
    print(f"languages detected: {detected['lang'].value_counts().head(8).to_dict()}")
    print(f"noise skill strings dropped: {count_noise(courses):,}")
    print(f"courses without skills: {(courses['skills'] == '').sum():,}")
    print(f"kinds: {courses['kind'].value_counts().to_dict()}")
    print(f"levels: {courses['level'].replace('', '(missing)').value_counts().to_dict()}")
    print(f"course-skill rows: {len(skills):,}, distinct norm skills: {skills['norm_skill'].nunique():,}")


if __name__ == "__main__":
    main()
