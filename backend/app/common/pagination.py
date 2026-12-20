import math


def parse_pagination_args(args: dict, default_per_page: int = 20, max_per_page: int = 100) -> tuple[int, int]:
    try:
        page = max(1, int(args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = int(args.get("per_page", default_per_page))
        per_page = max(1, min(per_page, max_per_page))
    except (TypeError, ValueError):
        per_page = default_per_page
    return page, per_page


def build_pagination_meta(page: int, per_page: int, total: int) -> dict:
    pages = math.ceil(total / per_page) if total > 0 else 0
    return {
        "page": page,
        "per_page": per_page,
        "total": total,
        "pages": pages,
    }
