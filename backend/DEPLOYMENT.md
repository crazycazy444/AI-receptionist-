# Deployment Guide - AI Receptionist

This guide covers deploying the AI Receptionist to production environments.

## Prerequisites

- Docker and Docker Compose installed
- AWS account with appropriate IAM permissions
- Twilio account with SIP trunking enabled
- ElevenLabs API key
- OpenAI API key
- Cronofy account
- Redis instance (or use Docker Compose)
- Domain name with SSL certificate

## AWS Resource Setup

### 1. S3 Bucket for Recordings

```bash
aws s3 mb s3://ai-receptionist-recordings --region us-east-1

# Enable versioning
aws s3api put-bucket-versioning \
  --bucket ai-receptionist-recordings \
  --versioning-configuration Status=Enabled

# Enable default encryption
aws s3api put-bucket-encryption \
  --bucket ai-receptionist-recordings \
  --server-side-encryption-configuration \
  '{
    "Rules": [{
      "ApplyServerSideEncryptionByDefault": {
        "SSEAlgorithm": "AES256"
      }
    }]
  }'
```

### 2. QLDB Ledger for Audit Logs

```bash
aws qldb create-ledger \
  --name ai-receptionist-audit \
  --region us-east-1 \
  --permissions-mode ALLOW_ALL

# Wait for ledger to be active (may take a few minutes)
aws qldb describe-ledger \
  --name ai-receptionist-audit \
  --region us-east-1
```

### 3. IAM User for Application

Create an IAM user with programmatic access and attach this policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:GetObject",
        "s3:DeleteObject",
        "s3:ListBucket"
      ],
      "Resource": [
        "arn:aws:s3:::ai-receptionist-recordings",
        "arn:aws:s3:::ai-receptionist-recordings/*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "qldb:SendCommand",
        "qldb:StartSession",
        "qldb:EndSession",
        "qldb:ListLedgers",
        "qldb:DescribeLedger"
      ],
      "Resource": "arn:aws:qldb:us-east-1:*:ledger/ai-receptionist-audit"
    }
  ]
}
```

## Twilio Setup

### 1. Configure SIP Trunk

1. Go to Twilio Console → Programmable Voice → SIP Trunking
2. Create a new SIP Trunk
3. Add your SIP credential list
4. Configure the SIP URI to point to your server

### 2. Set Up Webhooks

Configure these webhook URLs in Twilio:

- **Voice URL**: `https://your-domain.com/api/calls/incoming`
- **Fallback URL**: `https://your-domain.com/api/calls/incoming`

### 3. Get Your Credentials

From your Twilio console, save:
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- Your Twilio phone number

## Cronofy Setup

### 1. Create Application

1. Go to Cronofy Developer Portal
2. Create a new application
3. Configure redirect URIs
4. Save:
  - `CRONOFY_CLIENT_ID`
  - `CRONOFY_CLIENT_SECRET`

### 2. Generate Access Token

Use OAuth flow or generate a service account token for `CRONOFY_TOKEN`.

## Environment Configuration

Create a `.env` file in the `backend` directory:

```bash
# SIP Configuration
SIP_TRUNK=your_sip_trunk_address
SIP_USERNAME=your_sip_username
SIP_PASSWORD=your_sip_password

# API Keys
ELEVEN_API_KEY=your_elevenlabs_api_key
ELEVEN_VOICE_ID=your_cloned_voice_id
OPENAI_API_KEY=your_openai_api_key
TWILIO_ACCOUNT_SID=your_twilio_account_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_PHONE_NUMBER=+1234567890

# Calendar Integration
CRONOFY_TOKEN=your_cronofy_access_token
CRONOFY_CLIENT_ID=your_cronofy_client_id
CRONOFY_CLIENT_SECRET=your_cronofy_client_secret

# Redis (use separate Redis in production)
REDIS_URL=redis://your-redis-host:6379/0

# AWS Configuration
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=your_aws_access_key
AWS_SECRET_ACCESS_KEY=your_aws_secret_key
S3_BUCKET=ai-receptionist-recordings
QLDB_LEDGER=ai-receptionist-audit

# Encryption
ENCRYPTION_KEY=generate_with_openssl_rand_hex_32

# CRM Integration
CRM_WEBHOOK=https://n8n.yourdomain.com/webhook/crm

# Audio Configuration
LOUDNESS_LUFS=-18
SAMPLE_RATE=16000
CHANNELS=2

# Human Escalation
MAX_HUMAN_ESCALATION=12
HUMAN_PHONE_NUMBER=+1234567890

# VIP Routing
VIP_PHONE_NUMBERS=+15551234567,+15557654321
VIP_EXECUTIVE_MOBILE=+15559999999

# Language Detection
DEFAULT_LANGUAGE=en

# Application Settings
ENVIRONMENT=production
LOG_LEVEL=INFO

# Monitoring
PROMETHEUS_PORT=9090
ENABLE_METRICS=true
```

### Generate Encryption Key

```bash
openssl rand -hex 32
```

## Docker Deployment

### Build and Run

```bash
cd backend

# Build the image
docker build -t ai-receptionist:latest .

# Run with environment file
docker run -d \
  --name ai-receptionist \
  -p 8000:8000 \
  -p 9090:9090 \
  --env-file .env \
  ai-receptionist:latest
```

### Docker Compose

```bash
cd backend

# Start all services
docker-compose up -d

# View logs
docker-compose logs -f api

# Stop services
docker-compose down
```

## Production Considerations

### 1. Reverse Proxy with Nginx

Create an Nginx configuration:

```nginx
upstream ai_receptionist {
    server localhost:8000;
}

upstream prometheus {
    server localhost:9090;
}

upstream grafana {
    server localhost:3000;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    # API and WebSocket
    location /api/ {
        proxy_pass http://ai_receptionist;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 86400;
    }

    # Prometheus (restrict access)
    location /prometheus/ {
        auth_basic "Restricted";
        auth_basic_user_file /etc/nginx/.htpasswd;
        proxy_pass http://prometheus/;
    }

    # Grafana
    location /grafana/ {
        rewrite ^/grafana/(.*) /$1 break;
        proxy_pass http://grafana/;
    }
}
```

### 2. Using Secrets Manager

Instead of `.env` file, use Docker secrets:

```yaml
version: '3.8'

services:
  api:
    secrets:
      - eleven_api_key
      - openai_api_key
      - aws_access_key_id
      - aws_secret_access_key
      - encryption_key

secrets:
  eleven_api_key:
    file: ./secrets/eleven_api_key.txt
  openai_api_key:
    file: ./secrets/openai_api_key.txt
  # ... other secrets
```

### 3. Health Checks

Configure health check in your environment:

```bash
curl -f http://localhost:8000/health || exit 1
```

### 4. Logging

Configure structured logging for log aggregation:

```python
import structlog

structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)
```

### 5. Monitoring

Access Grafana dashboards:
- URL: `https://your-domain.com/grafana`
- Default credentials: `admin/admin` (change immediately)

Set up alerts in Prometheus for:
- High error rates (>5%)
- Long response times (>2s)
- Low confidence (<60%)
- High escalation rates (>20%)

## Scaling

### Horizontal Scaling

```bash
# Scale API instances
docker-compose up -d --scale api=3

# Or use Kubernetes for auto-scaling
kubectl scale deployment ai-receptionist --replicas=5
```

### Redis Cluster

For production, use Redis Cluster:

```bash
redis-cli --cluster create \
  redis-node-1:7000 \
  redis-node-2:7000 \
  redis-node-3:7000 \
  redis-node-4:7000 \
  redis-node-5:7000 \
  redis-node-6:7000 \
  --cluster-replicas 1
```

## Backup and Recovery

### S3 Backup

Enable versioning and set up lifecycle policies for old recordings.

### QLDB Backup

QLDB automatically maintains journal history. Export periodically:

```bash
aws qldb export-journal-to-s3 \
  --name ai-receptionist-audit \
  --inclusive-start-time 2024-01-01T00:00:00Z \
  --exclusive-end-time 2024-01-02T00:00:00Z \
  --role-arn arn:aws:iam::123456789012:role/QLDBExportRole \
  --bucket-name qldb-backups
```

## Security Checklist

- [ ] All API keys stored in secrets management
- [ ] Encryption key generated with sufficient entropy
- [ ] SSL/TLS enabled for all endpoints
- [ ] CORS restricted to trusted origins
- [ ] Rate limiting configured on API
- [ ] Network policies implemented
- [ ] Regular security audits scheduled
- [ ] Access logging enabled and monitored
- [ ] Backup procedures tested
- [ ] Incident response plan in place

## Troubleshooting

### Container Won't Start

```bash
# Check logs
docker logs ai-receptionist

# Check environment variables
docker exec ai-receptionist env

# Verify health
curl http://localhost:8000/health
```

### Twilio Webhooks Failing

1. Verify webhook URL is publicly accessible
2. Check Twilio webhook debugger
3. Ensure your domain has valid SSL
4. Review application logs for errors

### Redis Connection Issues

```bash
# Test Redis connection
redis-cli -h your-redis-host ping

# Check Redis logs
docker logs redis
```

### AWS Authentication Errors

- Verify IAM user credentials
- Check AWS region matches
- Ensure IAM user has correct permissions
- Verify credentials haven't expired

## Performance Optimization

### Caching

Add Redis caching for:
- Frequently accessed calendar data
- Voice synthesis results
- API rate limit responses

### Load Balancing

Use an application load balancer:
```bash
# AWS ALB
aws elbv2 create-load-balancer \
  --name ai-receptionist-alb \
  --subnets subnet-12345 subnet-67890 \
  --security-groups sg-12345
```

### CDN for Static Assets

Serve synthesized audio through CDN for better performance.

## Cost Optimization

- Use S3 lifecycle policies to archive old recordings
- Set up QLDB journal export and delete old data
- Monitor AWS costs regularly
- Consider reserved instances for predictable workloads

## Support

For issues or questions:
1. Check application logs
2. Review Prometheus metrics
3. Consult documentation
4. Open an issue on GitHub
