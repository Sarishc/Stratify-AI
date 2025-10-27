"use client";

import { motion } from "framer-motion";
import { useState } from "react";
import { 
  ChevronDown, 
  FileText, 
  Eye, 
  Zap, 
  Shield, 
  Cloud,
  Database,
  Brain,
  Target,
  Settings
} from "lucide-react";

const FeaturesAccordion = () => {
  const [activeIndex, setActiveIndex] = useState(0);

  const features = [
    {
      title: "Multi-format Data Ingestion",
      description: "Ingest PDFs, slides, spreadsheets, and wikis effortlessly. Our platform supports 50+ file formats with intelligent parsing and preprocessing.",
      icon: FileText,
      details: [
        "PDF documents with complex layouts",
        "PowerPoint presentations and slides",
        "Excel spreadsheets and CSV files",
        "Word documents and text files",
        "Images with OCR capabilities",
        "Web pages and wikis"
      ]
    },
    {
      title: "Vision Model-based Structuring",
      description: "Advanced computer vision models understand document layout, tables, and hierarchy to extract structured data with 99.2% accuracy.",
      icon: Eye,
      details: [
        "LayoutLMv3 for document understanding",
        "Table extraction and parsing",
        "Hierarchical content organization",
        "Visual element recognition",
        "Multi-page document processing",
        "Handwriting and printed text OCR"
      ]
    },
    {
      title: "High Accuracy & Low Latency",
      description: "Process documents in under 2 seconds with enterprise-grade accuracy. Optimized for production workloads and real-time processing.",
      icon: Zap,
      details: [
        "Sub-2 second processing time",
        "99.2% accuracy rate",
        "Concurrent processing support",
        "GPU acceleration available",
        "Caching for faster repeat processing",
        "Real-time progress tracking"
      ]
    },
    {
      title: "Confidence Score based Reinforcement",
      description: "AI-powered confidence scoring with human-in-the-loop validation ensures data quality and continuous model improvement.",
      icon: Target,
      details: [
        "Confidence scoring for each extraction",
        "Human validation workflows",
        "Model retraining with feedback",
        "Quality assurance pipelines",
        "Anomaly detection and flagging",
        "Continuous learning capabilities"
      ]
    },
    {
      title: "Flexible Cloud & On-prem Deployments",
      description: "Deploy anywhere - from cloud SaaS to on-premises infrastructure. Full control over your data and processing environment.",
      icon: Cloud,
      details: [
        "AWS, GCP, and Azure support",
        "On-premises deployment options",
        "Docker containerization",
        "Kubernetes orchestration",
        "Hybrid cloud configurations",
        "Data residency compliance"
      ]
    }
  ];

  return (
    <section id="features" className="section-padding bg-[#0B0B0F]">
      <div className="container-custom">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
          viewport={{ once: true }}
          className="text-center mb-16"
        >
          <h2 className="text-4xl md:text-5xl font-bold text-white mb-6">
            Our <span className="gradient-text">Features</span>
          </h2>
          <p className="text-xl text-gray-300 max-w-3xl mx-auto">
            Powerful AI-driven document processing capabilities designed for enterprise needs
          </p>
        </motion.div>

        <div className="grid lg:grid-cols-2 gap-12 items-start">
          {/* Accordion */}
          <div className="space-y-4">
            {features.map((feature, index) => {
              const Icon = feature.icon;
              const isActive = activeIndex === index;
              
              return (
                <motion.div
                  key={index}
                  initial={{ opacity: 0, x: -20 }}
                  whileInView={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.5, delay: index * 0.1 }}
                  viewport={{ once: true }}
                  className="border border-gray-800 rounded-2xl overflow-hidden hover:border-[#A7E8E8]/30 transition-all duration-300"
                >
                  <button
                    onClick={() => setActiveIndex(index)}
                    className={`w-full p-6 text-left transition-all duration-300 ${
                      isActive 
                        ? "bg-[#A7E8E8]/10 border-l-4 border-[#A7E8E8]" 
                        : "hover:bg-gray-900/50"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-4">
                        <div className={`p-3 rounded-xl ${
                          isActive 
                            ? "bg-[#A7E8E8]/20 text-[#A7E8E8]" 
                            : "bg-gray-800 text-gray-400"
                        }`}>
                          <Icon className="h-6 w-6" />
                        </div>
                        <div>
                          <h3 className="text-lg font-semibold text-white mb-2">
                            {feature.title}
                          </h3>
                          <p className="text-gray-300 text-sm">
                            {feature.description}
                          </p>
                        </div>
                      </div>
                      <ChevronDown 
                        className={`h-5 w-5 text-gray-400 transition-transform duration-300 ${
                          isActive ? "rotate-180" : ""
                        }`} 
                      />
                    </div>
                  </button>
                  
                  {isActive && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: "auto" }}
                      exit={{ opacity: 0, height: 0 }}
                      transition={{ duration: 0.3 }}
                      className="px-6 pb-6"
                    >
                      <div className="space-y-3">
                        {feature.details.map((detail, detailIndex) => (
                          <motion.div
                            key={detailIndex}
                            initial={{ opacity: 0, x: -10 }}
                            animate={{ opacity: 1, x: 0 }}
                            transition={{ duration: 0.3, delay: detailIndex * 0.1 }}
                            className="flex items-center space-x-3"
                          >
                            <div className="w-2 h-2 bg-[#A7E8E8] rounded-full" />
                            <span className="text-gray-300 text-sm">{detail}</span>
                          </motion.div>
                        ))}
                      </div>
                    </motion.div>
                  )}
                </motion.div>
              );
            })}
          </div>

          {/* Visual Representation */}
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            whileInView={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.8 }}
            viewport={{ once: true }}
            className="relative"
          >
            <div className="sticky top-24">
              <div className="relative w-full h-96 bg-gradient-to-br from-[#A7E8E8]/10 to-[#7C3AED]/10 rounded-3xl border border-[#A7E8E8]/20 p-8">
                {activeIndex === 0 && (
                  <motion.div
                    initial={{ opacity: 0, scale: 0.8 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ duration: 0.5 }}
                    className="flex flex-col items-center justify-center h-full space-y-6"
                  >
                    <FileText className="h-16 w-16 text-[#A7E8E8]" />
                    <h3 className="text-2xl font-bold text-white">Multi-format Support</h3>
                    <div className="grid grid-cols-3 gap-4">
                      {["PDF", "PPT", "XLS", "DOC", "IMG", "WEB"].map((format, i) => (
                        <motion.div
                          key={format}
                          initial={{ opacity: 0, y: 20 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.3, delay: i * 0.1 }}
                          className="p-3 bg-[#A7E8E8]/20 rounded-lg text-center"
                        >
                          <span className="text-sm font-semibold text-[#A7E8E8]">{format}</span>
                        </motion.div>
                      ))}
                    </div>
                  </motion.div>
                )}

                {activeIndex === 1 && (
                  <motion.div
                    initial={{ opacity: 0, scale: 0.8 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ duration: 0.5 }}
                    className="flex flex-col items-center justify-center h-full space-y-6"
                  >
                    <Eye className="h-16 w-16 text-[#7C3AED]" />
                    <h3 className="text-2xl font-bold text-white">Vision Processing</h3>
                    <div className="w-full space-y-3">
                      <div className="h-2 bg-[#7C3AED]/30 rounded-full overflow-hidden">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{ width: "95%" }}
                          transition={{ duration: 1, delay: 0.5 }}
                          className="h-full bg-[#7C3AED] rounded-full"
                        />
                      </div>
                      <p className="text-sm text-gray-300 text-center">99.2% Accuracy</p>
                    </div>
                  </motion.div>
                )}

                {activeIndex === 2 && (
                  <motion.div
                    initial={{ opacity: 0, scale: 0.8 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ duration: 0.5 }}
                    className="flex flex-col items-center justify-center h-full space-y-6"
                  >
                    <Zap className="h-16 w-16 text-[#A7E8E8]" />
                    <h3 className="text-2xl font-bold text-white">High Performance</h3>
                    <div className="text-center">
                      <div className="text-4xl font-bold text-[#A7E8E8]">&lt;2s</div>
                      <p className="text-sm text-gray-300">Processing Time</p>
                    </div>
                  </motion.div>
                )}

                {activeIndex === 3 && (
                  <motion.div
                    initial={{ opacity: 0, scale: 0.8 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ duration: 0.5 }}
                    className="flex flex-col items-center justify-center h-full space-y-6"
                  >
                    <Target className="h-16 w-16 text-[#7C3AED]" />
                    <h3 className="text-2xl font-bold text-white">Confidence Scoring</h3>
                    <div className="w-full space-y-3">
                      <div className="flex justify-between text-sm text-gray-300">
                        <span>Low</span>
                        <span>High</span>
                      </div>
                      <div className="h-2 bg-[#7C3AED]/30 rounded-full overflow-hidden">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{ width: "92%" }}
                          transition={{ duration: 1, delay: 0.5 }}
                          className="h-full bg-gradient-to-r from-[#A7E8E8] to-[#7C3AED] rounded-full"
                        />
                      </div>
                    </div>
                  </motion.div>
                )}

                {activeIndex === 4 && (
                  <motion.div
                    initial={{ opacity: 0, scale: 0.8 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ duration: 0.5 }}
                    className="flex flex-col items-center justify-center h-full space-y-6"
                  >
                    <Cloud className="h-16 w-16 text-[#A7E8E8]" />
                    <h3 className="text-2xl font-bold text-white">Flexible Deployment</h3>
                    <div className="grid grid-cols-2 gap-4">
                      {["Cloud", "On-prem", "Hybrid", "Edge"].map((deploy, i) => (
                        <motion.div
                          key={deploy}
                          initial={{ opacity: 0, y: 20 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.3, delay: i * 0.1 }}
                          className="p-3 bg-[#A7E8E8]/20 rounded-lg text-center"
                        >
                          <span className="text-sm font-semibold text-[#A7E8E8]">{deploy}</span>
                        </motion.div>
                      ))}
                    </div>
                  </motion.div>
                )}
              </div>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
};

export default FeaturesAccordion;
