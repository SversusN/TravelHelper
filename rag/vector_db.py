# rag/vector_db.py
"""
Модуль для работы с векторной базой данных ChromaDB.
Содержит логику чанкинга, индексации и поиска.
"""

import os
from typing import List, Dict
import chromadb
from sentence_transformers import SentenceTransformer
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import math


class VectorDatabase:
    """ChromaDB с ускоренным чанкингом и параллельной обработкой."""

    def __init__(self, persist_dir: str, model_name: str = 'intfloat/multilingual-e5-small'):
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.collection_name = "rag_articles"
        self.persist_dir = persist_dir

        # Получаем или создаём коллекцию
        try:
            self.collection = self.client.get_collection(self.collection_name)
        except Exception:
            self.collection = self.client.create_collection(self.collection_name)

        # Загружаем модель для эмбеддингов
        import torch
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        print(f"Используем устройство: {device}")

        self.embedding_model = SentenceTransformer(model_name)
        if device == 'cuda':
            self.embedding_model = self.embedding_model.to(device)

    def _chunk_single_doc(self, doc: Dict, chunk_size: int, overlap: int) -> List[Dict]:
        """
        Разбивает один документ на чанки.
        Возвращает список словарей с ключами: 'id', 'content', 'metadata'.

        Обновлено для работы с новым форматом DocumentProcessor:
        - doc['content'] - основной текст
        - doc['id'] - ID документа (имя файла без расширения)
        - doc['title'] - заголовок
        - doc['url'] - URL источника
        - doc['source_file'] - имя исходного файла
        - doc['word_count'] - количество слов
        - doc['parse_date'] - дата парсинга (в формате ISO string или None)
        """
        content = doc['content']
        words = content.split()
        n_words = len(words)

        # --- НАЧАЛО ИЗМЕНЕНИЙ ---
        # Вспомогательная функция для очистки метаданных от None
        def clean_metadata(meta_dict):
            """Удаляет ключи со значениями None из словаря метаданных."""
            # ChromaDB также не принимает вложенные структуры типа списков как значения напрямую
            # если они не сериализованы. Для простоты преобразуем список features в строку.
            cleaned = {}
            for k, v in meta_dict.items():
                if v is not None:
                    # Если значение - список, преобразуем его в строку
                    if isinstance(v, list):
                        cleaned[k] = ', '.join(map(str, v)) if v else ''
                    else:
                        cleaned[k] = v
            return cleaned
        # --- КОНЕЦ ИЗМЕНЕНИЙ ---

        # Если документ короче чанка - возвращаем целиком
        if n_words <= chunk_size:
            # --- НАЧАЛО ИЗМЕНЕНИЙ ---
            # Формируем исходные метаданные для короткого документа
            raw_metadata_full = {
                'title': doc.get('title', 'Без названия'),
                'source_file': doc.get('source_file', 'unknown'),
                'url': doc.get('url', ''),
                'parse_date': doc.get('parse_date', None), # Может быть None
                'word_count': doc.get('word_count', 0),
                'chunk': 0,
                'is_full': True,
                # Добавляем метаданные из _extract_metadata, если они есть
                'category': doc.get('category'), # Может быть None
                'rating': doc.get('rating'),     # Может быть None
                'distance': doc.get('distance'), # Может быть None
                'features': doc.get('features', [])
            }

            # Очищаем метаданные от значений None и преобразуем списки
            clean_meta_full = clean_metadata(raw_metadata_full)
            # --- КОНЕЦ ИЗМЕНЕНИЙ ---

            return [{
                'id': f"{doc['id']}_0",
                'content': content,
                'metadata': clean_meta_full # Используем очищенные метаданные
            }]

        # Иначе - режем на части
        chunks = []
        step = chunk_size - overlap

        for i, start in enumerate(range(0, n_words, step)):
            end = min(start + chunk_size, n_words)
            chunk_text = ' '.join(words[start:end])

            # --- НАЧАЛО ИЗМЕНЕНИЙ ---
            # Формируем исходные метаданные
            raw_metadata = {
                'title': doc.get('title', 'Без названия'),
                'source_file': doc.get('source_file', 'unknown'),
                'url': doc.get('url', ''),
                'parse_date': doc.get('parse_date', None), # Может быть None
                'word_count': doc.get('word_count', 0),
                'chunk': i,
                'is_full': False,
                # Добавляем метаданные из _extract_metadata, если они есть
                'category': doc.get('category'), # Может быть None
                'rating': doc.get('rating'),     # Может быть None
                'distance': doc.get('distance'), # Может быть None
                # features - это список, его нужно преобразовать
                'features': doc.get('features', [])
            }

            # Очищаем метаданные от значений None и преобразуем списки
            clean_meta = clean_metadata(raw_metadata)
            # --- КОНЕЦ ИЗМЕНЕНИЙ ---

            chunks.append({
                'id': f"{doc['id']}_chunk_{i}",
                'content': chunk_text,
                'metadata': clean_meta # Используем очищенные метаданные
            })

        return chunks

    def add_documents(self, docs: List[Dict], chunk_size: int = 512, overlap: int = 50):
        """
        Параллельно разбивает документы на чанки и добавляет в ChromaDB.
        """
        print(f"\nНачинаем чанкинг (размер={chunk_size}, перекрытие={overlap})")
        all_chunks = []
        BATCH_SIZE = 16

        # Настройка пула потоков
        num_workers = min(4, len(docs), os.cpu_count() or 1)
        print(f"Используем {num_workers} потоков для обработки {len(docs)} статей")

        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            # Отправляем задачи
            futures = [
                executor.submit(self._chunk_single_doc, doc, chunk_size, overlap)
                for doc in docs
            ]

            # Собираем результаты с прогресс-баром
            for future in tqdm(
                as_completed(futures),
                total=len(futures),
                desc="Чанкинг статей",
                unit="чанк"
            ):
                try:
                    chunks = future.result()
                    all_chunks.extend(chunks)
                except Exception as e:
                    print(f"Ошибка при чанкинге: {e}")

        print(f"Сформировано {len(all_chunks)} чанков")

        # === Сохранение в ChromaDB ===
        total_batches = math.ceil(len(all_chunks) / BATCH_SIZE)
        print("Сохранение в векторную базу...")

        for i in tqdm(range(0, len(all_chunks), BATCH_SIZE),
                      total=total_batches,
                      desc="Индексация",
                      unit="батч"):

            batch = all_chunks[i:i + BATCH_SIZE]
            texts = [c['content'] for c in batch]
            ids = [c['id'] for c in batch]
            metas = [c['metadata'] for c in batch]

            # Генерация эмбеддингов
            embeddings = self.embedding_model.encode(
                texts,
                convert_to_numpy=True,
                show_progress_bar=False
            ).tolist()

            # Добавление в базу
            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metas # Теперь metas содержит только допустимые типы данных
            )

        final_count = self.collection.count()
        print(f"Готово! Всего чанков в базе: {final_count}")

    def search(self, query: str, n_results: int = 3) -> List[Dict]:
        """Выполняет семантический поиск по запросу."""
        query_emb = self.embedding_model.encode([query]).tolist()
        results = self.collection.query(
            query_embeddings=query_emb,
            n_results=n_results
        )

        formatted = []
        for i in range(len(results['ids'][0])):
            formatted.append({
                'id': results['ids'][0][i],
                'content': results['documents'][0][i],
                'metadata': results['metadatas'][0][i],
                'distance': results['distances'][0][i] if 'distances' in results else None
            })
        return formatted
