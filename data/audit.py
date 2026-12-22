"""Read the organizer's v1 ZIP in memory. No extraction, network or DB access."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

SHA256 = "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f"
ROOT = "twiggy_genie_v1/"
FIELDS = {
    "restaurants": "id name city cuisine description lat lng rating open_hours is_open price_band",
    "dishes": "id restaurant_id name veg_type jain_friendly spice_level allergens price prep_minutes rating",
    "intents": "id profile text expect",
}


def check(valid, message):
    if not valid:
        raise ValueError(message)


def inspect(path):
    raw = path.getvalue() if isinstance(path, io.BytesIO) else path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    check(
        digest == SHA256, f"Unreviewed dataset version: {digest}. Review before updating the pin."
    )
    with ZipFile(io.BytesIO(raw)) as archive:
        check(archive.testzip() is None, "Failed ZIP integrity check")
        files = {
            n.removeprefix(ROOT): archive.read(n).decode("utf-8-sig") for n in archive.namelist()
        }
    check(
        set(files)
        == {
            "README.md",
            "restaurants.json",
            "restaurants.csv",
            "dishes.json",
            "dishes.csv",
            "intents.json",
        },
        "Unexpected file set",
    )
    print("SHA-256", digest)
    tables = {}
    for name, fields in FIELDS.items():
        rows = tables[name] = json.loads(files[name + ".json"])
        for row in rows:
            check(set(row) == set(fields.split()), f"{name} keys at {row.get('id')}")
            check(all(v is not None and v != "" for v in row.values()), f"Blank at {row['id']}")
        check(len({r["id"] for r in rows}) == len(rows), f"Duplicate ID in {name}")
        print(name, len(rows), "unique IDs, complete top-level fields")
        if name == "intents":
            continue
        reader = csv.DictReader(io.StringIO(files[name + ".csv"], newline=""))
        check(reader.fieldnames == fields.split(), f"{name} CSV headers")
        for row, other in zip(rows, reader, strict=True):
            expected = {k: ";".join(v) if isinstance(v, list) else str(v) for k, v in row.items()}
            check(other == expected, f"CSV mismatch at {row['id']}")
        print(name, "CSV matches JSON")

    restaurants, dishes, intents = (tables[k] for k in FIELDS)
    by_id = {r["id"]: r for r in restaurants}
    check(set(by_id) == {f"R{i:03}" for i in range(1, 121)}, "Restaurant ID range")
    check({d["id"] for d in dishes} == {f"D{i:04}" for i in range(1, 3001)}, "Dish ID range")
    check({i["id"] for i in intents} == set(range(1, 41)), "Intent ID range")
    check(Counter(d["restaurant_id"] for d in dishes) == {k: 25 for k in by_id}, "Dish ownership")
    cities = Counter(r["city"] for r in restaurants)
    check(len(cities) == 6 and set(cities.values()) == {20}, "City distribution")
    for r in restaurants:
        check(
            -90 <= r["lat"] <= 90
            and -180 <= r["lng"] <= 180
            and 0 <= r["rating"] <= 5
            and type(r["is_open"]) is bool
            and 1 <= r["price_band"] <= 4,
            r["id"],
        )
    variants = defaultdict(list)
    for d in dishes:
        check(
            d["veg_type"] in {"veg", "egg", "nonveg"}
            and type(d["jain_friendly"]) is bool
            and (not d["jain_friendly"] or d["veg_type"] == "veg"),
            d["id"],
        )
        check(
            0 <= d["spice_level"] <= 5
            and type(d["price"]) is int
            and d["price"] > 0
            and d["prep_minutes"] > 0
            and 0 <= d["rating"] <= 5,
            d["id"],
        )
        check(
            isinstance(d["allergens"], list) and len(set(d["allergens"])) == len(d["allergens"]),
            d["id"],
        )
        variants[json.dumps({k: v for k, v in d.items() if k != "id"}, sort_keys=True)].append(
            d["id"]
        )
    allergens = Counter(a for d in dishes for a in d["allergens"])
    for case in intents:
        profile = case["profile"]
        check(
            set(profile) - {"budget"} == {"city", "diet", "allergens"}
            and profile["city"] in cities
            and profile["diet"] in {"veg", "nonveg", "eggetarian", "jain"}
            and set(profile["allergens"]) <= set(allergens)
            and case["expect"],
            case["id"],
        )
    for rows, keys in [
        (restaurants, "city cuisine open_hours is_open price_band"),
        (dishes, "veg_type jain_friendly spice_level"),
    ]:
        for key in keys.split():
            print(key, dict(Counter(r[key] for r in rows)))
    for rows, keys in [(restaurants, "lat lng rating"), (dishes, "price prep_minutes rating")]:
        for key in keys.split():
            values = [r[key] for r in rows]
            print(key, min(values), max(values))
    print("Open flags by city", dict(Counter(r["city"] for r in restaurants if r["is_open"])))
    print("Closed", [r["id"] for r in restaurants if not r["is_open"]])
    print(
        "Descriptions requiring review",
        [
            r["id"]
            for r in restaurants
            if r["description"] != f"{r['cuisine']} favourites in {r['city']}, cooked fresh."
        ],
    )
    print(
        "WARNING: README range 1-5 excludes", sum(d["spice_level"] == 0 for d in dishes), "zeroes"
    )
    print("Same attributes except ID", [ids for ids in variants.values() if len(ids) > 1])
    print(
        "Repeated name groups",
        sum(n > 1 for n in Counter((d["restaurant_id"], d["name"]) for d in dishes).values()),
    )
    print("Allergens", dict(allergens), "Empty lists", sum(not d["allergens"] for d in dishes))
    print("Unique requests", len({i["text"] for i in intents}))
    print("Profile fields", dict(Counter(k for i in intents for k in i["profile"])))
    print("Profile diets", dict(Counter(i["profile"]["diet"] for i in intents)))
    print("Expectations", dict(Counter(k for i in intents for k in i["expect"])))
    print("Case IDs by identical request text (no results implied)")
    groups = defaultdict(list)
    for i in intents:
        groups[i["text"]].append(i["id"])
    print(list(groups.values()))
    for city in sorted(cities):
        local = [d for d in dishes if by_id[d["restaurant_id"]]["city"] == city]
        available = [d for d in local if by_id[d["restaurant_id"]]["is_open"]]
        print(
            city,
            "paneer biryani (all)",
            sum("paneer biryani" in d["name"].lower() for d in local),
            "chicken biryani (open flag)",
            sum("chicken biryani" in d["name"].lower() for d in available),
            "desserts (open flag, veg, <=150, no tree_nut)",
            sum(
                by_id[d["restaurant_id"]]["cuisine"] == "Desserts"
                and d["price"] <= 150
                and d["veg_type"] == "veg"
                and "tree_nut" not in d["allergens"]
                for d in available
            ),
        )
    print("Case 6 exact name exists", any(r["name"] == "Spice House 7" for r in restaurants))
    print("Catalog audit complete. No agent evaluation performed.")
    return tables


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    inspect(parser.parse_args().archive)
