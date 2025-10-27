#!/usr/bin/env python3
"""
Seed data script for Stratify AI
"""

import asyncio
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add the backend directory to the Python path
sys.path.append(str(Path(__file__).parent.parent / "backend"))

from sqlalchemy.orm import sessionmaker
from db.base import engine, Base
from models.user import User
from models.document import Document, Extraction, DocumentTemplate
from models.billing import SubscriptionPlan
from utils.security import get_password_hash

async def seed_data():
    """Seed the database with sample data"""
    
    print("🌱 Starting data seeding...")
    
    # Create all tables
    Base.metadata.create_all(bind=engine)
    print("✅ Database tables created")
    
    # Create session
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    
    try:
        # Create sample user
        user = User(
            email="demo@stratify.ai",
            username="demo_user",
            hashed_password=get_password_hash("demo123"),
            full_name="Demo User",
            role="admin",
            subscription_plan="pro",
            subscription_status="active"
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        print(f"✅ Created demo user: {user.email}")
        
        # Create subscription plans
        plans = [
            {
                "name": "Free",
                "description": "Perfect for getting started",
                "price_monthly": 0.0,
                "price_yearly": 0.0,
                "features": [
                    "5 documents per month",
                    "Basic extraction",
                    "Email support"
                ],
                "limits": {
                    "documents_per_month": 5,
                    "api_calls_per_month": 100
                }
            },
            {
                "name": "Pro",
                "description": "For growing businesses",
                "price_monthly": 29.0,
                "price_yearly": 290.0,
                "features": [
                    "100 documents per month",
                    "Advanced extraction",
                    "Priority support",
                    "API access",
                    "Custom schemas"
                ],
                "limits": {
                    "documents_per_month": 100,
                    "api_calls_per_month": 1000
                }
            },
            {
                "name": "Enterprise",
                "description": "For large organizations",
                "price_monthly": 99.0,
                "price_yearly": 990.0,
                "features": [
                    "Unlimited documents",
                    "Premium extraction",
                    "24/7 support",
                    "Full API access",
                    "Custom integrations",
                    "Dedicated account manager"
                ],
                "limits": {
                    "documents_per_month": -1,
                    "api_calls_per_month": -1
                }
            }
        ]
        
        for plan_data in plans:
            plan = SubscriptionPlan(**plan_data)
            db.add(plan)
        
        db.commit()
        print("✅ Created subscription plans")
        
        # Create sample documents
        sample_documents = [
            {
                "filename": "invoice_001.pdf",
                "original_filename": "Invoice_ABC_Company_2024.pdf",
                "file_path": "uploads/invoice_001.pdf",
                "file_size": 245760,
                "file_type": "pdf",
                "mime_type": "application/pdf",
                "status": "completed",
                "processing_status": "completed",
                "confidence_score": 0.94,
                "metadata": {
                    "pages": 1,
                    "language": "en"
                }
            },
            {
                "filename": "contract_001.pdf",
                "original_filename": "Service_Agreement_XYZ_Corp.pdf",
                "file_path": "uploads/contract_001.pdf",
                "file_size": 512000,
                "file_type": "pdf",
                "mime_type": "application/pdf",
                "status": "completed",
                "processing_status": "completed",
                "confidence_score": 0.87,
                "metadata": {
                    "pages": 3,
                    "language": "en"
                }
            },
            {
                "filename": "statement_001.pdf",
                "original_filename": "Bank_Statement_January_2024.pdf",
                "file_path": "uploads/statement_001.pdf",
                "file_size": 128000,
                "file_type": "pdf",
                "mime_type": "application/pdf",
                "status": "completed",
                "processing_status": "completed",
                "confidence_score": 0.91,
                "metadata": {
                    "pages": 1,
                    "language": "en"
                }
            }
        ]
        
        for doc_data in sample_documents:
            doc = Document(user_id=user.id, **doc_data)
            db.add(doc)
        
        db.commit()
        print("✅ Created sample documents")
        
        # Create sample extractions
        extractions = [
            {
                "document_id": 1,
                "user_id": user.id,
                "schema_name": "invoice",
                "extracted_data": {
                    "vendor": "ABC Company",
                    "amount": 1234.56,
                    "date": "2024-01-15",
                    "invoice_number": "INV-001",
                    "line_items": [
                        {
                            "description": "Consulting Services",
                            "quantity": 10,
                            "unit_price": 123.46,
                            "total": 1234.56
                        }
                    ]
                },
                "confidence_scores": {
                    "vendor": 0.95,
                    "amount": 0.98,
                    "date": 0.92,
                    "invoice_number": 0.89
                },
                "bounding_boxes": {
                    "vendor": [100, 50, 300, 80],
                    "amount": [400, 150, 500, 180],
                    "date": [100, 200, 250, 230]
                },
                "is_approved": True
            },
            {
                "document_id": 2,
                "user_id": user.id,
                "schema_name": "contract",
                "extracted_data": {
                    "parties": ["ABC Company", "XYZ Corp"],
                    "effective_date": "2024-01-01",
                    "expiration_date": "2024-12-31",
                    "amount": 50000.0,
                    "terms": "Annual service agreement with monthly payments"
                },
                "confidence_scores": {
                    "parties": 0.88,
                    "effective_date": 0.94,
                    "expiration_date": 0.91,
                    "amount": 0.96
                },
                "is_approved": True
            },
            {
                "document_id": 3,
                "user_id": user.id,
                "schema_name": "statement",
                "extracted_data": {
                    "account_number": "****1234",
                    "statement_date": "2024-01-31",
                    "balance": 5678.90,
                    "transactions": [
                        {
                            "date": "2024-01-30",
                            "description": "Deposit",
                            "amount": 1000.00,
                            "type": "credit"
                        },
                        {
                            "date": "2024-01-29",
                            "description": "Payment to ABC Company",
                            "amount": -500.00,
                            "type": "debit"
                        }
                    ]
                },
                "confidence_scores": {
                    "account_number": 0.93,
                    "statement_date": 0.97,
                    "balance": 0.95
                },
                "is_approved": True
            }
        ]
        
        for extraction_data in extractions:
            extraction = Extraction(**extraction_data)
            db.add(extraction)
        
        db.commit()
        print("✅ Created sample extractions")
        
        # Create document templates
        templates = [
            {
                "name": "Standard Invoice Template",
                "description": "Template for extracting data from standard invoices",
                "document_type": "invoice",
                "schema_definition": {
                    "fields": {
                        "vendor": {"type": "string", "required": True},
                        "amount": {"type": "number", "required": True},
                        "date": {"type": "string", "required": True},
                        "invoice_number": {"type": "string", "required": False}
                    }
                },
                "sample_documents": ["invoice_001.pdf"],
                "is_public": True,
                "created_by": user.id,
                "downloads_count": 15,
                "rating": 4.5
            },
            {
                "name": "Service Contract Template",
                "description": "Template for extracting data from service contracts",
                "document_type": "contract",
                "schema_definition": {
                    "fields": {
                        "parties": {"type": "array", "required": True},
                        "effective_date": {"type": "string", "required": True},
                        "expiration_date": {"type": "string", "required": False},
                        "amount": {"type": "number", "required": False}
                    }
                },
                "sample_documents": ["contract_001.pdf"],
                "is_public": True,
                "created_by": user.id,
                "downloads_count": 8,
                "rating": 4.2
            }
        ]
        
        for template_data in templates:
            template = DocumentTemplate(**template_data)
            db.add(template)
        
        db.commit()
        print("✅ Created document templates")
        
        print("\n🎉 Data seeding completed successfully!")
        print(f"📧 Demo user: demo@stratify.ai")
        print(f"🔑 Password: demo123")
        print(f"🌐 Dashboard: http://localhost:3000/dashboard")
        
    except Exception as e:
        print(f"❌ Error seeding data: {e}")
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(seed_data())
