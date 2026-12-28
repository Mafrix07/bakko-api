"""Comptes et profils : SQL paramétré pour l'inscription, l'export et la suppression."""

from __future__ import annotations

import json

from typing import Protocol
from uuid import UUID

from apps.common.sql import Row, execute, fetch_all, fetch_one, fetch_value, require_transaction

PROFILE_COLUMNS = "p.first_name, p.neighborhood, p.member_no, p.referral_code, p.founder, p.created_at, u.phone"


class AccountRepository(Protocol):
    def get_or_create_user(self, phone: str) -> UUID: ...
    def first_name(self, user_id: UUID) -> str | None: ...
    def profile(self, user_id: UUID) -> Row | None: ...
    def neighborhood_exists(self, name: str) -> bool: ...
    def referrer_id(self, code: str) -> UUID | None: ...
    def lock_founder_seats(self) -> int: ...
    def create_profile(self, user_id: UUID, first_name: str, neighborhood: str, referred_by: UUID | None, founder: bool) -> Row: ...
    def update_profile(self, user_id: UUID, first_name: str, neighborhood: str) -> Row: ...
    def referrals(self, user_id: UUID) -> Row: ...
    def export(self, user_id: UUID) -> dict: ...
    def pending_payouts(self, user_id: UUID) -> int: ...
    def erase(self, user_id: UUID) -> None: ...


class PostgresAccountRepository:
    def get_or_create_user(self, phone):
        execute(
            "insert into users (id, phone, password, is_active, created_at, last_login)"
            " values (gen_random_uuid(), %s, '!', true, now(), null) on conflict (phone) do nothing",
            [phone],
        )
        return fetch_value("select id from users where phone = %s and is_active", [phone])

    def first_name(self, user_id):
        return fetch_value("select first_name from profiles where user_id = %s", [user_id])

    def profile(self, user_id):
        return fetch_one(f"select {PROFILE_COLUMNS} from profiles p join users u on u.id = p.user_id where p.user_id = %s", [user_id])

    def neighborhood_exists(self, name):
        # Sans référentiel chargé, tout quartier non vide est accepté.
        return bool(fetch_value(
            "select not exists(select 1 from neighborhoods) or exists(select 1 from neighborhoods where name = %s)", [name]
        ))

    def referrer_id(self, code):
        return fetch_value("select user_id from profiles where referral_code = %s", [code])

    def lock_founder_seats(self):
        require_transaction()
        execute("select pg_advisory_xact_lock(4242)")
        return int(fetch_value("select count(*) from profiles where founder"))

    def create_profile(self, user_id, first_name, neighborhood, referred_by, founder):
        require_transaction()
        member_no = int(fetch_value("select nextval('member_no_seq')"))
        prefix = _referral_prefix(first_name)
        execute(
            "insert into profiles (user_id, first_name, neighborhood, member_no, referral_code, referred_by_id, founder, created_at)"
            " values (%s, %s, %s, %s, %s, %s, %s, now())",
            [user_id, first_name, neighborhood, member_no, f"BAK-{prefix}{member_no}", referred_by, founder],
        )
        return self.profile(user_id)

    def update_profile(self, user_id, first_name, neighborhood):
        execute("update profiles set first_name = %s, neighborhood = %s where user_id = %s", [first_name, neighborhood, user_id])
        return self.profile(user_id)

    def referrals(self, user_id):
        return fetch_one(
            """
            select count(*)::int as invited,
                   count(*) filter (where exists (
                     select 1 from ledger l where l.user_id = p.user_id and l.kind in ('purchase', 'order') and l.status = 'validated'
                   ))::int as active
            from profiles p where p.referred_by_id = %s
            """,
            [user_id],
        ) or {"invited": 0, "active": 0}

    def export(self, user_id):
        """Tout ce que Bakko garde sur la personne, sans détail de facturation commerçant."""
        return {
            "profile": self.profile(user_id),
            "ledger": fetch_all(
                "select id, kind, merchant_id, amount, value, status, label, detail, created_at from ledger"
                " where user_id = %s order by created_at", [user_id]),
            "orders": [
                {**r, "lines": json.loads(r["lines"]) if isinstance(r["lines"], str) else r["lines"]}
                for r in fetch_all(
                    "select id, number, merchant_id, lines, subtotal, delivery_fee, total, cashback, mode, payment, address,"
                    " delivery_lat, delivery_lng, delivery_landmark, delivery_accuracy_m, status, created_at from orders where user_id = %s order by created_at", [user_id])
            ],
            "scans": fetch_all(
                "select id, merchant_id, amount, cashback, status, mode, scanned_at_device, created_at from scans"
                " where user_id = %s order by created_at", [user_id]),
            "favorites": [r["merchant_id"] for r in fetch_all("select merchant_id from favorites where user_id = %s", [user_id])],
            "notices": fetch_all(
                "select kind, title, body, read, created_at from notices where user_id = %s order by created_at", [user_id]),
        }

    def pending_payouts(self, user_id):
        return int(fetch_value(
            "select count(*) from ledger where user_id = %s and kind in ('redeem', 'withdraw') and status = 'pending'", [user_id]
        ))

    def erase(self, user_id):
        """
        Suppression (Loi n°2019-014) : données personnelles effacées ; les achats restent
        dans la comptabilité des boutiques, anonymisés. Rien ne sera plus facturé pour ce compte.
        """
        require_transaction()
        anon = "Client supprimé"
        # Achats pas encore facturés : abandonnés (la boutique ne paie rien).
        execute("update scans set status = 'refused', suspended_at = null where user_id = %s"
                " and status in ('pending', 'suspended_no_tickets')", [user_id])
        execute("update orders set status = 'cancelled', updated_at = now() where user_id = %s"
                " and status in ('sent', 'accepted', 'ready')", [user_id])
        execute("update orders set billing_status = 'void', suspended_at = null where user_id = %s"
                " and billing_status in ('pending', 'suspended_no_tickets')", [user_id])
        execute("update scans set user_id = null, customer_name = %s where user_id = %s", [anon, user_id])
        execute("update orders set user_id = null, customer_name = %s, customer_phone = null, address = null,"
                " delivery_lat = null, delivery_lng = null, delivery_landmark = null, delivery_accuracy_m = null"
                " where user_id = %s", [anon, user_id])
        for table in ("ledger", "notices", "favorites", "refresh_rotations"):
            execute(f"delete from {table} where user_id = %s", [user_id])  # noqa: S608 (nom de table fixe)
        execute("update profiles set referred_by_id = null where referred_by_id = %s", [user_id])
        execute("delete from profiles where user_id = %s", [user_id])
        phone = fetch_value("select phone from users where id = %s", [user_id])
        execute("delete from otp_challenges where phone = %s", [phone])
        # Sessions : tous les jetons de rafraîchissement sont révoqués avant l'effacement du compte.
        execute(
            "insert into token_blacklist_blacklistedtoken (token_id, blacklisted_at)"
            " select o.id, now() from token_blacklist_outstandingtoken o where o.user_id = %s"
            " on conflict (token_id) do nothing",
            [user_id],
        )
        # Le « SET NULL » de simplejwt n'existe que côté Django : on le fait ici, en SQL.
        execute("update token_blacklist_outstandingtoken set user_id = null where user_id = %s", [user_id])
        execute("delete from users where id = %s", [user_id])


def _referral_prefix(first_name: str) -> str:
    import unicodedata

    ascii_name = unicodedata.normalize("NFKD", first_name).encode("ascii", "ignore").decode()
    letters = "".join(c for c in ascii_name if c.isalpha()).upper()[:3]
    return letters.ljust(3, "X")
