import time
from threading import Thread

import requests

SECONDS_BETWEEN_VISITS = 600  # Render's free plan sleeps after 15 minutes without a visit


def keep_awake(address: str) -> None:
    Thread(target=visit_forever, args=(f"{address}/static/site.css",), daemon=True).start()


def visit_forever(page: str) -> None:
    while True:
        time.sleep(SECONDS_BETWEEN_VISITS)
        try:
            requests.get(page, timeout=60)
        except requests.RequestException as error:
            print(f"Couldn't visit {page}: {error}")
