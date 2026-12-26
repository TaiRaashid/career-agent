"""Bootstrap once. SQLite owns subsequent changes."""

from typing import Literal

from pydantic import BaseModel, Field

from .models import Text

Provider = Literal["greenhouse", "lever", "ashby"]


class Board(BaseModel, frozen=True):
    company: Text
    provider: Provider
    board: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")

    @property
    def key(self):
        return f"{self.provider}:{self.board}"


SEEDS = {
    "greenhouse": {"gitlab": "GitLab", "stripe": "Stripe", "grafanalabs": "Grafana Labs"},
    "lever": {"zoox": "Zoox", "meesho": "Meesho", "palantir": "Palantir"},
    "ashby": {
        "linear": "Linear",
        "notion": "Notion",
        "supabase": "Supabase",
        "posthog": "PostHog",
    },
}
FEEDS = ("himalayas", "remotive", "jooble", "adzuna")

# Inserted once by the v3 migration. Never override a user's label or disabled flag.
SEEDS["greenhouse"].update(
    canonical="Canonical",
    singlestore="SingleStore",
    groww="Groww",
    hackerrank="HackerRank",
    zscaler="Zscaler",
)
SEEDS["lever"].update(hevodata="Hevo Data", Wayground="Wayground", weekdayworks="Weekday")
SEEDS["ashby"].update(aiprise="AiPrise", atlan="Atlan", sarvam="Sarvam")

SEEDS["greenhouse"].update(
    databricks="Databricks",
    rubrik="Rubrik",
    twilio="Twilio",
    coinbase="Coinbase",
    mongodb="MongoDB",
    elastic="Elastic",
    okta="Okta",
    newrelic="New Relic",
)
SEEDS["lever"].update(jumpcloud="JumpCloud", bazaarvoice="Bazaarvoice", paytm="Paytm")
SEEDS["ashby"]["zapier"] = "Zapier"
