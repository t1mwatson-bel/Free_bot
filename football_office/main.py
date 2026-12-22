import json
from pathlib import Path
from app.storage import Storage
from app.office_state import office_roster


def main():
    config_path = Path("config/settings.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    storage = Storage(config["database"])
    print("FOOTBALL OFFICE — каркас создан")
    print("База данных:", config["database"])
    print("Автоматический сбор данных:", "ВКЛ" if config["collector"]["enabled"] else "ВЫКЛ")
    print("Автоматические ставки:", "ВКЛ" if config["strategy"]["automatic_betting_enabled"] else "ВЫКЛ")
    print("Виртуальные сотрудники:")
    for agent in office_roster():
        print(f" - {agent['name']}: {agent['role']}")
    print("Подключение реального источника коэффициентов будет включено после проверки его формата.")


if __name__ == "__main__":
    main()
