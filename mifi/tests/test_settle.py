"""Тесты плана расчёта (settle-up): написаны по спеке ДО реализации (red).

Источник ожиданий — docs/specs/settle-up.md:
сценарии 4.1–4.4, инварианты (раздел 6), граничные случаи (раздел 7).
Оракул минимальности — полный перебор разбиений ненулевых балансов
на нулевые подгруппы (спека: группы <= 7 человек).
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from skinemsya.balance import compute_balances
from skinemsya.cli import main
from skinemsya.money import parse_rub
from skinemsya.settle import Transfer, settle
from skinemsya.storage import load_group

KARELIA = Path(__file__).resolve().parent.parent / "examples" / "karelia.json"


def plan_as_multiset(transfers: list[Transfer]) -> set[tuple[str, str, int]]:
    """План без учёта порядка строк: порядок канонический, но сравниваем как множество."""
    return {(t.from_person, t.to_person, t.amount) for t in transfers}


def apply_plan(balances: dict[str, int], transfers: list[Transfer]) -> dict[str, int]:
    """Считает, что будет с балансами после применения плана (получено - отправлено)."""
    net = dict.fromkeys(balances, 0)
    for t in transfers:
        net[t.from_person] -= t.amount
        net[t.to_person] += t.amount
    return net


def oracle_min_transfers(balances: dict[str, int]) -> int:
    """Минимально возможное число переводов (оракул).

    Каждый участник с ненулевым балансом обязан попасть хотя бы в один перевод,
    а компонент переводов должен закрываться на нулевую сумму. Поэтому
    минимум = (число ненулевых балансов) - (максимум нулевых подгрупп
    в разбиении участников).
    """
    values = tuple(v for v in balances.values() if v != 0)

    @cache
    def max_zero_groups(tail: tuple[int, ...]) -> int:
        if not tail:
            return 0
        head, rest = tail[0], tail[1:]
        best = 0
        for mask in range(1 << len(rest)):
            subtotal = head
            remainder = []
            for i, value in enumerate(rest):
                if mask & (1 << i):
                    subtotal += value
                else:
                    remainder.append(value)
            if subtotal == 0:
                best = max(best, 1 + max_zero_groups(tuple(remainder)))
        return best

    return len(values) - max_zero_groups(values)


# --- Сценарии спеки (4.1–4.4) ---------------------------------------------------------


def test_settle_simple_case():
    # Сценарий 4.1: два должника — одному кредитору, минимальный план уникален.
    balances = {"Аня": 60000, "Боря": -25000, "Вика": -35000}
    transfers = settle(balances)
    assert len(transfers) == 2
    assert plan_as_multiset(transfers) == {("Боря", "Аня", 25000), ("Вика", "Аня", 35000)}
    assert apply_plan(balances, transfers) == balances


def test_settle_kopeck_remainder():
    # Сценарий 4.2: балансы issue #1 после фикса остатка копейки.
    balances = {"Аня": 66666, "Боря": -33333, "Вика": -33333}
    transfers = settle(balances)
    assert len(transfers) == 2
    assert plan_as_multiset(transfers) == {("Боря", "Аня", 33333), ("Вика", "Аня", 33333)}
    assert apply_plan(balances, transfers) == balances


def test_settle_karelia_is_four_minimum_transfers():
    # Сценарий 4.3: examples/karelia.json. Минимум — 4 перевода; сам план не уникален,
    # поэтому проверяем количество и закрытие балансов, а не конкретные строки.
    balances = compute_balances(load_group(KARELIA))
    assert balances == {
        "Аня": 700000,
        "Боря": 200000,
        "Вика": 200000,
        "Гоша": -400000,
        "Дима": -400000,
        "Егор": -300000,
    }
    transfers = settle(balances)
    assert len(transfers) == 4
    assert apply_plan(balances, transfers) == balances


def test_settle_nothing_to_do():
    # Сценарий 4.4: пусто или все нули -> пустой список, не ошибка.
    assert settle({}) == []
    assert settle({"Аня": 0, "Боря": 0}) == []


def test_settle_rejects_nonzero_sum():
    # Спека 5.3: sum(balances) != 0 -> ValueError с фактической суммой в тексте.
    with pytest.raises(ValueError, match="100"):
        settle({"Аня": 100})


# --- Property-тесты инвариантов (раздел 6 спеки) ---------------------------------------


@st.composite
def balance_dicts(draw):
    """Балансы, всегда суммой в 0: имена p0..p6, суммы маленькие (доменные единицы)."""
    n = draw(st.integers(min_value=1, max_value=7))
    values = [draw(st.integers(-6, 6)) for _ in range(n - 1)]
    values.append(-sum(values))  # последний участник гарантирует сумма == 0
    return {f"p{i}": value for i, value in enumerate(values)}


@given(balance_dicts())
@settings(max_examples=100, deadline=None)
def test_invariant_balances_close(balances):
    transfers = settle(balances)
    assert apply_plan(balances, transfers) == balances


@given(balance_dicts())
@settings(max_examples=100, deadline=None)
def test_invariant_transfers_are_valid(balances):
    for t in settle(balances):
        assert isinstance(t, Transfer)
        assert t.amount > 0
        assert t.from_person != t.to_person
        assert t.from_person in balances
        assert t.to_person in balances
        # нулевой баланс не порождает переводов (спека, не-цели и 5.2)
        assert balances[t.from_person] != 0
        assert balances[t.to_person] != 0


@given(balance_dicts())
@settings(max_examples=100, deadline=None)
def test_invariant_deterministic(balances):
    assert settle(balances) == settle(balances)


@given(balance_dicts())
@settings(max_examples=50, deadline=None)
def test_invariant_minimum_number_of_transfers(balances):
    # Спека 4.3/9: строго минимальное число переводов, оракул — полный перебор <= 7.
    assert len(settle(balances)) == oracle_min_transfers(balances)


# --- CLI (спека 5.2) -------------------------------------------------------------------


def test_cli_settle_prints_two_transfers(tmp_path, capsys):
    group_file = tmp_path / "group.json"

    def run(*args):
        return main(["--file", str(group_file), *args])

    assert run("init", "Карелия") == 0
    assert run("member", "add", "Аня", "Боря", "Вика") == 0
    assert run("expense", "add", "--payer", "Аня", "--amount", "1000", "--desc", "Пицца") == 0
    capsys.readouterr()

    assert run("settle") == 0
    out_lines = {line for line in capsys.readouterr().out.splitlines() if line.strip()}
    assert out_lines == {"Боря -> Аня: 333.33 ₽", "Вика -> Аня: 333.33 ₽"}


def test_cli_settle_reports_nothing_to_do(tmp_path, capsys):
    group_file = tmp_path / "group.json"

    def run(*args):
        return main(["--file", str(group_file), *args])

    assert run("init", "Карелия") == 0
    assert run("member", "add", "Аня", "Боря") == 0
    capsys.readouterr()

    assert run("settle") == 0
    assert "переводов не нужно" in capsys.readouterr().out


def test_cli_settle_karelia_plan(capsys):
    assert main(["--file", str(KARELIA), "settle"]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 4

    # каждая строка: "<from> -> <to>: <amount>"; применяем план к балансам группы:
    # должник уменьшает свой долг (+=), кредитор уменьшает, что ему должны (-=)
    balances = compute_balances(load_group(KARELIA))
    for line in lines:
        left, amount_text = line.rsplit(": ", 1)
        frm, to = (part.strip() for part in left.split("->"))
        amount = parse_rub(amount_text.replace(" ", ""))
        balances[frm] += amount
        balances[to] -= amount
    assert set(balances.values()) == {0}
