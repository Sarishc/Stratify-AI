"use client";

import { useState } from "react";
import ScrollReveal from "@/components/ScrollReveal";
import { 
  Upload, 
  Search, 
  MessageSquare, 
  BarChart3,
  FileText,
  Settings,
  Bell,
  User,
  Menu,
  X,
  Plus,
  Filter,
  Download,
  Eye,
  Edit,
  Trash2,
  CheckCircle,
  Clock,
  AlertCircle
} from "lucide-react";

const recentDocuments = [
  {
    id: 1,
    name: "Q3 Financial Report.pdf",
    status: "completed",
    accuracy: 96,
    processedAt: "2 minutes ago",
    pages: 24,
    extractedFields: 156
  },
  {
    id: 2,
    name: "Invoice_2024_001.pdf",
    status: "processing",
    accuracy: null,
    processedAt: "Processing...",
    pages: 2,
    extractedFields: null
  },
  {
    id: 3,
    name: "Contract_Agreement.docx",
    status: "completed",
    accuracy: 94,
    processedAt: "1 hour ago",
    pages: 8,
    extractedFields: 89
  },
  {
    id: 4,
    name: "Expense_Report.xlsx",
    status: "error",
    accuracy: null,
    processedAt: "Failed",
    pages: 1,
    extractedFields: null
  }
];

const quickActions = [
  {
    title: "Upload Documents",
    description: "Process new financial documents",
    icon: Upload,
    color: "from-violet-600 to-purple-600",
    href: "/dashboard/upload"
  },
  {
    title: "Query Data",
    description: "Ask questions about your data",
    icon: Search,
    color: "from-blue-600 to-cyan-600",
    href: "/dashboard/query"
  },
  {
    title: "AI Assistant",
    description: "Get help with data analysis",
    icon: MessageSquare,
    color: "from-green-600 to-emerald-600",
    href: "/dashboard/chat"
  },
  {
    title: "Analytics",
    description: "View insights and reports",
    icon: BarChart3,
    color: "from-orange-600 to-red-600",
    href: "/dashboard/analytics"
  }
];

const stats = [
  { label: "Documents Processed", value: "1,247", change: "+12%", trend: "up" },
  { label: "Average Accuracy", value: "94.2%", change: "+2.1%", trend: "up" },
  { label: "Processing Time", value: "2.3s", change: "-0.5s", trend: "up" },
  { label: "Active Users", value: "23", change: "+3", trend: "up" }
];

export default function DashboardPage() {
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const getStatusIcon = (status: string) => {
    switch (status) {
      case "completed":
        return <CheckCircle className="h-5 w-5 text-green-400" />;
      case "processing":
        return <Clock className="h-5 w-5 text-yellow-400 animate-pulse" />;
      case "error":
        return <AlertCircle className="h-5 w-5 text-red-400" />;
      default:
        return <Clock className="h-5 w-5 text-gray-400" />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case "completed":
        return "text-green-400 bg-green-400/10";
      case "processing":
        return "text-yellow-400 bg-yellow-400/10";
      case "error":
        return "text-red-400 bg-red-400/10";
      default:
        return "text-gray-400 bg-gray-400/10";
    }
  };

  return (
    <div className="min-h-screen bg-gray-900">
      {/* Sidebar */}
      <div className={`fixed inset-y-0 left-0 z-50 w-64 bg-gray-800 transform transition-transform duration-300 ease-in-out ${
        sidebarOpen ? 'translate-x-0' : '-translate-x-full'
      } lg:translate-x-0`}>
        <div className="flex items-center justify-between h-16 px-6 border-b border-gray-700">
          <h1 className="text-xl font-bold text-white">Stratify AI</h1>
          <button
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden text-gray-400 hover:text-white"
          >
            <X className="h-6 w-6" />
          </button>
        </div>
        <nav className="mt-8 px-4">
          <div className="space-y-2">
            <a href="#" className="flex items-center px-4 py-3 text-white bg-violet-600/20 rounded-lg">
              <BarChart3 className="h-5 w-5 mr-3" />
              Dashboard
            </a>
            <a href="#" className="flex items-center px-4 py-3 text-gray-400 hover:text-white hover:bg-gray-700/50 rounded-lg transition-colors">
              <Upload className="h-5 w-5 mr-3" />
              Upload
            </a>
            <a href="#" className="flex items-center px-4 py-3 text-gray-400 hover:text-white hover:bg-gray-700/50 rounded-lg transition-colors">
              <Search className="h-5 w-5 mr-3" />
              Query
            </a>
            <a href="#" className="flex items-center px-4 py-3 text-gray-400 hover:text-white hover:bg-gray-700/50 rounded-lg transition-colors">
              <MessageSquare className="h-5 w-5 mr-3" />
              Chat
            </a>
            <a href="#" className="flex items-center px-4 py-3 text-gray-400 hover:text-white hover:bg-gray-700/50 rounded-lg transition-colors">
              <FileText className="h-5 w-5 mr-3" />
              Documents
            </a>
            <a href="#" className="flex items-center px-4 py-3 text-gray-400 hover:text-white hover:bg-gray-700/50 rounded-lg transition-colors">
              <Settings className="h-5 w-5 mr-3" />
              Settings
            </a>
          </div>
        </nav>
      </div>

      {/* Main Content */}
      <div className="lg:ml-64">
        {/* Top Navigation */}
        <header className="bg-gray-800 border-b border-gray-700 px-6 py-4">
          <div className="flex items-center justify-between">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden text-gray-400 hover:text-white"
            >
              <Menu className="h-6 w-6" />
            </button>
            <div className="flex items-center space-x-4">
              <button className="text-gray-400 hover:text-white">
                <Bell className="h-6 w-6" />
              </button>
              <div className="flex items-center space-x-3">
                <div className="w-8 h-8 bg-violet-600 rounded-full flex items-center justify-center">
                  <User className="h-5 w-5 text-white" />
                </div>
                <span className="text-white font-medium">John Doe</span>
              </div>
            </div>
          </div>
        </header>

        {/* Dashboard Content */}
        <main className="p-6">
          {/* Welcome Section */}
          <ScrollReveal delay={0.2}>
            <div className="mb-8">
              <h1 className="text-3xl font-bold text-white mb-2">Welcome back, John!</h1>
              <p className="text-gray-400">Here's what's happening with your financial documents today.</p>
            </div>
          </ScrollReveal>

          {/* Stats Grid */}
          <ScrollReveal delay={0.4}>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
              {stats.map((stat, index) => (
                <div key={stat.label} className="glass-card rounded-xl p-6 hover-lift">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-gray-400 mb-1">{stat.label}</p>
                      <p className="text-2xl font-bold text-white">{stat.value}</p>
                    </div>
                    <div className={`text-sm font-medium ${
                      stat.trend === 'up' ? 'text-green-400' : 'text-red-400'
                    }`}>
                      {stat.change}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </ScrollReveal>

          {/* Quick Actions */}
          <ScrollReveal delay={0.6}>
            <div className="mb-8">
              <h2 className="text-xl font-semibold text-white mb-4">Quick Actions</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {quickActions.map((action, index) => (
                  <a
                    key={action.title}
                    href={action.href}
                    className="glass-card rounded-xl p-6 hover-lift group"
                  >
                    <div className={`w-12 h-12 rounded-lg bg-gradient-to-r ${action.color} flex items-center justify-center mb-4 group-hover:scale-110 transition-transform`}>
                      <action.icon className="h-6 w-6 text-white" />
                    </div>
                    <h3 className="text-lg font-semibold text-white mb-2">{action.title}</h3>
                    <p className="text-gray-400 text-sm">{action.description}</p>
                  </a>
                ))}
              </div>
            </div>
          </ScrollReveal>

          {/* Recent Documents */}
          <ScrollReveal delay={0.8}>
            <div className="mb-8">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-xl font-semibold text-white">Recent Documents</h2>
                <button className="btn-secondary text-sm px-4 py-2">
                  <Plus className="h-4 w-4 mr-2" />
                  Upload New
                </button>
              </div>
              <div className="glass-card rounded-xl overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead className="bg-gray-800/50">
                      <tr>
                        <th className="text-left py-4 px-6 text-gray-400 font-medium">Document</th>
                        <th className="text-left py-4 px-6 text-gray-400 font-medium">Status</th>
                        <th className="text-left py-4 px-6 text-gray-400 font-medium">Accuracy</th>
                        <th className="text-left py-4 px-6 text-gray-400 font-medium">Processed</th>
                        <th className="text-left py-4 px-6 text-gray-400 font-medium">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-700">
                      {recentDocuments.map((doc) => (
                        <tr key={doc.id} className="hover:bg-gray-800/50 transition-colors">
                          <td className="py-4 px-6">
                            <div className="flex items-center space-x-3">
                              <FileText className="h-5 w-5 text-gray-400" />
                              <div>
                                <p className="text-white font-medium">{doc.name}</p>
                                <p className="text-sm text-gray-400">{doc.pages} pages • {doc.extractedFields || 0} fields</p>
                              </div>
                            </div>
                          </td>
                          <td className="py-4 px-6">
                            <div className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(doc.status)}`}>
                              {getStatusIcon(doc.status)}
                              <span className="ml-2 capitalize">{doc.status}</span>
                            </div>
                          </td>
                          <td className="py-4 px-6">
                            <span className="text-white">
                              {doc.accuracy ? `${doc.accuracy}%` : '-'}
                            </span>
                          </td>
                          <td className="py-4 px-6">
                            <span className="text-gray-400">{doc.processedAt}</span>
                          </td>
                          <td className="py-4 px-6">
                            <div className="flex items-center space-x-2">
                              <button className="text-gray-400 hover:text-white transition-colors">
                                <Eye className="h-4 w-4" />
                              </button>
                              <button className="text-gray-400 hover:text-white transition-colors">
                                <Edit className="h-4 w-4" />
                              </button>
                              <button className="text-gray-400 hover:text-red-400 transition-colors">
                                <Trash2 className="h-4 w-4" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </ScrollReveal>

          {/* Activity Feed */}
          <ScrollReveal delay={1.0}>
            <div>
              <h2 className="text-xl font-semibold text-white mb-4">Recent Activity</h2>
              <div className="glass-card rounded-xl p-6">
                <div className="space-y-4">
                  <div className="flex items-start space-x-3">
                    <div className="w-2 h-2 bg-green-400 rounded-full mt-2"></div>
                    <div>
                      <p className="text-white">Q3 Financial Report.pdf processed successfully</p>
                      <p className="text-sm text-gray-400">2 minutes ago • 96% accuracy</p>
                    </div>
                  </div>
                  <div className="flex items-start space-x-3">
                    <div className="w-2 h-2 bg-yellow-400 rounded-full mt-2"></div>
                    <div>
                      <p className="text-white">Invoice_2024_001.pdf is being processed</p>
                      <p className="text-sm text-gray-400">5 minutes ago • Processing...</p>
                    </div>
                  </div>
                  <div className="flex items-start space-x-3">
                    <div className="w-2 h-2 bg-blue-400 rounded-full mt-2"></div>
                    <div>
                      <p className="text-white">New query executed: "Show me all invoices over $10,000"</p>
                      <p className="text-sm text-gray-400">1 hour ago • 23 results found</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </ScrollReveal>
        </main>
      </div>

      {/* Mobile Overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black bg-opacity-50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}
    </div>
  );
}