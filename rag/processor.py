# rag/document_processor.py
import os
import re
from typing import List, Dict, Optional
from tqdm import tqdm
from datetime import datetime
import logging

# Настройка логгирования для этого модуля
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DocumentProcessor:
    def __init__(self, input_directory: str):
        """
        Инициализирует процессор.

        :param input_directory: Путь к папке с текстовыми файлами, созданными предыдущим скриптом.
        """
        self.input_directory = input_directory
        if not os.path.isdir(self.input_directory):
            raise NotADirectoryError(f"Указанная директория не существует: {self.input_directory}")

    def load_and_split_articles(self) -> List[Dict]:
        """
        Загружает все .txt файлы из input_directory, парсит их и разбивает на статьи/чанки.

        :return: Список словарей, каждый из которых представляет собой статью.
        """
        articles = []
        # Получаем список всех .txt файлов в директории
        txt_files = [f for f in os.listdir(self.input_directory) if f.endswith('.txt')]

        if not txt_files:
            logger.warning(f"В директории {self.input_directory} не найдено .txt файлов.")
            return articles

        logger.info(f"Найдено {len(txt_files)} файлов для обработки.")

        # Используем tqdm для отображения прогресса по файлам
        for filename in tqdm(txt_files, desc="Обработка файлов", unit="файл"):
            file_path = os.path.join(self.input_directory, filename)

            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()

                # Парсим содержимое файла
                parsed_data = self._parse_file_content(content, filename)

                if parsed_data:
                    # Добавляем информацию о файле-источнике
                    parsed_data['source_file'] = filename
                    articles.append(parsed_data)
                else:
                    logger.warning(f"Файл {filename} не был обработан или содержит недостаточно данных.")

            except Exception as e:
                logger.error(f"Ошибка при обработке файла {filename}: {e}")
                # Можно решить, продолжать ли обработку или прервать
                continue

        logger.info(f"Обработка завершена. Обработано {len(articles)} файлов в статьи.")
        return articles

    def _parse_file_content(self, file_content: str, filename: str) -> Optional[Dict]:
        """
        Парсит содержимое одного файла и извлекает URL, дату, заголовок и текст.

        :param file_content: Полный текст файла.
        :param filename: Имя файла (для логирования).
        :return: Словарь с ключами 'url', 'parse_date', 'title', 'content', 'word_count' или None при ошибке.
        """
        lines = file_content.splitlines()

        if len(lines) < 5:
             # Слишком короткий файл, возможно, пустой или поврежденный
             logger.warning(f"Файл {filename} слишком короткий для парсинга.")
             return None

        # Извлекаем URL (первая строка)
        url_line = lines[0]
        url = ""
        if url_line.startswith("URL: "):
            url = url_line[5:].strip() # Убираем "URL: "
        else:
             logger.warning(f"В файле {filename} не найден URL в первой строке.")
             # Не критично, можно продолжить

        # Извлекаем дату парсинга (вторая строка)
        date_line = lines[1]
        parse_date = None
        if date_line.startswith("Дата парсинга: "):
            date_str = date_line[16:].strip() # Убираем "Дата парсинга: "
            try:
                # Предполагаем формат 'YYYY-MM-DD HH:MM:SS'
                parse_date = datetime.strptime(date_str, '%Y-%m-%d %H:%M:%S')
            except ValueError:
                logger.warning(f"Не удалось распарсить дату в файле {filename}: {date_str}")
                parse_date = None # Или можно установить текущую дату как запасной вариант
        else:
             logger.warning(f"В файле {filename} не найдена дата парсинга во второй строке.")
             # Не критично, можно продолжить

        # Ищем строку с заголовком (до разделителя из 50 знаков '=')
        title = "Без названия"
        content_start_index = 3 # По умолчанию, если заголовок не найден явно
        separator_found = False

        # Ищем заголовок и разделитель
        for i, line in enumerate(lines[2:], start=2): # Начинаем с 3-й строки (индекс 2)
            if line.startswith("Заголовок: "):
                title = line[11:].strip() # Убираем "Заголовок: "
            elif re.match(r'^=+$', line.strip()): # Проверяем, состоит ли строка только из знаков =
                 content_start_index = i + 1 # Индекс строки после разделителя
                 separator_found = True
                 break

        if not separator_found:
            logger.warning(f"В файле {filename} не найден разделитель '====...' после заголовка.")
            # Попробуем найти начало контента по двум пустым строкам или просто после заголовка
            potential_content_start = 3
            for i in range(2, len(lines) - 1):
                 if lines[i].strip() == "" and lines[i+1].strip() == "":
                      potential_content_start = i + 2
                      break
            content_start_index = potential_content_start


        # Извлекаем основной текст
        content_lines = lines[content_start_index:]
        # Объединяем обратно в строку
        raw_content = '\n'.join(content_lines)

        # Улучшенная очистка контента
        content = self._clean_and_enhance_text(raw_content, title)

        if len(content) < 10:
            logger.warning(f"Основной текст в файле {filename} слишком короткий (< 10 символов).")
            return None

        word_count = len(content.split())

        # Создаем ID на основе URL или имени файла
        # Простой способ: использовать имя файла без расширения
        article_id = os.path.splitext(filename)[0]

        # Попытка извлечь дополнительные метаданные
        metadata = self._extract_metadata(raw_content, filename)

        # Формируем окончательный результат
        result = {
            'id': article_id,
            'url': url,
            'parse_date': parse_date.isoformat() if parse_date else None,
            'title': title,
            'content': content,
            'word_count': word_count,
            **metadata # Добавляем извлеченные метаданные
        }

        return result

    def _clean_and_enhance_text(self, text: str, title: str) -> str:
        """
        Очищает текст от лишних пробелов, символов и улучшает его структуру.

        :param text: Исходный текст.
        :param title: Заголовок документа.
        :return: Очищенный и улучшенный текст.
        """
        if not text.strip():
            return text

        # Заменяем множественные пробельные символы (включая \n, \t) на один пробел или перевод строки
        # Сначала нормализуем пробелы, потом уберем лишние пустые строки
        text = re.sub(r'[ \t]+', ' ', text) # Заменяем множественные пробелы и табы на один пробел
        lines = text.splitlines()
        # Убираем начальные и конечные пробелы в строках
        lines = [line.strip() for line in lines]
        # Убираем множественные пустые строки
        cleaned_lines = []
        prev_line_empty = False
        for line in lines:
            if line == "":
                if not prev_line_empty: # Добавляем пустую строку только если предыдущая не была пустой
                    cleaned_lines.append(line)
                prev_line_empty = True
            else:
                cleaned_lines.append(line)
                prev_line_empty = False
        text = '\n'.join(cleaned_lines).strip()

        # Убираем повторяющийся заголовок в начале текста, если он есть
        # Это часто встречается в данных, например: "Кандалакша: обзорный маршрут по городу Маршрут Кандалакша: ..."
        if title and text.startswith(title):
            # Найдем позицию конца заголовка в тексте
            title_end_pos = len(title)
            # Уберем заголовок и следующие за ним пробелы/переводы строк
            text = text[title_end_pos:].lstrip()

        # Убираем повторяющиеся подзаголовки типа "#### Маршрут" или "# Памятка туристу"
        # которые могут идти сразу после основного заголовка
        text = re.sub(r'^(#+\s*[^#\n].*?)\n\s*', '', text, count=1, flags=re.MULTILINE)

        return text

    def _extract_metadata(self, content: str, filename: str) -> Dict:
        """
        Извлекает дополнительные метаданные из контента.
        Пока базовая реализация, можно расширить.
        """
        metadata = {
            'category': 'unknown',
            'rating': None,
            'distance': None,
            'features': []
        }

        # Определяем категорию по имени файла или содержимому (можно улучшить)
        if 'routes' in filename:
            metadata['category'] = 'route'
        elif 'memo' in filename:
            metadata['category'] = 'memo'
        elif 'journals' in filename:
            metadata['category'] = 'journal'
        elif 'places' in filename:
            metadata['category'] = 'place'
        elif 'municipality' in filename:
            metadata['category'] = 'municipality'

        # Извлекаем оценку (если есть)
        rating_match = re.search(r'Оценка:\s*([\d.]+)', content)
        if rating_match:
            try:
                metadata['rating'] = float(rating_match.group(1))
            except ValueError:
                pass # Игнорируем, если не число

        # Извлекаем расстояние (если есть)
        distance_match = re.search(r'(\d+(?:[.,]\d+)?)\s*(км|м)', content, re.IGNORECASE)
        if distance_match:
            try:
                distance_value = float(distance_match.group(1).replace(',', '.'))
                distance_unit = distance_match.group(2).lower()
                metadata['distance'] = f"{distance_value} {distance_unit}"
            except ValueError:
                pass # Игнорируем, если не число

        # Извлекаем ключевые особенности (например, "экотропа", "аудиогид" и т.д.)
        # Это простой пример, можно сделать сложнее
        features_keywords = ['экотропа', 'аудиогид', 'памятник', 'музей', 'озеро', 'парк', 'берег']
        content_lower = content.lower()
        found_features = [feat for feat in features_keywords if feat in content_lower]
        if found_features:
            metadata['features'] = list(set(found_features)) # Убираем дубликаты

        return metadata

    def _clean_text(self, text: str) -> str:
        """
        Очищает текст от лишних пробелов и символов.
        Устаревший метод, оставлен для совместимости.
        """
        # Заменяем множественные пробельные символы (включая \n, \t) на один пробел
        text = re.sub(r'\s+', ' ', text)
        # Убираем пробелы в начале и конце
        return text.strip()

# --- Пример использования ---
if __name__ == "__main__":
    # Укажите путь к вашей папке с файлами
    INPUT_DIR = "murmansk_pages"

    processor = DocumentProcessor(INPUT_DIR)

    try:
        articles = processor.load_and_split_articles()

        # Пример вывода первых нескольких статей
        print("\nПримеры обработанных статей:")
        for article in articles[:3]:
            print("-" * 40)
            print(f"ID: {article['id']}")
            print(f"Заголовок: {article['title']}")
            print(f"URL: {article['url']}")
            print(f"Категория: {article.get('category', 'N/A')}")
            print(f"Оценка: {article.get('rating', 'N/A')}")
            print(f"Расстояние: {article.get('distance', 'N/A')}")
            print(f"Особенности: {', '.join(article.get('features', []))}")
            print(f"Слов: {article['word_count']}")
            print(f"Источник: {article['source_file']}")
            print(f"Контент (первые 150 символов): {article['content'][:150]}...")
            print("-" * 40)

        print(f"\nВсего обработано {len(articles)} статей.")

    except (FileNotFoundError, NotADirectoryError) as e:
        print(f"Ошибка: {e}")
