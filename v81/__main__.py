import json

from .cli import main

if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
