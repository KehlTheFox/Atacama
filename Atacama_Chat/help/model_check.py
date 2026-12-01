
# HELP MODULE

# -------------------------------------------------
# При запуске выводит список доступных и активных моделей из llama server (LMStudio)
# -------------------------------------------------

import requests
import json

response = requests.get(
    "http://localhost:1234/api/v1/models"
)

print(json.dumps(
    response.json(),
    ensure_ascii=False,
    indent=2
))