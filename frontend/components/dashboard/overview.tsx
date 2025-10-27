"use client";

import { motion } from "framer-motion";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { 
  FileText, 
  Database, 
  TrendingUp, 
  Clock,
  CheckCircle,
  AlertCircle,
  DollarSign
} from "lucide-react";

const stats = [
  {
    title: "Total Documents",
    value: "1,234",
    change: "+12%",
    changeType: "positive",
    icon: FileText,
  },
  {
    title: "Processed Today",
    value: "89",
    change: "+5%",
    changeType: "positive",
    icon: CheckCircle,
  },
  {
    title: "Success Rate",
    value: "98.5%",
    change: "+0.2%",
    changeType: "positive",
    icon: TrendingUp,
  },
  {
    title: "Avg. Processing Time",
    value: "2.3s",
    change: "-0.5s",
    changeType: "positive",
    icon: Clock,
  },
];

const recentActivity = [
  {
    id: 1,
    type: "document",
    title: "Q3 Financial Report.pdf",
    status: "completed",
    timestamp: "2 minutes ago",
  },
  {
    id: 2,
    type: "query",
    title: "Revenue analysis query",
    status: "processing",
    timestamp: "5 minutes ago",
  },
  {
    id: 3,
    type: "document",
    title: "Balance Sheet.xlsx",
    status: "completed",
    timestamp: "12 minutes ago",
  },
  {
    id: 4,
    type: "error",
    title: "Invoice_2024.pdf",
    status: "failed",
    timestamp: "1 hour ago",
  },
];

export default function Overview() {
  return (
    <div className="space-y-6">
      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {stats.map((stat, index) => (
          <motion.div
            key={stat.title}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.1 }}
          >
            <Card>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium text-gray-600 dark:text-gray-400">
                  {stat.title}
                </CardTitle>
                <stat.icon className="h-4 w-4 text-gray-600 dark:text-gray-400" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold text-gray-900 dark:text-white">
                  {stat.value}
                </div>
                <p className={`text-xs ${
                  stat.changeType === "positive" 
                    ? "text-green-600 dark:text-green-400" 
                    : "text-red-600 dark:text-red-400"
                }`}>
                  {stat.change} from last month
                </p>
              </CardContent>
            </Card>
          </motion.div>
        ))}
      </div>

      {/* Recent Activity */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.4 }}
      >
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center">
              <Clock className="h-5 w-5 mr-2" />
              Recent Activity
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {recentActivity.map((activity) => (
                <div key={activity.id} className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <div className={`w-2 h-2 rounded-full ${
                      activity.status === "completed" 
                        ? "bg-green-500" 
                        : activity.status === "processing"
                        ? "bg-yellow-500"
                        : "bg-red-500"
                    }`} />
                    <div>
                      <p className="text-sm font-medium text-gray-900 dark:text-white">
                        {activity.title}
                      </p>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        {activity.timestamp}
                      </p>
                    </div>
                  </div>
                  <div className={`px-2 py-1 text-xs rounded-full ${
                    activity.status === "completed"
                      ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                      : activity.status === "processing"
                      ? "bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200"
                      : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                  }`}>
                    {activity.status}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
