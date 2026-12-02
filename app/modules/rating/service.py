from typing import Any


class RatingService:
    def __init__(self, repository):
        self.repository = repository

    async def page(
        self,
        sport: str = "run",
        as_of: Any = None,
        gender: str | None = None,
        search: str | None = None,
        limit: int = 100,
        athlete_id: int | None = None,
        age_from: int | None = None,
        age_to: int | None = None,
        employee: str = "all",
        window: tuple[Any, Any] | None = None,
    ):
        filters = {"age_from": age_from, "age_to": age_to, "employee": employee, "window": window}
        page = await self.repository.get_rating_page(
            sport=sport, as_of=as_of, gender=gender, search=search, limit=limit, **filters
        )
        page["me_row"] = (
            await self.repository.get_rating_me_row(athlete_id, gender, sport=sport, as_of=as_of, **filters)
            if athlete_id
            else None
        )
        return page

    async def norms(self):
        return await self.repository.get_rating_norms()
