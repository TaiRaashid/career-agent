"""Offline India gazetteer. Unknown labels carry no positive or negative evidence."""

import re

REGIONS = {
    "gujarat": "bharuch vadodara surat gandhinagar ahmedabad rajkot anand jamnagar bhavnagar",
    "karnataka": "bengaluru mysuru mangaluru hubballi belagavi",
    "telangana": "hyderabad warangal secunderabad",
    "andhra pradesh": "visakhapatnam vijayawada tirupati amaravati",
    "maharashtra": "pune mumbai nagpur thane nashik aurangabad",
    "haryana": "gurugram faridabad panipat",
    "uttar pradesh": "noida lucknow kanpur ghaziabad agra varanasi",
    "tamil nadu": "chennai coimbatore madurai salem tiruchirappalli",
    "kerala": "kochi thiruvananthapuram kozhikode thrissur",
    "punjab": "mohali ludhiana amritsar",
    "assam": "guwahati dispur",
    "bihar": "patna",
    "west bengal": "kolkata howrah",
    "madhya pradesh": "bhopal indore gwalior",
    "rajasthan": "jaipur jodhpur udaipur",
    "uttarakhand": "dehradun roorkee",
    "chhattisgarh": "raipur",
    "odisha": "bhubaneswar cuttack",
    "jharkhand": "ranchi jamshedpur",
    "arunachal pradesh": "itanagar",
    "goa": "panaji",
    "himachal pradesh": "shimla",
    "manipur": "imphal",
    "meghalaya": "shillong",
    "mizoram": "aizawl",
    "nagaland": "kohima",
    "sikkim": "gangtok",
    "tripura": "agartala",
    "chandigarh": "",
    "delhi": "",
    "puducherry": "",
    "jammu and kashmir": "srinagar jammu",
    "ladakh": "leh",
    "lakshadweep": "kavaratti",
    "andaman and nicobar islands": "",
    "dadra and nagar haveli and daman and diu": "silvassa daman diu",
}
CITIES = {c: s for s, v in REGIONS.items() for c in v.split()}
ALIASES = {
    "bangalore": "bengaluru",
    "gurgaon": "gurugram",
    "baroda": "vadodara",
    "broach": "bharuch",
    "bombay": "mumbai",
    "calcutta": "kolkata",
    "madras": "chennai",
    "cochin": "kochi",
    "trivandrum": "thiruvananthapuram",
    "vizag": "visakhapatnam",
    "pondicherry": "puducherry",
    "mysore": "mysuru",
    "orissa": "odisha",
    "blr": "bengaluru",
    "ncr": "delhi",
    "port blair": "andaman and nicobar islands",
}
NAMES = set(REGIONS) | set(CITIES) | set(ALIASES) | {"india"}
PATTERN = re.compile(r"\b(?:" + "|".join(sorted(NAMES, key=len, reverse=True)) + r")\b")
FOREIGN = re.compile(
    r"\b(?:united states|united kingdom|usa?|uk|europe|canada|emea|americas|"
    r"germany|singapore|australia|london|new york|california|france|japan|"
    r"pakistan|dubai|brazil|latam|san francisco|ireland)\b"
)
OTHER_MARKETS = re.compile(
    r"\b(?:washington|palo alto|foster city|dublin|mexico|tokyo|netherlands|toronto|"
    r"seoul|south korea|spain|chicago|portugal|greece|sydney|north america|seattle|"
    r"serbia|taiwan|sweden|poland|paris|canada|austin|boston|los angeles|san jose|"
    r"hong kong|berlin|denver|bucharest|warsaw|taipei|switzerland|new zealand|"
    r"argentina|israel|china|philippines|italy|singapore|brazil|malaysia|romania|"
    r"colombia|colorado|texas|new jersey|atlanta|miami|melbourne|finland|thailand)\b"
)
CONFIRMED = "confirmed location match"
WORLD = "worldwide remote"
POSSIBLE = "unconfirmed"
UNKNOWN = "unknown eligibility"
OUT = "outside preference"


def names(value):
    return {ALIASES.get(n, n) for n in PATTERN.findall(value.lower().replace("&", "and"))}


def location_status(job, preferences):
    if not preferences:
        return UNKNOWN
    place = (job.location or "").casefold()
    requested = {p.casefold() for p in preferences}
    targets = names(" ".join(requested))
    found = names(place)
    body = (job.description or "").lower()
    if targets:
        if re.search(
            r"\b(?:only|must be|restricted to) (?:in )?(?:us|uk|european) "
            r"time ?zones?\b",
            body,
        ):
            return OUT
        if re.search(r"\b(?:us|uk|usa|canada|emea|europe)[ -]only\b", body):
            return OUT
        if job.timezone_offsets and 5.5 not in job.timezone_offsets:
            return OUT
        if re.search(
            r"\b(excluding india|except india|not available in india|india excluded)\b",
            place + " " + body,
        ):
            return OUT
        if re.search(
            r"\bmust (?:reside|be (?:located|based)) in (?:the )?(?:united "
            r"states|usa|uk|canada|europe|united kingdom)\b",
            body,
        ):
            return OUT
        if re.search(r"\b(us|usa|uk|canada|emea|europe)[ -]only\b", place):
            return OUT
        if job.source == "himalayas" and place:
            countries = {c.strip() for c in place.split(",")}
            if countries.isdisjoint({"india", "in"}):
                return OUT
            return CONFIRMED
        if job.eligible_country == "India" or (
            found
            and (
                "india" in targets
                or targets & found
                or targets.intersection(CITIES.get(c) for c in found)
            )
        ):
            return CONFIRMED
        if found and found.intersection(CITIES) and targets.intersection(CITIES):
            return OUT
        if (FOREIGN.search(place) or OTHER_MARKETS.search(place)) and not found:
            return OUT
    if any(
        re.search(r"\b" + re.escape(p) + r"\b", place)
        for p in requested - {"remote", "worldwide"}
    ):
        return CONFIRMED
    if re.search(r"\b(worldwide|global|anywhere)\b", place):
        return WORLD
    if (
        job.remote
        or re.search(r"\b(remote|apac|asia|distributed)\b", place)
        or job.eligible_country
    ):
        return POSSIBLE
    return UNKNOWN
