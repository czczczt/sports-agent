"""План переклассификации на фейковом соединении; запись и пересчёт требуют PG и здесь не проверяются."""

from scripts.reclassify_triathlon import plan


class Con:
    def execute(self, sql):
        return self

    def fetchall(self):
        return [(1, "Полужелезная дистанция", "full", 90.0), (2, "Спринт", "sprint", None),
                (3, "Сириус", "half", None), (4, "Железная дистанция", None, None)]


def test_plan_lists_only_changed_races():
    assert plan(Con()) == [(1, "Полужелезная дистанция", "full", "half"), (3, "Сириус", "half", None),
                           (4, "Железная дистанция", None, "full")]
