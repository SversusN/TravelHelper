import requests
from bs4 import BeautifulSoup
import time
from urllib.parse import urljoin, urlparse
import os
from datetime import datetime

# Папка для сохранения файлов
OUTPUT_DIR = "murmansk_pages"

# Заголовки, чтобы не выглядеть как бот
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}

# Список URL для обработки
URLS = [
    "https://murmansk.travel/memo",
    "https://murmansk.travel/places/?",  # будет перебирать от 1 до 300
    "https://murmansk.travel/routes/153",
    "https://murmansk.travel/routes/154",
    "https://murmansk.travel/routes/155",
    "https://murmansk.travel/routes/156",
    "https://murmansk.travel/routes/157",
    "https://murmansk.travel/routes/158",
    "https://murmansk.travel/routes/159",
    "https://murmansk.travel/routes/160",
    "https://murmansk.travel/routes/161",
    "https://murmansk.travel/routes/162",
    "https://murmansk.travel/routes/163",
    "https://murmansk.travel/routes/164",
    "https://murmansk.travel/routes/165",
    "https://murmansk.travel/routes/166",
    "https://murmansk.travel/routes/167",
    "https://murmansk.travel/routes/168",
    "https://murmansk.travel/routes/169",
    "https://murmansk.travel/routes/170",
    "https://murmansk.travel/routes/171",
    "https://murmansk.travel/routes/172",
    "https://murmansk.travel/routes/173",
    "https://murmansk.travel/routes/174",
    "https://murmansk.travel/routes/175",
    "https://murmansk.travel/routes/176",
    "https://murmansk.travel/routes/177",
    "https://murmansk.travel/routes/178",
    "https://murmansk.travel/routes/179",
    "https://murmansk.travel/routes/180",
    "https://murmansk.travel/routes/181",
    "https://murmansk.travel/routes/182",
    "https://murmansk.travel/routes/183",
    "https://murmansk.travel/routes/184",
    "https://murmansk.travel/routes/185",
    "https://murmansk.travel/routes/186",
    "https://murmansk.travel/routes/187",
    "https://murmansk.travel/routes/188",
    "https://murmansk.travel/routes/189",
    "https://murmansk.travel/routes/190",
    "https://murmansk.travel/routes/191",
    "https://murmansk.travel/routes/192",
    "https://murmansk.travel/routes/193",
    "https://murmansk.travel/routes/194",
    "https://murmansk.travel/routes/195",
    "https://murmansk.travel/routes/196",
    "https://murmansk.travel/routes/197",
    "https://murmansk.travel/routes/198",
    "https://murmansk.travel/routes/199",
    "https://murmansk.travel/routes/200",
    "https://murmansk.travel/municipality/murmansk",
    "https://murmansk.travel/municipality/apatity",
    "https://murmansk.travel/municipality/kandalaksha",
    "https://murmansk.travel/municipality/kirovsk",
    "https://murmansk.travel/municipality/kovdor",
    "https://murmansk.travel/municipality/kolskiy-okrug",
    "https://murmansk.travel/municipality/lovozero",
    "https://murmansk.travel/municipality/monchegorsk",
    "https://murmansk.travel/municipality/olenegorsk",
    "https://murmansk.travel/municipality/pechenga",
    "https://murmansk.travel/municipality/polyarnye-zori",
    "https://murmansk.travel/municipality/terskiy-rayon",
    "https://murmansk.travel/municipality/severomorsk",
    "https://murmansk.travel/municipality/zato-aleksandrovsk",
    "https://murmansk.travel/municipality/zato-vidyaevo",
    "https://murmansk.travel/municipality/zato-zaozersk",
    "https://murmansk.travel/municipality/zato-ostrovnoy",
    "https://murmansk.travel/journals/40",
    "https://murmansk.travel/journals/39",
    "https://murmansk.travel/journals/38",
    "https://murmansk.travel/journals/?",  # будет перебирать от 1 до 300
]

def extract_clean_text(html):
    """Извлекает читаемый текст, удаляя ненужные элементы"""
    soup = BeautifulSoup(html, 'html.parser')

    # Удаляем ненужные теги
    for elem in soup(['nav', 'footer', 'header', 'aside', 'script', 'style', 'button', 'form']):
        elem.decompose()

    # Извлекаем текст
    text = soup.get_text(separator=' ', strip=True)
    return ' '.join(text.split())  # убираем лишние пробелы

def extract_title(html, url):
    """Извлекает заголовок страницы (из тега <title>)"""
    soup = BeautifulSoup(html, 'html.parser')
    title_tag = soup.find('title')
    if title_tag:
        return title_tag.get_text(strip=True)
    else:
        # Если заголовок не найден, используем последнюю часть URL как запасной вариант
        path = urlparse(url).path.strip('/')
        if path:
            return path.split('/')[-1].replace('-', ' ').title()
        else:
            return "Без названия"

def sanitize_filename(name):
    """Очищает строку, чтобы она могла быть использована как имя файла."""
    # Заменяем недопустимые символы подчеркиваниями
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        name = name.replace(char, '_')
    # Убираем точки в конце и пробелы
    name = name.rstrip('. ')
    # Ограничиваем длину имени файла (например, 200 символов)
    if len(name) > 200:
        name = name[:200]
    return name

def save_page_content(url, title, text, parse_date):
    """
    Сохраняет содержимое страницы в отдельный файл.
    Имя файла генерируется на основе URL и заголовка.
    """
    # Генерируем имя файла
    # Используем путь URL для создания структуры папок или уникального имени
    parsed_url = urlparse(url)
    path_parts = [p for p in parsed_url.path.strip('/').split('/') if p]

    if not path_parts:
        filename_base = "index"
    else:
        # Объединяем части пути для создания уникального имени
        filename_base = "_".join(path_parts)

    # Добавляем заголовок к имени файла для лучшей идентификации
    # Ограничиваем длину заголовка в имени файла
    short_title = sanitize_filename(title)[:50]
    full_filename_base = f"{filename_base}_{short_title}"

    # Создаем директорию для сохранения, если её нет
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Проверяем, существует ли файл с таким именем, и добавляем суффикс, если нужно
    counter = 1
    file_path = os.path.join(OUTPUT_DIR, f"{full_filename_base}.txt")
    original_file_path = file_path
    while os.path.exists(file_path):
        name, ext = os.path.splitext(original_file_path)
        file_path = f"{name}_{counter}{ext}"
        counter += 1

    # Формируем содержимое файла
    content = (
        f"URL: {url}\n"
        f"Дата парсинга: {parse_date.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"{'='*50}\n\n"
        f"Заголовок: {title}\n\n"
        f"{text}\n"
    )

    # Сохраняем в файл
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Сохранено: {file_path} ({len(text)} символов)")
        return True
    except OSError as e:
        print(f"Ошибка сохранения файла {file_path}: {e}")
        return False

def scrape_url(url):
    """Парсит одну страницу"""
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code == 404:
            print(f"Не найдено: {url}")
            return False
        if response.status_code != 200:
            print(f"Ошибка {response.status_code}: {url}")
            return False

        html_content = response.text
        text = extract_clean_text(html_content)

        if not text.strip():
             print(f"Нет текста для сохранения: {url}")
             return False

        title = extract_title(html_content, url)
        parse_date = datetime.now()

        success = save_page_content(url, title, text, parse_date)
        return success

    except requests.exceptions.RequestException as e:
        print(f"Сетевая ошибка: {url} - {e}")
        return False
    except Exception as e:
        print(f"Неизвестная ошибка: {url} - {e}")
        return False

# === Основной цикл ===

print("Начинаем сбор текста...")

# Создаем директорию для вывода в самом начале
os.makedirs(OUTPUT_DIR, exist_ok=True)

total_pages = 0
successful_pages = 0

for base_url in URLS:
    base_url = base_url.strip() # Убираем пробелы в начале/конце
    if not base_url: # Пропускаем пустые строки
        continue

    if "?" in base_url and base_url.endswith("?"):
        # Это шаблон: нужно перебрать от 1 до 3000
        prefix = base_url[:-1] # Убираем знак вопроса в конце
        print(f"Обработка шаблона: {prefix}[1-3000]")
        for i in range(1, 3001):  # от 1 до 3000
            url = f"{prefix}{i}"
            total_pages += 1
            if scrape_url(url):
                successful_pages += 1
            time.sleep(0.3)  # вежливая пауза
    else:
        # Обычный URL
        total_pages += 1
        if scrape_url(base_url):
            successful_pages += 1
        time.sleep(0.3)

print(f"\nГотово! Обработано {total_pages} URL, успешно сохранено {successful_pages} страниц в папке '{OUTPUT_DIR}'")
