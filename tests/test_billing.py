"""Calcul des tickets (10 F) : identique à bakko-app/src/services/ticketService.ts (ex lib/billing.ts)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from apps.tickets.services.billing import Split, Tariff, cashback_of, split_of

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = json.loads((ROOT / "tests/fixtures/split_vectors.json").read_text())
PWA_SOURCE = ROOT.parent / "bakko-app/src/services/ticketService.ts"


def test_fixture_uses_ticket_of_10_xof_and_4_points():
    assert FIXTURE["ticket_value"] == 10
    assert FIXTURE["platform_points"] == 4
    assert Tariff() == Tariff(ticket_value=10, platform_points=4, min_order=100)


@pytest.mark.parametrize("v", FIXTURE["vectors"], ids=lambda v: f"{v['amount']}F@{v['rate']}%")
def test_split_matches_pwa(v):
    assert split_of(v["amount"], v["rate"]) == Split(client=v["client"], gross=v["gross"], fee=v["fee"], tickets=v["tickets"])


def test_reference_examples():
    # 2 500 F à 10 % : client 250 F ; coût floor(2500 × 14 / 100) = 350 F → 35 tickets = 350 F ; Bakko 100 F.
    assert split_of(2500, 10) == Split(client=250, gross=350, fee=100, tickets=35)
    # Petit achat : au moins 1 ticket.
    assert split_of(100, 1) == Split(client=1, gross=10, fee=9, tickets=1)
    # Invariant : brut = part client + commission = tickets × 10 (quand la part client ne dépasse pas).
    for v in FIXTURE["vectors"]:
        s = split_of(v["amount"], v["rate"])
        assert s.gross == s.client + s.fee
        assert s.gross == max(s.tickets * 10, s.client)


def test_floor_cost_then_ceil_tickets_like_the_database():
    """
    La base (_split) et la PWA arrondissent le coût au franc inférieur AVANT de diviser
    par 10. La formule « ceil(M × (t+4) / 100 / 10) » diffère à la marge :
    1 001 F à 6 % → coût floor(100,1) = 100 F → 10 tickets (et non 11).
    """
    assert split_of(1001, 6).tickets == 10


def test_integers_only():
    s = split_of(12345, 7)
    assert all(type(x) is int for x in (s.client, s.gross, s.fee, s.tickets))
    with pytest.raises(TypeError):
        split_of(2500.0, 10)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        split_of(True, 10)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        cashback_of(2500, 10.5)  # type: ignore[arg-type]
    assert cashback_of(2550, 10) == 255


@pytest.mark.skipif(not (PWA_SOURCE.exists() and shutil.which("node")), reason="bakko-app ou node absent")
def test_live_parity_with_pwa_source(tmp_path):
    """Recalcule les vecteurs depuis le TypeScript actuel de la PWA : alerte si l'un des deux change."""
    out = subprocess.run(
        ["node", "--input-type=module", "-e",
         f"const m = await import({json.dumps(PWA_SOURCE.as_uri())});"
         "const r=[];for(const a of [100,1001,2500,2550,499999])for(const t of [1,6,10,30])r.push([a,t,m.splitOf(a,t)]);"
         "console.log(JSON.stringify(r))"],
        capture_output=True, text=True, timeout=60, check=True,
    )
    for amount, rate, ts in json.loads(out.stdout.strip().splitlines()[-1]):
        assert split_of(amount, rate) == Split(**ts)
