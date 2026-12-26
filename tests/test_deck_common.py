"""Deck common helpers and the deck assumptions register (add-only; the existing register is untouched)."""
import csv

from suryasetu.deck import common as C


def test_run_id_is_stable_and_input_sensitive():
    a, b = C.run_id("X", {"k": 1}), C.run_id("X", {"k": 1})
    assert a == b and a.startswith("X-") and len(a) == 14
    assert C.run_id("X", {"k": 2}) != a


def test_register_has_unique_ids_and_known_labels():
    rows = list(csv.DictReader(open(C.REGISTER, encoding="utf-8")))
    ids = [r[list(r)[0]] for r in rows]
    assert len(rows) >= 25 and len(ids) == len(set(ids))
    assert all(i.startswith("A-DK-") for i in ids)
    assert C.assumption("A-DK-BT-01")
    assert C.assumptions("A-DK-EV")


def test_deck_register_is_a_new_file():
    assert C.REGISTER.name == "ASSUMPTIONS_REGISTER_DECK.csv"
    assert (C.REGISTER.parent / "ASSUMPTIONS_REGISTER.csv").exists()
