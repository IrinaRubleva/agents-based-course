"""Замеры для ADR-0002: жадный vs точный алгоритм на случайных группах (n = 10..20).

Запуск из корня репозитория (без внешних зависимостей):

    python scripts/bench_settle.py

Случайные группы: n участников, 3..2n случайных трат. Два генератора:
1) случайные подмножества участников; 2) каждая трата делится поровну на всех
(структурированные балансы, как в examples/karelia.json). Балансы считаются
так же, как в compute_balances, остаток копейки уходит первым участникам
(как в split_equally после issue #1). Генератор детерминирован (seed=0),
замеры воспроизводимы.
"""

from __future__ import annotations

import random
import time

SEED = 0
REPEATS = 10


def random_balances(n: int, rng: random.Random) -> dict[str, int]:
    """Случайная группа: участники + случайные траты -> балансы (сумма 0)."""
    members = [f"p{i}" for i in range(n)]
    balances = dict.fromkeys(members, 0)
    for _ in range(rng.randint(3, 2 * n)):
        payer = rng.choice(members)
        amount = rng.randint(100, 5000) * 100  # 100..5000 руб. в копейках
        participants = rng.sample(members, rng.randint(1, n))
        share, remainder = divmod(amount, len(participants))
        for i, person in enumerate(participants):
            balances[person] -= share + (1 if i < remainder else 0)
        balances[payer] += amount
    return balances


def uniform_split_balances(n: int, rng: random.Random) -> dict[str, int]:
    """Структурированная группа: каждая трата делится поровну на ВСЕХ участников.

    Балансы «кластеризуются» вокруг кратных сумм — как в реальной поездке
    (пример examples/karelia.json). Здесь чаще встречаются нулевые подгруппы.
    """
    members = [f"p{i}" for i in range(n)]
    balances = dict.fromkeys(members, 0)
    for _ in range(rng.randint(3, 2 * n)):
        payer = rng.choice(members)
        amount = rng.randint(100, 5000) * 100
        share, remainder = divmod(amount, n)
        for i, person in enumerate(members):
            balances[person] -= share + (1 if i < remainder else 0)
        balances[payer] += amount
    return balances


def greedy_count(balances: dict[str, int]) -> int:
    """Жадный: максимальный должник -> максимальный кредитор, пока не рассчитались.

    После каждого списания списки пересортировываются: значение максимума
    уменьшилось и могло перестать быть последним (ревью поймало этот баг).
    """
    credit = sorted((v, p) for p, v in balances.items() if v > 0)
    debit = sorted((-v, p) for p, v in balances.items() if v < 0)
    transfers = 0
    while credit and debit:
        c, cp = credit[-1]
        d, dp = debit[-1]
        transfers += 1
        if c == d:
            credit.pop()
            debit.pop()
        elif c > d:
            credit[-1] = (c - d, cp)
            credit.sort()
            debit.pop()
        else:
            credit.pop()
            debit[-1] = (d - c, dp)
            debit.sort()
    return transfers


def exact_count(balances: dict[str, int]) -> tuple[int, int]:
    """Точный (ДП по подмножествам): минимум = n - максимум нулевых подгрупп.

    Возвращает (минимум переводов, число нулевых подмножеств).
    """
    values = [v for v in balances.values() if v != 0]
    n = len(values)
    if n == 0:
        return 0, 0
    size = 1 << n
    subset_sum = [0] * size
    for mask in range(1, size):
        low = mask & -mask
        subset_sum[mask] = subset_sum[mask ^ low] + values[low.bit_length() - 1]
    zero_masks = [m for m in range(1, size) if subset_sum[m] == 0]

    dp = [-1] * size
    dp[0] = 0
    for mask in range(1, size):
        best = -1
        for group in zero_masks:
            if group & mask == group and dp[mask ^ group] >= 0:
                best = max(best, dp[mask ^ group] + 1)
        dp[mask] = best
    return n - dp[size - 1], len(zero_masks)


def run_table(title: str, generator) -> None:
    print(f"\n{title}")
    print("| n | жадный, мс | точный, мс | жадный > минимум, случаев | нулевых подмножеств |")
    print("|---:|---:|---:|---:|---:|")
    for n in range(10, 21):
        rng = random.Random(SEED + n)
        g_times, e_times, worse, zeros = [], [], 0, []
        for _ in range(REPEATS):
            balances = generator(n, rng)

            t0 = time.perf_counter()
            g = greedy_count(balances)
            g_times.append((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            e, z = exact_count(balances)
            e_times.append((time.perf_counter() - t0) * 1000)

            worse += g > e
            zeros.append(z)
        print(
            f"| {n} | {max(g_times):.1f} | {max(e_times):.1f} "
            f"| {worse}/{REPEATS} | {min(zeros)}..{max(zeros)} |"
        )


def main() -> None:
    print(f"seed={SEED}, повторов на каждое n: {REPEATS}")
    run_table("Случайные траты (случайные подмножества участников):", random_balances)
    run_table("Структурированные траты (каждая делится поровну на всех):", uniform_split_balances)


if __name__ == "__main__":
    main()
