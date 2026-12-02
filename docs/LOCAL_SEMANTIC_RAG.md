# Local semantic RAG

PrepCompass keeps lexical retrieval as the reliable baseline and can augment it with semantic retrieval using **local Ollama embeddings**. No paid hosted embedding API is used.

## Enable semantic indexing

1. Install/start Ollama locally.
2. Pull the default embedding model: `ollama pull nomic-embed-text`.
3. Set these variables in `backend/.env`:

```env
OLLAMA_BASE_URL=http://host.docker.internal:11434/v1
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
OLLAMA_EMBEDDING_TIMEOUT_SECONDS=30
```

4. Build the normal knowledge index in PrepCompass.
5. Call the authenticated endpoint `POST /api/knowledge/semantic-index` with `{"batch_size":32}`. Repeat while `remaining` is greater than zero.
6. Check `GET /api/knowledge/semantic-status`. Search automatically blends lexical and semantic results when vectors are available.

If Ollama or the embedding model is unavailable, semantic indexing reports an error and ordinary lexical search continues to work. Embeddings are scoped to global curated content and the signed-in user's own permitted/private chunks. Private chunks are never returned to another account.

## Operational notes

- Embeddings are stored with the indexed chunk and cascade when a chunk is deleted.
- The first implementation stores vectors in the database and computes cosine similarity in the application. For large corpora, a dedicated vector index such as pgvector should be evaluated before scaling.
- Re-index after the knowledge corpus changes to embed newly added chunks.
