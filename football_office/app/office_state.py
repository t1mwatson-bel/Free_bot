"""События для будущего декоративного офиса."""

AGENTS = [
    {"id": "scanner", "name": "Сканер", "role": "Поиск просадок"},
    {"id": "selector", "name": "Селекционер", "role": "Проверка условий стратегии"},
    {"id": "live", "name": "Наблюдатель", "role": "Счёт и голы через Live JSON"},
    {"id": "accountant", "name": "Бухгалтер", "role": "Статистика и виртуальный банк"},
    {"id": "manager", "name": "Менеджер", "role": "Сводка работы офиса"},
]


def office_roster():
    return AGENTS
