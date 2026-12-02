"""间隔重复算法：Anki 风格的 SM-2 变体。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

GRADES = {
    "again": 0,   # 忘记
    "hard": 3,    # 困难
    "good": 4,    # 一般
    "easy": 5,    # 容易
}

MAX_INTERVAL = 365


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def schedule(current: dict | None, grade: str) -> dict:
    """根据当前复习状态与本次评级，返回新的复习状态。"""
    quality = GRADES.get(grade, 4)
    ease = float((current or {}).get("ease") or 2.5)
    interval = int((current or {}).get("interval") or 0)
    repetitions = int((current or {}).get("repetitions") or 0)
    lapses = int((current or {}).get("lapses") or 0)

    today = date.today()

    if grade == "again":
        repetitions = 0
        interval = 0
        lapses += 1
        ease = _clamp(ease - 0.2, 1.3, 3.2)
        due = today
    elif grade == "hard":
        interval = max(1, round(interval * 1.2)) if repetitions else 1
        repetitions += 1
        ease = _clamp(ease - 0.15, 1.3, 3.2)
        due = today + timedelta(days=interval)
    elif grade == "easy":
        interval = max(4, round(interval * ease * 1.3)) if repetitions else 4
        repetitions += 1
        ease = _clamp(ease + 0.15, 1.3, 3.2)
        due = today + timedelta(days=interval)
    else:  # good
        if repetitions == 0:
            interval = 1
        elif repetitions == 1:
            interval = 3
        else:
            interval = max(1, round(interval * ease))
        repetitions += 1
        due = today + timedelta(days=interval)

    interval = min(interval, MAX_INTERVAL)
    return {
        "ease": round(ease, 3),
        "interval": interval,
        "repetitions": repetitions,
        "lapses": lapses,
        "due_date": due.strftime("%Y-%m-%d"),
        "last_review": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
