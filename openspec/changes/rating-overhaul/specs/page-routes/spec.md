## ADDED Requirements

### Requirement: Схема URL
Фронтенд SHALL использовать пути `/rating`, `/rating/formula`, `/events`, `/events/:eventId`, `/races/:raceId`, `/athletes/:athleteId`; поиск остаётся на `/`, админка не меняется.

#### Scenario: Новый путь
- **WHEN** пользователь открывает `/rating?sport=ski`
- **THEN** показывается рейтинг лыж

### Requirement: Редиректы со старых URL
Старые пути `/rating-view`, `/rating-formula`, `/events-view[/:id]`, `/races-view/:id`, `/athletes-view/:id` SHALL перенаправлять на новые с сохранением параметров и query.

#### Scenario: Старая закладка
- **WHEN** открыт `/athletes-view/42?x=1`
- **THEN** выполняется переход на `/athletes/42?x=1`, ответ 200 от SPA
