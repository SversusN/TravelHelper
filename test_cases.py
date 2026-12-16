import pandas as pd
import json
import requests
import re
import os

# Загрузка CSV
df = pd.read_csv("issues.csv", sep="\t")

# Путь к выходному файлу
output_file = "test_cases_output.csv"

# Флаг: существует ли файл уже (чтобы не дублировать заголовок)
file_exists = os.path.isfile(output_file)

for index, task in df.iterrows():
    task_id = task["id"]
    theme = task["Тема"]
    description = task["Описание"]

    # Пропускаем, если нет темы или описания
    if not pd.notna(theme) or not pd.notna(description):
        continue

    # Формируем промпт
    prompt = f"""
Тема задачи: {theme}

Описание:
{description}

На основе этой задачи, сформируй 3-4 тест-кейса, которые помогут проверить задачу на основании ее контекста для веб приложения.
Опиши:
- Название тест-кейса
- Шаги
- Ожидаемый результат

Ответ выдай в формате JSON. Шаги не оборачивай в массив, строкой с номерами:

  {{
    "ID задачи": {task_id},
    "Название теста": "...",
    "Описание тест-кейса": "...",
    "Ожидаемый результат": "..."
  }}

"""

    # Подготовка данных для запроса
    payload = {
        "model": "gemini-2.5-flash-lite",
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3
    }

    # Отправка запроса
    response = requests.post(
        "http://195.133.39.82:8080/v1/chat/completions",
        headers={"Content-Type": "application/json"},
        json=payload
    )

    # Проверка статуса
    if response.status_code != 200:
        print(f"Ошибка для задачи {task_id}: {response.status_code}, {response.text}")
        continue

    # Извлечение ответа
    data = response.json()
    content = data['choices'][0]['message']['content']

    # Убираем markdown-обертку
    content = re.sub(r'^```json\s*', '', content, flags=re.DOTALL)
    content = re.sub(r'\s*```$', '', content, flags=re.DOTALL)

    # Парсим JSON из ответа
    try:
        test_cases = json.loads(content)

        # Убедимся, что test_cases - это список (иногда модель может вернуть один объект)
        if isinstance(test_cases, dict):
            test_cases = [test_cases]

        # Преобразуем в DataFrame и сразу сохраняем по одному
        for test_case in test_cases:
            df_case = pd.DataFrame([test_case])
            df_case.to_csv(
                output_file,
                mode='a',
                index=False,
                header=not file_exists,
                encoding='utf-8-sig'
            )
            file_exists = True  # после первой записи заголовок больше не нужен

    except json.JSONDecodeError:
        print(f"Ошибка парсинга JSON для задачи {task_id}. Ответ LLM: {content}")
        continue

print("Все тест-кейсы сохранены в test_cases_output.csv")
