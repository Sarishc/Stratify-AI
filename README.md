# Stratify AI

An AI-powered platform that transforms unstructured financial documents into structured, queryable, and compliance-ready insights.

## 🚀 Quick Start

1. **Clone and setup environment:**
   ```bash
   git clone <repo-url>
   cd Finsight-AI
   cp env.example .env
   # Edit .env with your API keys
   ```

2. **Run with Docker (Recommended):**
   ```bash
   ./scripts/run_local.sh
   ```

   Or manually:
   ```bash
   docker-compose up
   ```

3. **Access the application:**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Docs: http://localhost:8000/docs

4. **Demo Credentials:**
   - Email: demo@stratify.ai
   - Password: demo123

## 🧱 Tech Stack

### Frontend
- Next.js 14 (App Router) + TypeScript
- Tailwind CSS + ShadCN/UI
- Framer Motion + Recharts
- Stripe Checkout + Supabase Auth

### Backend
- FastAPI (Python 3.11)
- SQLAlchemy + PostgreSQL
- LangChain/OpenAI/Anthropic LLMs
- LayoutLMv3/Donut VLM
- Celery + Redis

### Infrastructure
- Docker + docker-compose
- Terraform + AWS ECS/RDS/S3
- GitHub Actions CI/CD

## 🎯 Core Features

1. **Document Upload & Extraction** - Drag-drop PDFs/images → OCR + VLM pipeline
2. **Review & Audit Trail** - Versioned records with source coordinates
3. **ETL Connectors** - Configure destinations (Snowflake, BigQuery, Redshift, S3)
4. **Natural Language SQL Interface** - "Show all invoices > $10K from Q3"
5. **Human-in-the-Loop Review** - Review dashboard with approve/reject/correct
6. **Compliance & Security** - PII redaction, SOC2/GDPR mode
7. **Monitoring Dashboard** - Metrics and analytics
8. **Template Marketplace** - Upload/share extraction templates
9. **AI Chat Assistant** - "Summarize Q2 trends" with retrieval
10. **Stripe Billing** - Usage-based pricing per document/API call

## 📁 Project Structure

```
StratifyAI/
├── frontend/          # Next.js App
├── backend/           # FastAPI Server
├── ml/               # ML Pipeline
├── etl/              # ETL Connectors
├── infra/            # Infrastructure
├── scripts/          # Utilities
└── README.md
```

## 🔧 Environment Variables

See `.env.example` for required environment variables.

## 🚀 Deployment

### Local Development
```bash
docker-compose up
```

### Production (AWS)
```bash
cd infra/terraform
terraform init
terraform plan
terraform apply
```

## 📊 Demo Data

Run the seed script to populate with sample financial documents:
```bash
python scripts/seed_data.py
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## 📄 License

MIT License - see LICENSE file for details.
