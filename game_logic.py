import random
from typing import Optional

COLUMN_RANGES: list[tuple[int, int]] = [
    (1, 11),
    (12, 22),
    (23, 33),
    (34, 44),
    (45, 55),
    (56, 66),
    (67, 77),
    (78, 88),
    (89, 100),
]


def generate_lotto_card() -> list[list[Optional[int]]]:
    """9x3 o'lchamli, har bir qatorda 5 tadan, jami 15 ta (1-100) tasodifiy raqamli karta yaratadi."""
    col_counts = [1] * 9
    for _ in range(6):
        candidates = [c for c in range(9) if col_counts[c] < 3]
        col_counts[random.choice(candidates)] += 1

    card: list[list[Optional[int]]] = [[None] * 9 for _ in range(3)]
    row_counts = [0, 0, 0]

    # Avval 3 talik, keyin 2 talik, keyin 1 talik ustunlarni joylashtiramiz
    cols_ordered = list(range(9))
    random.shuffle(cols_ordered)
    cols_ordered.sort(key=lambda c: col_counts[c], reverse=True)

    for col in cols_ordered:
        count = col_counts[col]
        if count == 3:
            chosen_rows = [0, 1, 2]
        else:
            # Kam to'ldirilgan qatorlarni ustun qo'yamiz, shunda har bir qator aniq 5 ta bo'ladi
            available_rows = [r for r in range(3) if row_counts[r] < 5]
            random.shuffle(available_rows)
            available_rows.sort(key=lambda r: row_counts[r])
            chosen_rows = sorted(available_rows[:count])

        low, high = COLUMN_RANGES[col]
        nums = sorted(random.sample(range(low, high + 1), count))
        for r, num in zip(chosen_rows, nums):
            card[r][col] = num
            row_counts[r] += 1

    return card


def check_winning_row(
    card: list[list[Optional[int]]],
    marked: list[int],
) -> Optional[list[int]]:
    """Agar kartadagi biror qatorning barcha 5 ta raqami belgilangan bo'lsa, o'sha qatorni qaytaradi."""
    marked_set = set(marked)
    for row in card:
        row_nums = [n for n in row if n is not None]
        if len(row_nums) == 5 and all(n in marked_set for n in row_nums):
            return row_nums
    return None


def format_money(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " so'm"


def card_has_number(card: list[list[Optional[int]]], number: int) -> bool:
    return any(cell == number for row in card for cell in row)


def render_card_text(
    card: list[list[Optional[int]]],
    marked: list[int],
    pending_mark: Optional[int] = None,
) -> str:
    """9x3 kartani chiroyli jadval ko'rinishida matnga aylantiradi."""
    marked_set = set(marked)
    lines: list[str] = ["<pre>"]
    lines.append("┌" + "──┬" * 8 + "──┐")
    for r_idx, row in enumerate(card):
        cells: list[str] = []
        for cell in row:
            if cell is None:
                cells.append("  ")
            elif cell in marked_set:
                cells.append("✅")
            elif cell == pending_mark:
                cells.append("🟢")
            else:
                cells.append(f"{cell:>2}")
        lines.append("│" + "│".join(cells) + "│")
        if r_idx < 2:
            lines.append("├" + "──┼" * 8 + "──┤")
    lines.append("└" + "──┴" * 8 + "──┘")
    lines.append("</pre>")
    return "\n".join(lines)
