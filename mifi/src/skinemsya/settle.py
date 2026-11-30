"""План расчёта: минимальный список переводов по балансам группы.

Алгоритм — точный ДП по подмножествам (максимум нулевых подгрупп),
см. docs/adr/0002-settle-algorithm.md.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Transfer:
    """Перевод: кто платит, кому и сколько (в копейках, > 0)."""

    from_person: str
    to_person: str
    amount: int


def settle(balances: dict[str, int]) -> list[Transfer]:
    """Строит минимальный план переводов по балансам.

    balances: имя -> баланс в копейках (сколько группа должна человеку);
    сумма балансов должна быть 0. Возвращает список Transfer, полностью
    закрывающий балансы, в каноническом детерминированном порядке.
    """
    total = sum(balances.values())
    if total != 0:
        raise ValueError(f"Сумма балансов должна быть 0, а получилась {total}")
    names = sorted(name for name, value in balances.items() if value != 0)
    if not names:
        return []
    values = [balances[name] for name in names]

    transfers: list[Transfer] = []
    for group in _optimal_groups(values):
        members = [names[i] for i in range(len(names)) if group & (1 << i)]
        transfers.extend(_settle_group({name: balances[name] for name in members}, members))
    transfers.sort(key=lambda t: (t.from_person, t.to_person, t.amount))
    return transfers


def _optimal_groups(values: list[int]) -> list[int]:
    """Максимальное разбиение ненулевых балансов на нулевые подгруппы.

    Возвращает список масок участников (по одному маску на подгруппу).
    Детерминизм: подмножества перебираются по возрастанию маски, при равенстве
    побеждает первое найденное (точность числа подгрупп не зависит от порядка).
    """
    n = len(values)
    size = 1 << n
    subset_sum = [0] * size
    for mask in range(1, size):
        low = mask & -mask
        subset_sum[mask] = subset_sum[mask ^ low] + values[low.bit_length() - 1]
    zero_masks = [m for m in range(1, size) if subset_sum[m] == 0]

    dp = [-1] * size  # dp[mask] = максимум подгрупп в разбиении mask
    choice = [0] * size
    dp[0] = 0
    for mask in range(1, size):
        best = -1
        best_group = 0
        for group in zero_masks:
            if group & mask == group and dp[mask ^ group] >= 0:
                if dp[mask ^ group] + 1 > best:
                    best = dp[mask ^ group] + 1
                    best_group = group
        dp[mask] = best
        choice[mask] = best_group

    # Реконструкция от полного маски: каждый достигнутый масок имеет choice != 0,
    # поэтому цикл заканчивается на маске 0.
    groups = []
    mask = size - 1
    while mask:
        groups.append(choice[mask])
        mask ^= choice[mask]
    return groups


def _settle_group(targets: dict[str, int], members: list[str]) -> list[Transfer]:
    """Закрывает одну нулевую подгруппу ровно len(members) - 1 переводами.

    members отсортированы по имени. Схема «должники платят кредиторам
    напрямую» даёт ровно len(members) - 1 переводов для неразложимой
    подгруппы; если результат иной — цепочка (гарантированно столько же).
    """
    direct = _direct(targets, members)
    if len(direct) == len(members) - 1:
        return direct
    return _chain(targets, members)


def _direct(targets: dict[str, int], members: list[str]) -> list[Transfer]:
    """Каждый должник платит кредиторам в именинном порядке, пока не рассчитается."""
    credit = {name: targets[name] for name in members if targets[name] > 0}
    transfers = []
    for debtor in (name for name in members if targets[name] < 0):
        owe = -targets[debtor]
        for creditor in credit:
            if owe == 0:
                break
            rest = credit[creditor]
            if rest == 0:
                continue
            pay = min(owe, rest)
            transfers.append(Transfer(debtor, creditor, pay))
            owe -= pay
            credit[creditor] = rest - pay
    return transfers


def _chain(targets: dict[str, int], members: list[str]) -> list[Transfer]:
    """Цепочка: каждый участник в именинном порядке гасит остаток следующим.

    Балансы неразложимой подгруппы не имеют нулевого префикса, поэтому
    все суммы переводов строго положительны.
    """
    transfers = []
    prefix = 0
    for i in range(len(members) - 1):
        prefix += targets[members[i]]
        if prefix < 0:
            transfers.append(Transfer(members[i], members[i + 1], -prefix))
        elif prefix > 0:
            transfers.append(Transfer(members[i + 1], members[i], prefix))
    return transfers
