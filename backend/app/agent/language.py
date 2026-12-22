"""Normalize common Roman Hindi phrasing without ever generating consent."""

import re

from ..config import Problem
from ..schemas import ALIASES, ALLERGENS

FOOD = r"(?:tree[ -]nuts?|[\w-]+)"
LIST = rf"{FOOD}(?:(?:\s+(?:aur|and)\s+|,\s*){FOOD})*"


def exclusions(match):
    terms = re.split(r"\s+(?:aur|and)\s+|,\s*", match[1])
    tokens = [re.sub(r"[ -]", "_", term) for term in terms]
    if not set(tokens) <= ALLERGENS | ALIASES.keys():
        raise Problem(
            "UNKNOWN_EXCLUSION",
            "I can’t verify that exclusion. Check the allergens in your profile before continuing.",
        )
    return " and ".join("without " + token.replace("_", " ") for token in tokens)


def normalize(text: str) -> str:
    if not re.search(
        r"\b(mujhe|mere|mera|meri|isko|isse|yeh|ye|kar|karo|kardo|kro|dikhao|chahiye|chahie|ka|ke|ki|mein|bina|wala|hata|hatao|lagao|mangao|daal|nahi|nahin|mat|kam|teekha|tikha|hai|kahan|khana|aur|nhi)\b",
        text,
    ):
        return text
    if re.search(r"\b(mat|nahi|nahin|nhi)\b", text):
        return "do not order"
    text = re.sub(
        r"\b(ek|do|teen|chaar|paanch)\b(?= (?:kar|karo|kardo|kro|plate|portion))",
        lambda m: {"ek": "one", "do": "two", "teen": "three", "chaar": "four", "paanch": "five"}[
            m[1]
        ],
        text,
    )
    text = re.sub(
        r"\b(?:₹|rs\.? )?(\d+)\s*(?:rupees?|rs\.?|rupaye|rupay)?\s*ke andar\b", r"within \1", text
    )
    text = re.sub(r"\b(\d+) (minutes?|mins?) (?:mein|me|ke andar)\b", r"within \1 minutes", text)
    text = re.sub(r"\bkam (?:teekha|tikha|spicy)\b", "less spicy", text)
    text = re.sub(r"\b(?:teekha|tikha)\b", "spicy", text)
    text = re.sub(rf"\b({LIST}) (?:ke bina|(?:se|ki) allergy hai)\b", exclusions, text)
    text = re.sub(rf"\bbina ({LIST})(?: ke)?\b", exclusions, text)
    text = re.sub(r"\b(isko|isse|yeh|ye)\b", "it", text)
    text = re.sub(r"\b(kar do|kardo|kro)\b", "karo", text)
    if re.fullmatch(r"(?:mera |meri )?cart dikhao", text):
        return "show cart"
    if re.fullmatch(r"(?:mera )?order (?:kahan|kidhar) hai", text):
        return "where is my order"
    if match := re.fullmatch(
        r"(.+?) (?:hata do|hatao|remove karo) aur (?:kuch )?(.+?) add karo", text
    ):
        return f"replace {match[1]} with {match[2]}"
    if match := re.fullmatch(r"(.+?) (?:hata do|hatao|remove karo)", text):
        return f"remove {match[1]}"
    if match := re.fullmatch(
        r"(.+?) (\d+|one|two|three|four|five|six|seven|eight|nine|ten) karo", text
    ):
        return f"make {match[1]} {match[2]}"
    if match := re.fullmatch(r"(?:(.+?) )?(?:order karo|mangao)", text):
        return "order " + (match[1] or "this")
    if match := re.fullmatch(r"(.+?) (?:add karo|daal do)", text):
        target = {"pehla": "first", "pehli": "first", "dusra": "second", "teesra": "third"}.get(
            match[1], match[1]
        )
        return "add " + target
    text = re.sub(r"\bkhana\b", "food", text)
    text = re.sub(r"\baur\b", "and", text)
    if re.search(r"\b(mujhe|chahiye|chahie|dikhao)\b", text):
        return "find " + " ".join(re.sub(r"\b(mujhe|chahiye|chahie|dikhao)\b", "", text).split())
    return text
