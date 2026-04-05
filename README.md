# Manufacturer Chatbot API

Production-ready FastAPI service for answering manufacturer-related queries.

## Features

- **NLP Layer**: Extracts part numbers from natural language queries using regex + Ollama LLM fallback
- **PostgreSQL Fuzzy Search**: Case-insensitive partial matching with pg_trgm similarity
- **Redis Caching**: 1-hour TTL cache with response source tracking
- **External Fallback**: Simulated web search + LLM extraction when DB search fails
- **Structured Logging**: JSON-formatted logs with query tracking

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

Create `.env` file:
```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/manufacturer_db
REDIS_URL=redis://localhost:6379/0
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3
```

### 3. Setup Database

```bash
psql -U postgres -d manufacturer_db -f schema.sql
```

### 4. Start Services

```bash
# Start Redis
redis-server

# Start Ollama
ollama serve

# Start API
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 5. Test

```bash
curl -X POST http://localhost:8000/chatbot/query \
  -H "Content-Type: application/json" \
  -d '{"question": "Show details for HERS 21000506"}'
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/chatbot/query` | POST | Process manufacturer query |
| `/health` | GET | Health check |
| `/docs` | GET | Swagger documentation |

## Project Structure

```
app/
├── main.py              # FastAPI entry point
├── config.py            # Configuration
├── api/routes.py        # API endpoints
├── services/
│   ├── nlp_service.py       # Part number extraction
│   ├── search_service.py     # PostgreSQL fuzzy search
│   ├── cache_service.py      # Redis caching
│   ├── llm_service.py        # Ollama integration
│   └── external_service.py   # External search fallback
├── models/manufacturer.py    # SQLAlchemy models
├── db/session.py             # Database session
└── utils/logging.py          # Structured logging
```
