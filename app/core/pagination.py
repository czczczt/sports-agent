from fastapi import Response

TOTAL_COUNT_HEADER = "X-Total-Count"

PAGE_HEADERS_RESPONSES = {
    200: {
        "headers": {
            TOTAL_COUNT_HEADER: {
                "description": "Общее число записей по фильтру без учёта limit и offset",
                "schema": {"type": "integer"},
            },
            "X-Limit": {"description": "Применённый limit", "schema": {"type": "integer"}},
            "X-Offset": {"description": "Применённый offset", "schema": {"type": "integer"}},
        }
    }
}


def set_page_headers(response: Response, total: int, limit: int, offset: int) -> None:
    """Проставляет X-Total-Count, X-Limit и X-Offset; тело ответа остаётся списком."""
    response.headers[TOTAL_COUNT_HEADER] = str(total)
    response.headers["X-Limit"] = str(limit)
    response.headers["X-Offset"] = str(offset)
