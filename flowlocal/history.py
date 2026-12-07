from datetime import datetime

from .config import DATA_DIR, read_json, write_json

MAX_ITEMS = 300


class History:
    """Historique local des dictées, stocké uniquement sur cet ordinateur."""

    def __init__(self):
        self.path = DATA_DIR / "history.json"
        items = read_json(self.path, [])
        self.items = items if isinstance(items, list) else []

    def add(self, text, seconds, words):
        self.items.insert(0, {"t": datetime.now().isoformat(timespec="seconds"), "text": text,
                              "s": round(seconds, 2), "w": words})
        del self.items[MAX_ITEMS:]
        self._save()

    def clear(self):
        self.items = []
        self._save()

    def _save(self):
        write_json(self.path, self.items)

    def today(self):
        day = datetime.now().date().isoformat()
        return [i for i in self.items if i["t"].startswith(day)]

    def stats(self):
        today = self.today()
        words = sum(i["w"] for i in today)
        avg = sum(i["s"] for i in today) / len(today) if today else 0.0
        return words, len(today), avg
