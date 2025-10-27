"use client";

import { motion } from "framer-motion";
import { Upload, Settings, Rocket, ArrowRight, CheckCircle } from "lucide-react";

const HowWeDoIt = () => {
  const steps = [
    {
      number: "01",
      title: "Bring your own data",
      description: "Ingest from sources (S3, GCS, Azure)",
      icon: Upload,
      details: [
        "Connect to your data sources",
        "Secure authentication & encryption",
        "Automatic file format detection",
        "Batch and real-time processing"
      ]
    },
    {
      number: "02", 
      title: "Structure & Transform",
      description: "Parse into LLM-ready formats",
      icon: Settings,
      details: [
        "AI-powered document understanding",
        "Table and layout extraction",
        "Metadata enrichment",
        "Quality validation & scoring"
      ]
    },
    {
      number: "03",
      title: "Deploy & Scale",
      description: "Cloud/on-prem secure parsing",
      icon: Rocket,
      details: [
        "Flexible deployment options",
        "Auto-scaling infrastructure",
        "Real-time monitoring",
        "Enterprise security & compliance"
      ]
    }
  ];

  return (
    <section className="section-padding bg-gray-900/50">
      <div className="container-custom">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
          viewport={{ once: true }}
          className="text-center mb-20"
        >
          <h2 className="text-4xl md:text-5xl font-bold text-white mb-6">
            How We <span className="gradient-text">Do It?</span>
          </h2>
          <p className="text-xl text-gray-300 max-w-3xl mx-auto">
            A simple three-step process to transform your unstructured data into AI-ready insights
          </p>
        </motion.div>

        <div className="relative">
          {/* Connection Line */}
          <div className="hidden lg:block absolute top-24 left-0 right-0 h-0.5 bg-gradient-to-r from-[#A7E8E8] via-[#7C3AED] to-[#A7E8E8] opacity-30" />
          
          {/* Steps */}
          <div className="grid lg:grid-cols-3 gap-8 lg:gap-12">
            {steps.map((step, index) => {
              const Icon = step.icon;
              
              return (
                <motion.div
                  key={index}
                  initial={{ opacity: 0, y: 50 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.8, delay: index * 0.2 }}
                  viewport={{ once: true }}
                  className="relative group"
                >
                  {/* Step Number */}
                  <motion.div
                    initial={{ scale: 0 }}
                    whileInView={{ scale: 1 }}
                    transition={{ duration: 0.5, delay: index * 0.2 + 0.3 }}
                    viewport={{ once: true }}
                    className="absolute -top-4 left-1/2 transform -translate-x-1/2 w-16 h-16 bg-gradient-to-br from-[#A7E8E8] to-[#7C3AED] rounded-full flex items-center justify-center z-10"
                  >
                    <span className="text-2xl font-bold text-black">{step.number}</span>
                  </motion.div>

                  {/* Card */}
                  <div className="bg-[#0B0B0F] border border-gray-800 rounded-3xl p-8 pt-16 hover:border-[#A7E8E8]/30 transition-all duration-300 group-hover:shadow-2xl group-hover:shadow-[#A7E8E8]/10">
                    {/* Icon */}
                    <motion.div
                      whileHover={{ scale: 1.1, rotate: 5 }}
                      className="w-16 h-16 bg-[#A7E8E8]/10 rounded-2xl flex items-center justify-center mb-6 group-hover:bg-[#A7E8E8]/20 transition-colors duration-300"
                    >
                      <Icon className="h-8 w-8 text-[#A7E8E8]" />
                    </motion.div>

                    {/* Content */}
                    <h3 className="text-2xl font-bold text-white mb-4 group-hover:text-[#A7E8E8] transition-colors duration-300">
                      {step.title}
                    </h3>
                    <p className="text-gray-300 mb-6 leading-relaxed">
                      {step.description}
                    </p>

                    {/* Details */}
                    <div className="space-y-3">
                      {step.details.map((detail, detailIndex) => (
                        <motion.div
                          key={detailIndex}
                          initial={{ opacity: 0, x: -20 }}
                          whileInView={{ opacity: 1, x: 0 }}
                          transition={{ duration: 0.3, delay: detailIndex * 0.1 }}
                          viewport={{ once: true }}
                          className="flex items-center space-x-3"
                        >
                          <CheckCircle className="h-4 w-4 text-[#A7E8E8] flex-shrink-0" />
                          <span className="text-sm text-gray-400">{detail}</span>
                        </motion.div>
                      ))}
                    </div>

                    {/* Arrow for mobile */}
                    {index < steps.length - 1 && (
                      <div className="lg:hidden flex justify-center mt-8">
                        <ArrowRight className="h-6 w-6 text-[#A7E8E8]/50" />
                      </div>
                    )}
                  </div>
                </motion.div>
              );
            })}
          </div>

          {/* Process Flow Visualization */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, delay: 0.5 }}
            viewport={{ once: true }}
            className="mt-20 text-center"
          >
            <div className="inline-flex items-center space-x-4 bg-[#0B0B0F] border border-gray-800 rounded-2xl px-8 py-4">
              <div className="flex items-center space-x-2">
                <div className="w-3 h-3 bg-[#A7E8E8] rounded-full animate-pulse" />
                <span className="text-sm text-gray-300">Processing</span>
              </div>
              <ArrowRight className="h-4 w-4 text-gray-400" />
              <div className="flex items-center space-x-2">
                <div className="w-3 h-3 bg-[#7C3AED] rounded-full animate-pulse" />
                <span className="text-sm text-gray-300">Structuring</span>
              </div>
              <ArrowRight className="h-4 w-4 text-gray-400" />
              <div className="flex items-center space-x-2">
                <div className="w-3 h-3 bg-[#A7E8E8] rounded-full animate-pulse" />
                <span className="text-sm text-gray-300">Ready</span>
              </div>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
};

export default HowWeDoIt;
