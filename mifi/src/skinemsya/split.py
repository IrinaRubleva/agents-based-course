"""Как делится одна трата между участниками."""

from __future__ import annotations

from collections.abc import Sequence


def split_equally(amount: int, participants: Sequence[str]) -> dict[str, int]:
    """Делит сумму (в копейках) поровну между участниками.

    Возвращает словарь «участник -> его доля в копейках».
    Остаток amount % n (в копейках) распределяется по +1 первыми
    участниками в порядке ``participants``. Сумма долей всегда равна amount.
    """
    if not participants:
        raise ValueError("Нельзя разделить трату на ноль участников")
    n = len(participants)
    share, remainder = divmod(amount, n)
    return {
        person: share + (1 if i < remainder else 0)
        for i, person in enumerate(participants)
    }
