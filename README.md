# PDF Report Generation MVP

Asynchronous PDF report generation system with FastAPI, Redis, and WebSocket notifications.

## Architecture

```text
Browser
  │  POST /api/reports
  ▼
Web API (Publisher) ────────────────────┐
  │ enqueue job (Redis)                 │
  │ store job state (Redis)             │
  │ return {job_id, status_url}         │
  └─────────────────────────────────────┘
                    │
                    ▼
             Redis Queue/State
                    │
                    ▼
          Worker (Subscriber)
            │ render PDF
            │ store file
            │ update state
            │ publish event
                    │
                    ▼
             Redis Event Channel
                    │
                    ▼
Web API WebSocket Hub  ──► Browser receives "DONE" + download URL
```

## Quick Start

### Prerequisites

- Docker & Docker Compose
- WSL2 / Ubuntu (recommended)

### Run the Stack

```bash
# Start all services
docker compose up --build

# Or run in detached mode
docker compose up --build -d
```

### Test the API

1. **Create a report job:**

```bash
curl -X POST http://localhost:8000/api/reports \
  -H 'Content-Type: application/json' \
  -d '{"report_type":"sales_summary","params":{"from":"2025-12-01","to":"2025-12-31"}}'
```

Response:
```json
{
  "job_id": "uuid-here",
  "status_url": "/api/reports/uuid-here",
  "ws_channel": "report:uuid-here"
}
```

2. **Check job status:**

```bash
curl http://localhost:8000/api/reports/<job_id>
```

Response:
```json
{
  "job_id": "uuid-here",
  "status": "SUCCEEDED",
  "created_at": "2025-12-27T...",
  "updated_at": "2025-12-27T...",
  "download_url": "/api/reports/uuid-here/download",
  "error_message": null
}
```

3. **Download the PDF:**

```bash
curl -O http://localhost:8000/api/reports/<job_id>/download
```

4. **Health check:**

```bash
curl http://localhost:8000/api/health
```

### WebSocket Notifications

Connect to `ws://localhost:8000/ws` and subscribe to job events:

```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

ws.onopen = () => {
  ws.send(JSON.stringify({
    action: 'subscribe',
    channel: 'report:<job_id>'
  }));
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Received:', data);
  // { type: 'report.done', job_id: '...', status: 'SUCCEEDED', download_url: '...' }
};
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/reports` | Create a new report job |
| GET | `/api/reports/{job_id}` | Get job status |
| GET | `/api/reports/{job_id}/download` | Download generated PDF |
| GET | `/api/health` | Health check |
| WS | `/ws` | WebSocket for real-time notifications |

## Project Structure

```text
.
├── web/
│   ├── app/
│   │   ├── api/              # FastAPI routes
│   │   ├── ws/               # WebSocket hub
│   │   ├── core/             # Config, logging
│   │   └── services/         # Redis services
│   ├── Dockerfile
│   └── requirements.txt
├── worker/
│   ├── app/
│   │   ├── consumer.py       # Queue consumer loop
│   │   ├── renderer.py       # PDF generator (ReportLab)
│   │   └── storage.py        # Storage abstraction
│   ├── Dockerfile
│   └── requirements.txt
├── compose.yaml
└── README.md
```

## Job State Machine

```
QUEUED → RUNNING → SUCCEEDED
              ↘
               → FAILED
```

## Configuration

Environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `REDIS_URL` | `redis://localhost:6379` | Redis connection URL |
| `PDF_STORAGE_PATH` | `/data/pdfs` | PDF storage directory |

## Development

View logs:

```bash
# All services
docker compose logs -f

# Specific service
docker compose logs -f web
docker compose logs -f worker
```

Stop services:

```bash
docker compose down

# Remove volumes too
docker compose down -v
```

## License

MIT
