import pytest

from skinemsya.split import split_equally


def test_split_between_two():
    assert split_equally(100_00, ["Аня", "Боря"]) == {"Аня": 50_00, "Боря": 50_00}


def test_split_single_participant_pays_all():
    assert split_equally(777_77, ["Аня"]) == {"Аня": 777_77}


def test_split_requires_participants():
    with pytest.raises(ValueError):
        split_equally(100, [])


def test_split_remainder_is_distributed_deterministically():
    # Issue #1: 1000.00 ₽ / 3 = 333.33 ₽ и 1 копейка остатка.
    # Остаток отдаём первым участникам в порядке participants.
    shares = split_equally(1000_00, ["Аня", "Боря", "Вика"])
    assert shares == {"Аня": 333_34, "Боря": 333_33, "Вика": 333_33}
    assert sum(shares.values()) == 1000_00
