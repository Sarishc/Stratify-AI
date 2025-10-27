"use client";

import FeatureCard from "@/components/FeatureCard";
import ScrollReveal from "@/components/ScrollReveal";
import { 
  FileText, 
  Search, 
  MessageSquare, 
  Database,
  Shield,
  Zap,
  BarChart3,
  Clock,
  Upload,
  CheckCircle,
  ArrowRight,
  Play,
  Brain,
  Target,
  Lock,
  TrendingUp,
  Users,
  Settings
} from "lucide-react";
import Link from "next/link";

const features = [
  {
    icon: FileText,
    title: "AI-Powered Document Extraction",
    description: "Transform unstructured financial documents into structured, queryable data using advanced OCR and vision-language models. Our AI achieves 94%+ accuracy with confidence scoring and visual highlighting.",
    details: [
      "Advanced OCR with LayoutLMv3 and Donut VLM",
      "Confidence scoring and visual highlighting",
      "Support for PDFs, images, Excel, and Word documents",
      "Adaptive schema inference and editing UI",
      "Batch processing capabilities"
    ]
  },
  {
    icon: Search,
    title: "Natural Language Query",
    description: "Ask questions about your financial data in plain English and get instant, accurate answers. Our LLM-powered query engine translates natural language to SQL automatically.",
    details: [
      "Plain English to SQL translation",
      "Real-time query execution",
      "Query history and favorites",
      "Export results to multiple formats",
      "Query optimization suggestions"
    ]
  },
  {
    icon: MessageSquare,
    title: "AI Chat Assistant",
    description: "Get instant help with data analysis, insights, and recommendations from our intelligent assistant. Powered by advanced language models for contextual understanding.",
    details: [
      "Contextual data analysis assistance",
      "Insight generation and recommendations",
      "Multi-turn conversation support",
      "Integration with your document library",
      "Customizable AI personality"
    ]
  },
  {
    icon: Database,
    title: "ETL Integration",
    description: "Seamlessly connect to your existing data infrastructure with pre-built connectors for major platforms. Automated data pipelines with monitoring and error handling.",
    details: [
      "Pre-built connectors for Snowflake, BigQuery, Redshift",
      "Automated data pipeline scheduling",
      "Real-time monitoring and alerting",
      "Error handling and retry logic",
      "Custom connector development"
    ]
  },
  {
    icon: Shield,
    title: "Enterprise Security",
    description: "Bank-grade security with encryption, audit trails, and compliance features for sensitive financial data. SOC 2 Type II compliant with enterprise SSO support.",
    details: [
      "End-to-end encryption at rest and in transit",
      "Comprehensive audit trails and logging",
      "SOC 2 Type II compliance",
      "Enterprise SSO integration",
      "Role-based access control"
    ]
  },
  {
    icon: Zap,
    title: "Real-time Processing",
    description: "Process documents in seconds with our optimized pipeline and get results instantly. Scalable infrastructure handles high-volume processing with auto-scaling.",
    details: [
      "Sub-3 second processing times",
      "Auto-scaling infrastructure",
      "Queue management and prioritization",
      "Real-time status updates",
      "Performance monitoring dashboard"
    ]
  },
  {
    icon: BarChart3,
    title: "Advanced Analytics",
    description: "Uncover insights and trends in your financial data with powerful visualization and reporting tools. Custom dashboards and automated report generation.",
    details: [
      "Interactive data visualizations",
      "Custom dashboard creation",
      "Automated report generation",
      "Trend analysis and forecasting",
      "Export to PowerPoint and PDF"
    ]
  },
  {
    icon: Clock,
    title: "Human-in-the-Loop",
    description: "Review and validate AI extractions with our intuitive interface for maximum accuracy. Collaborative workflows with approval processes and version control.",
    details: [
      "Intuitive review interface",
      "Collaborative approval workflows",
      "Version control and change tracking",
      "Quality assurance metrics",
      "Training data generation"
    ]
  }
];

const additionalFeatures = [
  {
    icon: Brain,
    title: "Machine Learning Pipeline",
    description: "Continuous learning from user feedback to improve extraction accuracy over time."
  },
  {
    icon: Target,
    title: "Custom Templates",
    description: "Create and share custom extraction templates for specific document types."
  },
  {
    icon: Lock,
    title: "Data Privacy",
    description: "On-premise deployment options and data residency controls for sensitive data."
  },
  {
    icon: TrendingUp,
    title: "Performance Analytics",
    description: "Detailed metrics on processing times, accuracy rates, and user engagement."
  },
  {
    icon: Users,
    title: "Team Collaboration",
    description: "Multi-user workspaces with role-based permissions and shared resources."
  },
  {
    icon: Settings,
    title: "API & Webhooks",
    description: "RESTful API and webhook support for seamless integration with existing systems."
  }
];

export default function FeaturesPage() {
  return (
    <div className="min-h-screen pt-16">
      {/* Hero Section */}
      <section className="section-padding">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center max-w-4xl mx-auto">
              <h1 className="text-5xl md:text-6xl font-bold mb-6">
                Powerful Features for{" "}
                <span className="gradient-text">Financial Data Intelligence</span>
              </h1>
              <p className="text-xl text-gray-400 mb-8 leading-relaxed">
                Discover how Stratify AI transforms your financial document processing with cutting-edge AI technology, 
                enterprise-grade security, and intuitive user experience.
              </p>
              <div className="flex flex-col sm:flex-row gap-4 justify-center">
                <Link href="/auth/signup" className="btn-primary group">
                  Start Free Trial
                  <ArrowRight className="ml-2 h-5 w-5 group-hover:translate-x-1 transition-transform" />
                </Link>
                <button className="btn-secondary group">
                  <Play className="mr-2 h-5 w-5 group-hover:scale-110 transition-transform" />
                  Watch Demo
                </button>
              </div>
            </div>
          </ScrollReveal>
        </div>
      </section>

      {/* Main Features Section */}
      <section className="section-padding bg-gray-900/50">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center mb-16">
              <h2 className="text-4xl md:text-5xl font-bold mb-6">
                Core <span className="gradient-text">Features</span>
              </h2>
              <p className="text-xl text-gray-400 max-w-3xl mx-auto">
                Everything you need to transform financial documents into actionable insights.
              </p>
            </div>
          </ScrollReveal>

          <div className="space-y-16">
            {features.map((feature, index) => (
              <ScrollReveal key={feature.title} delay={0.2 + index * 0.1}>
                <div className={`grid lg:grid-cols-2 gap-12 items-center ${
                  index % 2 === 1 ? 'lg:grid-flow-col-dense' : ''
                }`}>
                  <div className={index % 2 === 1 ? 'lg:col-start-2' : ''}>
                    <div className="inline-flex items-center px-4 py-2 rounded-full bg-violet-600/10 border border-violet-600/20 text-violet-400 text-sm font-medium mb-6">
                      <feature.icon className="h-4 w-4 mr-2" />
                      {feature.title}
                    </div>
                    <h3 className="text-3xl md:text-4xl font-bold text-white mb-6">
                      {feature.title}
                    </h3>
                    <p className="text-lg text-gray-400 mb-6 leading-relaxed">
                      {feature.description}
                    </p>
                    <ul className="space-y-3">
                      {feature.details.map((detail, detailIndex) => (
                        <li key={detailIndex} className="flex items-start space-x-3">
                          <CheckCircle className="h-5 w-5 text-green-400 mt-0.5 flex-shrink-0" />
                          <span className="text-gray-300">{detail}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className={index % 2 === 1 ? 'lg:col-start-1' : ''}>
                    <div className="glass-card rounded-2xl p-8 hover-lift">
                      <div className="aspect-video bg-gradient-to-br from-violet-600/20 to-purple-600/20 rounded-lg flex items-center justify-center">
                        <feature.icon className="h-24 w-24 text-violet-400" />
                      </div>
                    </div>
                  </div>
                </div>
              </ScrollReveal>
            ))}
          </div>
        </div>
      </section>

      {/* Additional Features Section */}
      <section className="section-padding">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center mb-16">
              <h2 className="text-4xl md:text-5xl font-bold mb-6">
                Additional <span className="gradient-text">Capabilities</span>
              </h2>
              <p className="text-xl text-gray-400 max-w-3xl mx-auto">
                Advanced features and integrations to power your financial data workflows.
              </p>
            </div>
          </ScrollReveal>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
            {additionalFeatures.map((feature, index) => (
              <ScrollReveal key={feature.title} delay={0.2 + index * 0.1}>
                <div className="glass-card rounded-xl p-6 hover-lift">
                  <div className="flex items-start space-x-4">
                    <div className="p-3 rounded-lg bg-violet-600/20 group-hover:bg-violet-600/30 transition-colors">
                      <feature.icon className="h-6 w-6 text-violet-400" />
                    </div>
                    <div>
                      <h3 className="text-lg font-semibold text-white mb-2">
                        {feature.title}
                      </h3>
                      <p className="text-gray-400 text-sm leading-relaxed">
                        {feature.description}
                      </p>
                    </div>
                  </div>
                </div>
              </ScrollReveal>
            ))}
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="section-padding bg-gradient-to-r from-violet-600/20 via-purple-600/20 to-indigo-600/20">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center max-w-4xl mx-auto">
              <h2 className="text-4xl md:text-5xl font-bold mb-6">
                Ready to Experience These <span className="gradient-text">Features?</span>
              </h2>
              <p className="text-xl text-gray-400 mb-8">
                Start your free trial today and see how Stratify AI can transform your financial document processing.
              </p>
              <div className="flex flex-col sm:flex-row gap-4 justify-center">
                <Link href="/auth/signup" className="btn-primary group">
                  Start Free Trial
                  <ArrowRight className="ml-2 h-5 w-5 group-hover:translate-x-1 transition-transform" />
                </Link>
                <Link href="/pricing" className="btn-secondary group">
                  View Pricing
                </Link>
              </div>
            </div>
          </ScrollReveal>
        </div>
      </section>
    </div>
  );
}
