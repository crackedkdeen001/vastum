"""Shared scenario for the analytics tests: March 2024 at one facility (Lagos dates).

Hand-computed totals for 2024-03-01..2024-03-31:
  spend  = 100 × 200 (drug) + 50 × 1,000 (gloves)            = 70,000 kobo
  usage  =  30 × 200 (drug, Emergency) + 10 × 1,000 (gloves) = 16,000 kobo
  waste  =   5 × 200 (drug, EXPIRED)   +  3 × 1,000 (DAMAGED) =  4,000 kobo
  waste rate = 4,000 / (16,000 + 4,000) = 0.2;  expiry loss = 1,000 kobo
April adds 10 × 200 spend and a 2 × 200 EXPIRED waste, which March must not see.
"""
from dataclasses import dataclass
from datetime import date

import pytest

from tests.support.analytics_helpers import lagos_at, log, receive

MARCH_1, MARCH_31 = date(2024, 3, 1), date(2024, 3, 31)


@dataclass
class March:
    drug_batch: dict
    gloves_batch: dict
    drug_waste: dict
    gloves_waste: dict


@pytest.fixture
async def march(client, admin_headers, drug, consumable, emergency, pharmacy) -> March:
    drug_batch = await receive(client, admin_headers, drug, 100, "D-1",
                               lagos_at(date(2024, 3, 1), 9), cost=200)
    gloves_batch = await receive(client, admin_headers, consumable, 50, "G-1",
                                 lagos_at(date(2024, 3, 2), 9), cost=1_000)
    await log(client, admin_headers, "USAGE", drug, 30, lagos_at(date(2024, 3, 5)),
              department_id=emergency)
    await log(client, admin_headers, "USAGE", consumable, 10, lagos_at(date(2024, 3, 6)),
              department_id=pharmacy)
    drug_waste = await log(client, admin_headers, "WASTE", drug, 5, lagos_at(date(2024, 3, 7)),
                           department_id=emergency, waste_reason="EXPIRED")
    gloves_waste = await log(client, admin_headers, "WASTE", consumable, 3,
                             lagos_at(date(2024, 3, 8)), department_id=pharmacy,
                             waste_reason="DAMAGED")
    # April: outside the March period.
    await receive(client, admin_headers, drug, 10, "D-2", lagos_at(date(2024, 4, 1), 9), cost=200)
    await log(client, admin_headers, "WASTE", drug, 2, lagos_at(date(2024, 4, 2)),
              department_id=emergency, waste_reason="EXPIRED")
    return March(drug_batch, gloves_batch, drug_waste, gloves_waste)
