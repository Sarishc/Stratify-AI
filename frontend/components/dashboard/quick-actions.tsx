"use client";

import { motion } from "framer-motion";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { 
  Upload, 
  Search, 
  MessageSquare, 
  Database,
  FileText,
  BarChart3,
  Settings,
  Zap
} from "lucide-react";

const quickActions = [
  {
    title: "Upload Document",
    description: "Upload PDFs, images, or Excel files for processing",
    icon: Upload,
    href: "/upload",
    color: "bg-blue-500 hover:bg-blue-600",
  },
  {
    title: "Natural Language Query",
    description: "Ask questions about your financial data",
    icon: Search,
    href: "/query",
    color: "bg-green-500 hover:bg-green-600",
  },
  {
    title: "AI Chat Assistant",
    description: "Get instant help with your data analysis",
    icon: MessageSquare,
    href: "/chat",
    color: "bg-purple-500 hover:bg-purple-600",
  },
  {
    title: "View Analytics",
    description: "Explore insights and trends in your data",
    icon: BarChart3,
    href: "/analytics",
    color: "bg-orange-500 hover:bg-orange-600",
  },
  {
    title: "ETL Configuration",
    description: "Set up data pipelines to external systems",
    icon: Database,
    href: "/etl",
    color: "bg-indigo-500 hover:bg-indigo-600",
  },
  {
    title: "Document Templates",
    description: "Browse and use pre-built extraction templates",
    icon: FileText,
    href: "/templates",
    color: "bg-pink-500 hover:bg-pink-600",
  },
];

const recentQueries = [
  "Show me revenue trends for Q3",
  "What are the top expenses this month?",
  "Compare profit margins by department",
  "Find all transactions over $10,000",
];

export default function QuickActions() {
  return (
    <div className="space-y-6">
      {/* Quick Actions Grid */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
      >
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center">
              <Zap className="h-5 w-5 mr-2" />
              Quick Actions
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {quickActions.map((action, index) => (
                <motion.div
                  key={action.title}
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: index * 0.1 }}
                >
                  <Button
                    asChild
                    className={`w-full h-auto p-4 flex flex-col items-start space-y-2 text-left ${action.color} text-white`}
                  >
                    <a href={action.href}>
                      <div className="flex items-center space-x-2">
                        <action.icon className="h-5 w-5" />
                        <span className="font-medium">{action.title}</span>
                      </div>
                      <p className="text-sm opacity-90 text-left">
                        {action.description}
                      </p>
                    </a>
                  </Button>
                </motion.div>
              ))}
            </div>
          </CardContent>
        </Card>
      </motion.div>

      {/* Recent Queries */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
      >
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center">
              <Search className="h-5 w-5 mr-2" />
              Recent Queries
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {recentQueries.map((query, index) => (
                <motion.div
                  key={index}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.4 + index * 0.1 }}
                  className="flex items-center justify-between p-3 bg-gray-50 dark:bg-gray-800 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors cursor-pointer"
                >
                  <span className="text-sm text-gray-700 dark:text-gray-300">
                    {query}
                  </span>
                  <Button variant="ghost" size="sm">
                    <Search className="h-4 w-4" />
                  </Button>
                </motion.div>
              ))}
            </div>
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
