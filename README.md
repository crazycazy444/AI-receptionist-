# AI Receptionist

24/7 AI Receptionist that answers SIP calls, speaks with an ElevenLabs-cloned voice, understands intents via OpenAI function-calling, handles interruptions over WebRTC VAD, records stereo calls to encrypted S3, redacts PCI/HIPAA data, checks Google/Outlook availability through Cronofy with Redis race-lock, books appointments sending ICS+SMS, routes VIP caller-ids to exec mobiles, escalates to humans with <70% confidence, auto-creates HubSpot/Salesforce leads via n8N, greets in detected language using Whisper lang-id, obtains GDPR recording consent, stores immutable audit logs in AWS QLDB, streams real-time metrics to Prometheus/Grafana, and A/B tests prompts.

## Project Structure

```
ai-receptionist/
├── backend/                    # FastAPI Python backend
│   ├── app/
│   │   ├── config/            # Configuration settings
│   │   ├── models/            # Pydantic schemas
│   │   ├── services/          # Business logic & integrations
│   │   ├── api/               # API routes
│   │   └── main.py            # FastAPI application
│   ├── tests/                 # Unit tests
│   ├── Dockerfile             # Docker image definition
│   ├── docker-compose.yml     # Service orchestration
│   ├── requirements.txt       # Python dependencies
│   └── .env.example          # Environment variables template
└── frontend/                  # Next.js frontend (for monitoring dashboard)
    ├── app/
    ├── public/
    └── package.json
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

### Backend Setup

1. **Navigate to backend directory:**
   ```bash
   cd backend
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env with your credentials
   ```

3. **Start with Docker Compose:**
   ```bash
   docker-compose up -d
   ```

4. **Access services:**
   - **API**: http://localhost:8000
   - **Swagger Docs**: http://localhost:8000/docs
   - **Prometheus**: http://localhost:9090
   - **Grafana**: http://localhost:3000 (admin/admin)

### Frontend Setup (Monitoring Dashboard)

The frontend provides a real-time monitoring dashboard for the AI Receptionist backend.

```bash
# From root directory
npm install
npm run dev
```

Access the monitoring dashboard at http://localhost:3000

**Note:** The dashboard requires the backend to be running on port 8000 (or set `NEXT_PUBLIC_API_URL` environment variable to point to your backend).

If you see a connection error:
1. Ensure the backend is running: `cd backend && docker-compose up -d`
2. Check backend health: `curl http://localhost:8000/health`
3. Verify the API URL in `.env.local` matches your backend URL

## Required Services

### External Accounts
- **Twilio**: SIP trunking and phone number
- **ElevenLabs**: Text-to-speech with voice cloning
- **OpenAI**: GPT-4 for intent detection
- **Cronofy**: Calendar integration
- **AWS**: S3 storage and QLDB audit logs
- **n8N**: CRM webhook automation

### Infrastructure
- **Redis**: Distributed locking and caching
- **Prometheus**: Metrics collection
- **Grafana**: Metrics visualization

## API Documentation

### Key Endpoints

#### Call Management
- `POST /api/calls/incoming` - Handle incoming SIP call
- `POST /api/calls/consent` - Handle GDPR consent
- `WebSocket /api/calls/stream/{call_sid}` - Real-time audio streaming
- `POST /api/calls/escalate` - Manual escalation

#### Calendar
- `POST /api/calendar/availability` - Check availability
- `POST /api/calendar/book` - Book appointment

#### Monitoring
- `GET /api/health` - Health check
- `GET /api/metrics` - Application metrics
- `GET /api/ab-testing/results` - A/B test results

See [backend/README.md](backend/README.md) for detailed documentation.

## Environment Variables

### Required
- `SIP_TRUNK` - Your SIP trunk address
- `ELEVEN_API_KEY` - ElevenLabs API key
- `OPENAI_API_KEY` - OpenAI API key
- `CRONOFY_TOKEN` - Cronofy access token
- `REDIS_URL` - Redis connection URL
- `ENCRYPTION_KEY` - 32-byte hex key for encryption
- `AWS_ACCESS_KEY_ID` - AWS access key
- `AWS_SECRET_ACCESS_KEY` - AWS secret key
- `S3_BUCKET` - S3 bucket for recordings

See [backend/.env.example](backend/.env.example) for all options.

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
│    (WebSocket + REST API)               │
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

## Development

### Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

### Testing
```bash
cd backend
pytest
```

## Deployment

### Docker
```bash
cd backend
docker build -t ai-receptionist:latest .
docker run -p 8000:8000 --env-file .env ai-receptionist:latest
```

### Docker Compose (Production)
```bash
cd backend
docker-compose -f docker-compose.prod.yml up -d
```

## Security Considerations

1. Always use HTTPS in production
2. Rotate encryption keys regularly
3. Limit CORS origins to trusted domains
4. Use secrets management for credentials
5. Enable network policies in Kubernetes
6. Review and audit logs regularly

## Roadmap - MVP to v1 (4 weeks)

### Week 1: Core Infrastructure
- [x] FastAPI backend setup
- [x] Docker containerization
- [x] Twilio SIP integration
- [x] WebSocket audio streaming
- [x] Redis for distributed locking

### Week 2: AI Services
- [x] Whisper speech-to-text
- [x] OpenAI intent detection
- [x] ElevenLabs text-to-speech
- [x] Voice activity detection

### Week 3: Integrations
- [x] Cronofy calendar integration
- [x] S3 encrypted storage
- [x] QLDB audit logging
- [x] CRM webhook integration

### Week 4: Advanced Features
- [x] VIP routing
- [x] Human escalation
- [x] PII redaction
- [x] Prometheus metrics
- [x] A/B testing

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Write tests
5. Submit a pull request

## License

MIT License

## Support

For issues and questions, please refer to the project repository.
