# AI Receptionist - FastAPI Backend

24/7 AI Receptionist that answers SIP calls, speaks with an ElevenLabs-cloned voice, understands intents via OpenAI function-calling, handles interruptions over WebRTC VAD, records stereo calls to encrypted S3, redacts PCI/HIPAA data, checks Google/Outlook availability through Cronofy with Redis race-lock, books appointments sending ICS+SMS, routes VIP caller-ids to exec mobiles, escalates to humans with <70% confidence, auto-creates HubSpot/Salesforce leads via n8N, greets in detected language using Whisper lang-id, obtains GDPR recording consent, stores immutable audit logs in AWS QLDB, streams real-time metrics to Prometheus/Grafana, and A/B tests prompts.

## Architecture

```
┌─────────────────┐
│   Twilio SIP    │
│   Trunk         │
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────┐
│         FastAPI Application            │
├─────────────────────────────────────────┤
│  • WebSocket Audio Streaming           │
│  • Call Management & State             │
│  • REST API Endpoints                  │
└────────┬────────────────────────────────┘
         │
    ┌────┴────┬────────────────┬──────────────┐
    ▼         ▼                ▼              ▼
┌────────┐ ┌────────┐   ┌──────────┐  ┌──────────┐
│ Eleven │ │ OpenAI │   │ Whisper  │  │ Cronofy  │
│ Labs   │ │ GPT-4  │   │ Transcri │  │ Calendar │
│  TTS   │ │ Intent │   │   ber    │  │ + Redis  │
└────────┘ └────────┘   └──────────┘  └──────────┘
    │           │              │              │
    └───────────┴──────────────┴──────────────┘
                           │
    ┌──────────────────────┼──────────────────────┐
    ▼                      ▼                      ▼
┌────────┐          ┌──────────┐         ┌──────────┐
│   S3   │          │   QLDB   │         │   n8N    │
│Storage │          │   Audit  │         │   CRM    │
│Encrypted│         │   Logs   │         │ Webhooks │
└────────┘          └──────────┘         └──────────┘
    │                                            │
    ▼                                            ▼
┌────────────┐                           ┌──────────┐
│Prometheus  │◄──────────────────────────│  Grafana │
│  Metrics   │   Real-time Monitoring    │ Dashboard│
└────────────┘                           └──────────┘
```

## Features

### Core Functionality
- **SIP Call Handling**: Receives and processes calls via Twilio SIP trunking
- **Real-time Audio Streaming**: WebSocket bidirectional audio streaming
- **Voice Activity Detection**: WebRTC VAD for interruption handling
- **Language Detection**: Whisper-based automatic language identification
- **Intent Recognition**: OpenAI function calling for understanding caller needs
- **Text-to-Speech**: ElevenLabs with cloned voice for natural responses

### Integrations
- **Calendar**: Cronofy with Redis distributed locking for appointment booking
- **Storage**: AWS S3 with encryption for audio recordings
- **Audit**: AWS QLDB for immutable audit logs
- **CRM**: n8N webhooks for HubSpot/Salesforce lead creation
- **Monitoring**: Prometheus + Grafana for real-time metrics

### Compliance & Security
- **PII Redaction**: Presidio for PCI/HIPAA compliance
- **GDPR Consent**: Recording consent collection before processing
- **Encrypted Storage**: Fernet encryption for S3 uploads
- **Audit Trail**: Immutable logging in QLDB

### Advanced Features
- **VIP Routing**: Special handling for VIP caller IDs
- **Human Escalation**: Automatic escalation at <70% confidence
- **A/B Testing**: Prompt variant testing for optimization
- **Interruption Detection**: Handles caller interruptions gracefully

## Quick Start

### Prerequisites
- Docker and Docker Compose
- AWS Account (for S3 and QLDB)
- Twilio Account (for SIP)
- ElevenLabs Account (for voice cloning)
- OpenAI API Key
- Cronofy Account (for calendar)

### Setup

1. **Clone and configure environment:**
   ```bash
   cd backend
   cp .env.example .env
   # Edit .env with your credentials
   ```

2. **Start all services:**
   ```bash
   docker-compose up -d
   ```

3. **Verify health:**
   ```bash
   curl http://localhost:8000/health
   ```

### Environment Variables

#### Required
- `ELEVEN_API_KEY`: ElevenLabs API key
- `ELEVEN_VOICE_ID`: Cloned voice ID
- `OPENAI_API_KEY`: OpenAI API key
- `TWILIO_ACCOUNT_SID`: Twilio account SID
- `TWILIO_AUTH_TOKEN`: Twilio auth token
- `TWILIO_PHONE_NUMBER`: Your Twilio phone number
- `CRONOFY_TOKEN`: Cronofy access token
- `REDIS_URL`: Redis connection URL
- `AWS_REGION`: AWS region
- `AWS_ACCESS_KEY_ID`: AWS access key
- `AWS_SECRET_ACCESS_KEY`: AWS secret key
- `S3_BUCKET`: S3 bucket for recordings
- `ENCRYPTION_KEY`: 32-byte hex key for encryption

#### Optional
- `MAX_HUMAN_ESCALATION`: Escalation threshold (default: 12%)
- `VIP_PHONE_NUMBERS`: Comma-separated VIP numbers
- `VIP_EXECUTIVE_MOBILE`: Executive mobile for VIP routing
- `ENABLE_AB_TESTING`: Enable A/B testing (default: true)
- `PROMETHEUS_PORT`: Metrics port (default: 9090)

See `.env.example` for all options.

## API Documentation

Once running, access:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **Metrics**: http://localhost:9090
- **Grafana**: http://localhost:3000 (admin/admin)

### Key Endpoints

#### Call Management
- `POST /api/calls/incoming` - Handle incoming SIP call
- `POST /api/calls/consent` - Handle GDPR consent
- `WebSocket /api/calls/stream/{call_sid}` - Audio streaming
- `POST /api/calls/escalate` - Manual escalation

#### Calendar
- `POST /api/calendar/availability` - Check availability
- `POST /api/calendar/book` - Book appointment

#### Monitoring
- `GET /api/health` - Health check
- `GET /api/metrics` - Application metrics
- `GET /api/ab-testing/results` - A/B test results

## Development

### Local Development

1. **Install dependencies:**
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Run with auto-reload:**
   ```bash
   ENVIRONMENT=development python -m uvicorn app.main:app --reload
   ```

3. **Run tests:**
   ```bash
   pytest
   ```

### Code Structure

```
backend/
├── app/
│   ├── config/
│   │   └── settings.py          # Configuration management
│   ├── models/
│   │   └── schemas.py          # Pydantic models
│   ├── services/
│   │   ├── twilio_service.py   # Twilio SIP integration
│   │   ├── elevenlabs_service.py # ElevenLabs TTS
│   │   ├── openai_service.py   # OpenAI intent detection
│   │   ├── whisper_service.py  # Speech-to-text
│   │   ├── calendar_service.py # Cronofy calendar
│   │   ├── s3_service.py       # S3 storage
│   │   ├── qldb_service.py     # QLDB audit logs
│   │   ├── redaction_service.py # PII redaction
│   │   ├── crm_service.py      # CRM integration
│   │   ├── vad_service.py      # Voice activity detection
│   │   └── metrics_service.py  # Prometheus metrics
│   ├── api/
│   │   └── routes.py           # API endpoints
│   └── main.py                 # FastAPI application
├── Dockerfile                  # Docker image
├── docker-compose.yml          # Service orchestration
├── requirements.txt            # Python dependencies
└── .env.example               # Environment template
```

## Production Deployment

### Docker

```bash
docker build -t ai-receptionist:latest .
docker run -p 8000:8000 --env-file .env ai-receptionist:latest
```

### Kubernetes

See `k8s/` directory for Kubernetes manifests (not included in MVP).

### Monitoring

- Prometheus scrapes metrics from port 9090
- Grafana provides dashboards at port 3000
- Structured logging outputs JSON for log aggregation

## Troubleshooting

### Common Issues

1. **Twilio Webhook Fails**
   - Ensure your Twilio webhook URL is publicly accessible
   - Check that you've configured the URL in Twilio Console

2. **ElevenLabs Rate Limits**
   - Check your API quota
   - Consider caching common responses

3. **Redis Connection Refused**
   - Ensure Redis is running: `docker-compose up redis`
   - Check REDIS_URL in environment

4. **QLDB Ledger Creation Fails**
   - Verify AWS credentials
   - Ensure you have permissions to create QLDB ledgers

## Security Considerations

1. **Always use HTTPS** in production
2. **Rotate encryption keys** regularly
3. **Limit CORS origins** to trusted domains
4. **Use secrets management** for credentials
5. **Enable network policies** in Kubernetes
6. **Review and audit logs** regularly

## License

MIT License - See LICENSE file for details

## Support

For issues and questions, please refer to the project repository.
