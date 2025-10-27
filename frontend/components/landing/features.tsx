"use client";

import { motion } from "framer-motion";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { 
  FileText, 
  Search, 
  MessageSquare, 
  Database,
  Shield,
  Zap,
  BarChart3,
  Clock
} from "lucide-react";

const features = [
  {
    title: "AI-Powered Document Extraction",
    description: "Transform unstructured financial documents into structured, queryable data using advanced OCR and vision-language models.",
    icon: FileText,
    color: "text-blue-600 dark:text-blue-400",
  },
  {
    title: "Natural Language Queries",
    description: "Ask questions about your financial data in plain English and get instant, accurate answers.",
    icon: Search,
    color: "text-green-600 dark:text-green-400",
  },
  {
    title: "AI Chat Assistant",
    description: "Get instant help with data analysis, insights, and recommendations from our intelligent assistant.",
    icon: MessageSquare,
    color: "text-purple-600 dark:text-purple-400",
  },
  {
    title: "ETL Integration",
    description: "Seamlessly connect to your existing data infrastructure with pre-built connectors for major platforms.",
    icon: Database,
    color: "text-orange-600 dark:text-orange-400",
  },
  {
    title: "Enterprise Security",
    description: "Bank-grade security with encryption, audit trails, and compliance features for sensitive financial data.",
    icon: Shield,
    color: "text-red-600 dark:text-red-400",
  },
  {
    title: "Real-time Processing",
    description: "Process documents in seconds with our optimized pipeline and get results instantly.",
    icon: Zap,
    color: "text-yellow-600 dark:text-yellow-400",
  },
  {
    title: "Advanced Analytics",
    description: "Uncover insights and trends in your financial data with powerful visualization and reporting tools.",
    icon: BarChart3,
    color: "text-indigo-600 dark:text-indigo-400",
  },
  {
    title: "Human-in-the-Loop",
    description: "Review and validate AI extractions with our intuitive interface for maximum accuracy.",
    icon: Clock,
    color: "text-pink-600 dark:text-pink-400",
  },
];

export default function Features() {
  return (
    <section className="py-20 bg-gray-50 dark:bg-gray-900">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center mb-16">
          <motion.h2
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="text-3xl md:text-4xl font-bold text-gray-900 dark:text-white mb-4"
          >
            Powerful Features for Financial Data Intelligence
          </motion.h2>
          <motion.p
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.1 }}
            className="text-xl text-gray-600 dark:text-gray-400 max-w-3xl mx-auto"
          >
            Transform your financial documents into actionable insights with our comprehensive suite of AI-powered tools.
          </motion.p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-8">
          {features.map((feature, index) => (
            <motion.div
              key={feature.title}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: index * 0.1 }}
              whileHover={{ y: -5 }}
            >
              <Card className="h-full hover:shadow-lg transition-shadow duration-300">
                <CardHeader className="text-center">
                  <div className={`mx-auto mb-4 p-3 rounded-full bg-gray-100 dark:bg-gray-800 w-fit`}>
                    <feature.icon className={`h-8 w-8 ${feature.color}`} />
                  </div>
                  <CardTitle className="text-lg font-semibold text-gray-900 dark:text-white">
                    {feature.title}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-gray-600 dark:text-gray-400 text-center">
                    {feature.description}
                  </p>
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}
