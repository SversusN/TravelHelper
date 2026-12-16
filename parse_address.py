import requests
from bs4 import BeautifulSoup
import time
from urllib.parse import urljoin, urlparse
import os
import csv
from datetime import datetime

# Папка для сохранения файлов
OUTPUT_DIR = "murmansk_data"
# Имя выходного CSV файла
CSV_FILENAME = os.path.join(OUTPUT_DIR, "places_data.csv")

# Заголовки, чтобы не выглядеть как бот
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}

# Базовый URL для places
PLACES_BASE_URL = "https://murmansk.travel/places/"

# Флаг для тестирования
TEST_MODE = False
TEST_LIMIT = 100 # Количество страниц для теста

def extract_place_data(html, url):
    """
    Извлекает адрес, телефон, сайт и часы работы из HTML страницы места,
    ориентируясь на SVG-иконки.
    """
    soup = BeautifulSoup(html, 'html.parser')
    data = {
        'url': url,
        'title': '',
        'address': '',
        'phone': '',
        'website': '', # Добавлено поле для сайта
        'working_hours': '' # Инициализируем пустой строкой
    }

    # --- Извлечение заголовка ---
    title_tag = soup.find('h1', class_='top-title-component__title')
    if not title_tag:
        title_tag = soup.find('h1') # fallback
    if title_tag:
        data['title'] = title_tag.get_text(strip=True)

    # --- Извлечение данных по SVG-иконкам ---

    # 1. Адрес: SVG с path содержащим "M13.9855 16.363C..." или "M4 18V6H20V18H4Z..."
    # Элемент: <span class="top-entity-component__parameter-text"> или текст рядом с <a>
    address_svgs = soup.find_all('svg', class_='top-entity-component__parameter-icon')
    for svg in address_svgs:
        # Проверяем path внутри SVG для определения типа иконки
        path = svg.find('path')
        if path and ('M13.9855 16.363C' in path.get('d', '') or 'M4 18V6H20V18H4Z' in path.get('d', '')):
            # Нашли SVG адреса, ищем соседний текст или span
            parent_div = svg.find_parent('div', class_='top-entity-component__parameter')
            if parent_div:
                # Ищем span с текстом адреса
                address_span = parent_div.find('span', class_='top-entity-component__parameter-text')
                if address_span:
                    data['address'] = address_span.get_text(strip=True)
                else:
                    # Если span не найден, пробуем взять текст всего div (кроме svg)
                    texts = [t for t in parent_div.stripped_strings if t != svg.get_text(strip=True)]
                    if texts:
                        data['address'] = texts[0] # Берем первый найденный текст
            break # Найдя один адрес, прекращаем поиск

    # 2. Телефон: SVG с path содержащим "M4.00162 5.73796C..."
    phone_svgs = soup.find_all('svg', class_='top-entity-component__parameter-icon')
    for svg in phone_svgs:
        path = svg.find('path')
        if path and 'M4.00162 5.73796C' in path.get('d', ''):
            parent_div = svg.find_parent('div', class_='top-entity-component__parameter')
            if parent_div:
                # Ищем ссылку <a> с телефоном
                phone_link = parent_div.find('a', class_='link-phone', href=lambda x: x and x.startswith('tel:'))
                if phone_link:
                    # Берем текст из ссылки
                    data['phone'] = phone_link.get_text(strip=True)
                    # Или можно взять из href: phone_href = phone_link.get('href', '')[4:] # Убираем 'tel:'
                else:
                    # Если ссылки нет, ищем текст
                    texts = [t for t in parent_div.stripped_strings if t != svg.get_text(strip=True)]
                    if texts:
                        data['phone'] = texts[0]
            break

    # 3. Сайт: SVG с path содержащим "M8.46615 12.8889C..." (иконка глобуса)
    website_svgs = soup.find_all('svg', class_='top-entity-component__parameter-icon')
    for svg in website_svgs:
        path = svg.find('path')
        if path and 'M8.46615 12.8889C' in path.get('d', ''):
            parent_div = svg.find_parent('div', class_='top-entity-component__parameter')
            if parent_div:
                # Ищем ссылку <a> с сайтом
                site_link = parent_div.find('a', class_='link-site', href=lambda x: x and (x.startswith('http') or x.startswith('/')))
                if site_link:
                    data['website'] = site_link.get('href', '').strip()
                    # Если href относительный, можно сделать его абсолютным:
                    # data['website'] = urljoin(url, site_link.get('href', '').strip())
                else:
                     # Если ссылки нет, ищем текст
                    texts = [t for t in parent_div.stripped_strings if t != svg.get_text(strip=True)]
                    if texts:
                        data['website'] = texts[0]
            break

    # 4. Часы работы: Ищем секцию с заголовком "Время работы"
    # Элемент: <h3 class="context-schedule__title">Время работы</h3>
    schedule_title = soup.find('h3', class_='context-schedule__title', string=lambda text: text and 'время' in text.lower() and 'работ' in text.lower())
    if schedule_title:
        schedule_section = schedule_title.find_parent('div', class_='context-schedule')
        if schedule_section:
            # Ищем дни недели и часы
            # Пример: <span class="context-schedule__day">Понедельник</span>
            #         <span class="context-schedule__time">10:00-18:00</span>
            days = schedule_section.find_all('span', class_='context-schedule__day')
            times = schedule_section.find_all('span', class_='context-schedule__time')

            hours_list = []
            # Предполагаем, что дни и часы идут в паре
            for day, time_span in zip(days, times):
                day_text = day.get_text(strip=True)
                time_text = time_span.get_text(strip=True) if time_span else "Не указано"
                hours_list.append(f"{day_text}: {time_text}")

            if hours_list:
                data['working_hours'] = "; ".join(hours_list)
            else:
                # Если структура не такая, пробуем найти весь текст внутри секции
                 schedule_text = ' '.join(schedule_section.stripped_strings)
                 # Убираем заголовок
                 schedule_text = schedule_text.replace(schedule_title.get_text(strip=True), '', 1).strip()
                 if schedule_text:
                      data['working_hours'] = schedule_text

    # Если часы не найдены по секции, пробуем найти по иконке часов (как в предыдущей версии)
    if not data['working_hours']:
        clock_svgs = soup.find_all('svg', class_='top-entity-component__parameter-icon')
        for svg in clock_svgs:
            path = svg.find('path')
            # Проверяем на иконку часов (примерный путь)
            if path and ('M20 12C20 16.4183' in path.get('d', '') or 'M12 22C17.5228 22 22 17.5228' in path.get('d', '')):
                parent_div = svg.find_parent('div', class_='top-entity-component__parameter')
                if parent_div:
                    # Ищем span с временем
                    time_span = parent_div.find('span', class_='work-now') # Класс из примера
                    if time_span:
                        data['working_hours'] = time_span.get_text(strip=True)
                    else:
                         # Ищем любой другой span или текст
                        other_spans = parent_div.find_all('span')
                        for s in other_spans:
                            if 'top-entity-component__parameter' not in ' '.join(s.get('class', [])) and s != svg:
                                data['working_hours'] = s.get_text(strip=True)
                                break
                        if not data['working_hours']:
                             texts = [t for t in parent_div.stripped_strings if t != svg.get_text(strip=True)]
                             if texts:
                                 data['working_hours'] = texts[0]
                break

    return data

def write_to_csv(data, filename):
    """Записывает данные в CSV файл."""
    file_exists = os.path.isfile(filename)
    with open(filename, 'a', newline='', encoding='utf-8') as csvfile:
        fieldnames = ['url', 'title', 'address', 'phone', 'website', 'working_hours'] # Добавлен 'website'
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames, delimiter=';')

        if not file_exists:
            writer.writeheader()

        writer.writerow(data)
    print(f"  Данные записаны в CSV: {data['title']}")

def scrape_place_page(url):
    """Парсит одну страницу места."""
    try:
        print(f"  Обрабатывается: {url}")
        response = requests.get(url, headers=HEADERS, timeout=15)
        if response.status_code == 404:
            print(f"  Не найдено (404): {url}")
            return False
        if response.status_code != 200:
            print(f"  Ошибка {response.status_code}: {url}")
            if 500 <= response.status_code < 600:
                 time.sleep(2)
                 print(f"  Повторная попытка: {url}")
                 return scrape_place_page(url)
            return False

        html_content = response.text
        place_data = extract_place_data(html_content, url)

        # Проверяем, были ли извлечены какие-либо данные, кроме URL и заголовка
        if any(place_data[key] for key in ['address', 'phone', 'website', 'working_hours']):
            write_to_csv(place_data, CSV_FILENAME)
            return True
        else:
             print(f"  Не удалось извлечь данные: {url}")
             return False

    except requests.exceptions.RequestException as e:
        print(f"  Сетевая ошибка: {url} - {e}")
        return False
    except Exception as e:
        print(f"  Неизвестная ошибка при обработке {url}: {e}")
        with open(os.path.join(OUTPUT_DIR, "errors.txt"), 'a', encoding='utf-8') as ef:
             ef.write(f"{url}\n")
        return False

# === Основной цикл ===

def main():
    print("Начинаем сбор данных о местах (places)...")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    errors_file = os.path.join(OUTPUT_DIR, "errors.txt")
    if os.path.exists(errors_file):
        os.remove(errors_file)

    total_pages = 0
    successful_pages = 0

    start_id = 1
    end_id = 3001

    if TEST_MODE:
        end_id = min(TEST_LIMIT + 1, end_id)
        print(f"  Тестовый режим: обработка первых {end_id - 1} страниц.")

    for place_id in range(start_id, end_id):
        url = f"{PLACES_BASE_URL}{place_id}"
        total_pages += 1
        if scrape_place_page(url):
            successful_pages += 1
        time.sleep(0.5) # Вежливая пауза

    print(f"\nГотово!")
    print(f"  Обработано URL: {total_pages}")
    print(f"  Успешно извлечено: {successful_pages}")
    print(f"  Данные сохранены в: '{CSV_FILENAME}'")
    if os.path.exists(errors_file):
         print(f"  Ошибки записаны в: '{errors_file}'")

if __name__ == "__main__":
    main()
