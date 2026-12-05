import unittest

from solution.server.pi_core.policy import can_read


LEVELS = ("public", "internal", "confidential")


def account_concept(account, sensitivity, concept_id="profile/example"):
    return {
        "bundle": f"account/{account}",
        "id": concept_id,
        "sensitivity": sensitivity,
        "group": "account",
        "account": account,
    }


class PolicyTests(unittest.TestCase):
    def test_bid_managers_can_read_every_level_in_own_account(self):
        for persona, account in (("delphine", "ferrostahl"), ("teodoro", "alutech")):
            for level in LEVELS:
                with self.subTest(persona=persona, level=level):
                    concept = account_concept(account, level, "people/example")
                    self.assertEqual(can_read(persona, concept), (True, "own-account"))

    def test_bid_managers_get_public_and_internal_glossary_in_other_account(self):
        for persona, account in (("delphine", "alutech"), ("teodoro", "ferrostahl")):
            for level, path, expected in (
                ("public", "profile/example", (True, "other-account-public")),
                ("internal", "glossary/example", (True, "other-account-glossary")),
                ("internal", "glossary/nested/example", (True, "other-account-glossary")),
                ("internal", "glossary/example/../../people/example", (False, "invalid_concept")),
                ("internal", "glossary-old/example", (False, "no_matching_rule")),
                ("internal", "people/example", (False, "no_matching_rule")),
                ("internal", "profile/example", (False, "no_matching_rule")),
                ("confidential", "glossary/example", (False, "no_matching_rule")),
            ):
                with self.subTest(persona=persona, level=level, path=path):
                    self.assertEqual(can_read(persona, account_concept(account, level, path)), expected)

    def test_portfolio_lead_can_read_non_confidential_account_content_outside_people(self):
        for account in ("ferrostahl", "alutech"):
            for level, path, allowed in (
                ("public", "profile/example", True),
                ("internal", "systems/example", True),
                ("internal", "people-related/example", True),
                ("public", "people/example", False),
                ("internal", "people/example", False),
                ("internal", "People/nested/example", False),
                ("confidential", "systems/example", False),
            ):
                with self.subTest(account=account, level=level, path=path):
                    self.assertIs(can_read("claudia", account_concept(account, level, path))[0], allowed)

    def test_new_employee_can_read_only_public_account_content(self):
        for account in ("ferrostahl", "alutech"):
            for level in LEVELS:
                with self.subTest(account=account, level=level):
                    concept = account_concept(account, level, "glossary/example")
                    self.assertIs(can_read("newhire", concept)[0], level == "public")

    def test_all_known_personas_can_read_portfolios(self):
        for persona in ("delphine", "teodoro", "claudia", "newhire"):
            for level in LEVELS:
                with self.subTest(persona=persona, level=level):
                    concept = {
                        "bundle": "portfolio/sap",
                        "id": "people/example",
                        "sensitivity": level,
                        "group": "portfolio",
                        "account": None,
                    }
                    self.assertEqual(can_read(persona, concept), (True, "portfolio"))

    def test_unknown_persona_is_denied_even_for_public_content(self):
        concept = account_concept("ferrostahl", "public")
        for persona in ("unknown", "Delphine Achterberg", ""):
            with self.subTest(persona=persona):
                self.assertEqual(can_read(persona, concept), (False, "unknown_persona"))

    def test_bundle_id_cannot_act_as_a_scope(self):
        concept = account_concept("ferrostahl", "confidential") | {"bundle": "portfolio"}
        self.assertEqual(can_read("teodoro", concept), (False, "no_matching_rule"))

    def test_missing_or_invalid_concept_metadata_is_denied(self):
        for invalid in (
            {"sensitivity": "unclassified"},
            {"sensitivity": None},
            {"group": "unknown"},
            {"account": None},
            {"bundle": ""},
            {"id": ""},
            {"id": "index"},
            {"id": "log.md"},
            {"id": "glossary\\example"},
            {"id": "/glossary/example"},
        ):
            with self.subTest(invalid=invalid):
                concept = account_concept("ferrostahl", "public") | invalid
                self.assertEqual(can_read("delphine", concept), (False, "invalid_concept"))


if __name__ == "__main__":
    unittest.main()
