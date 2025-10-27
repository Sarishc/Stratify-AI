"use client";

import { motion } from "framer-motion";
import { Eye, Brain, Layers, ArrowRight, CheckCircle } from "lucide-react";

const SolutionCards = () => {
  const solutions = [
    {
      title: "Dual Stream Architecture",
      description: "Vision model understands text + tables + hierarchy",
      icon: Eye,
      features: [
        "Parallel text and visual processing",
        "Hierarchical content understanding",
        "Table structure recognition",
        "Layout-aware extraction",
        "Multi-modal data fusion"
      ],
      gradient: "from-[#A7E8E8] to-[#7C3AED]"
    },
    {
      title: "Domain-aware Decoder",
      description: "Understands financial ontology and terminology",
      icon: Brain,
      features: [
        "Financial document expertise",
        "Industry-specific terminology",
        "Context-aware processing",
        "Semantic understanding",
        "Custom model fine-tuning"
      ],
      gradient: "from-[#7C3AED] to-[#A7E8E8]"
    },
    {
      title: "Hierarchical Indexing",
      description: "Parent-child mapping for faster retrieval",
      icon: Layers,
      features: [
        "Document structure mapping",
        "Fast content retrieval",
        "Nested data organization",
        "Efficient search algorithms",
        "Scalable indexing system"
      ],
      gradient: "from-[#A7E8E8] via-[#7C3AED] to-[#A7E8E8]"
    }
  ];

  return (
    <section className="section-padding bg-[#0B0B0F]">
      <div className="container-custom">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
          viewport={{ once: true }}
          className="text-center mb-20"
        >
          <h2 className="text-4xl md:text-5xl font-bold text-white mb-6">
            How Stratify <span className="gradient-text">Solves It</span>
          </h2>
          <p className="text-xl text-gray-300 max-w-3xl mx-auto">
            Advanced AI architecture designed specifically for financial document processing
          </p>
        </motion.div>

        <div className="grid lg:grid-cols-3 gap-8">
          {solutions.map((solution, index) => {
            const Icon = solution.icon;
            
            return (
              <motion.div
                key={index}
                initial={{ opacity: 0, y: 50 }}
                whileInView={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.8, delay: index * 0.2 }}
                viewport={{ once: true }}
                className="group"
              >
                <div className="relative h-full bg-[#0B0B0F] border border-gray-800 rounded-3xl p-8 hover:border-[#A7E8E8]/30 transition-all duration-300 group-hover:shadow-2xl group-hover:shadow-[#A7E8E8]/10 card-hover">
                  {/* Gradient Background */}
                  <div className={`absolute inset-0 bg-gradient-to-br ${solution.gradient} opacity-0 group-hover:opacity-5 rounded-3xl transition-opacity duration-300`} />
                  
                  {/* Icon */}
                  <motion.div
                    whileHover={{ scale: 1.1, rotate: 5 }}
                    className={`relative w-16 h-16 bg-gradient-to-br ${solution.gradient} rounded-2xl flex items-center justify-center mb-6 group-hover:shadow-lg group-hover:shadow-[#A7E8E8]/20 transition-all duration-300`}
                  >
                    <Icon className="h-8 w-8 text-black" />
                    <div className="absolute inset-0 bg-gradient-to-br from-white/20 to-transparent rounded-2xl" />
                  </motion.div>

                  {/* Content */}
                  <h3 className="text-2xl font-bold text-white mb-4 group-hover:text-[#A7E8E8] transition-colors duration-300">
                    {solution.title}
                  </h3>
                  <p className="text-gray-300 mb-6 leading-relaxed">
                    {solution.description}
                  </p>

                  {/* Features */}
                  <div className="space-y-3 mb-8">
                    {solution.features.map((feature, featureIndex) => (
                      <motion.div
                        key={featureIndex}
                        initial={{ opacity: 0, x: -20 }}
                        whileInView={{ opacity: 1, x: 0 }}
                        transition={{ duration: 0.3, delay: featureIndex * 0.1 }}
                        viewport={{ once: true }}
                        className="flex items-center space-x-3"
                      >
                        <CheckCircle className="h-4 w-4 text-[#A7E8E8] flex-shrink-0" />
                        <span className="text-sm text-gray-400">{feature}</span>
                      </motion.div>
                    ))}
                  </div>

                  {/* Learn More Link */}
                  <motion.div
                    whileHover={{ x: 5 }}
                    className="flex items-center text-[#A7E8E8] hover:text-white transition-colors duration-300 cursor-pointer"
                  >
                    <span className="text-sm font-semibold">Learn more</span>
                    <ArrowRight className="ml-2 h-4 w-4 group-hover:translate-x-1 transition-transform duration-300" />
                  </motion.div>

                  {/* Hover Glow Effect */}
                  <div className="absolute inset-0 rounded-3xl bg-gradient-to-br from-[#A7E8E8]/0 via-[#7C3AED]/0 to-[#A7E8E8]/0 group-hover:from-[#A7E8E8]/5 group-hover:via-[#7C3AED]/5 group-hover:to-[#A7E8E8]/5 transition-all duration-300 pointer-events-none" />
                </div>
              </motion.div>
            );
          })}
        </div>

        {/* Bottom CTA */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.5 }}
          viewport={{ once: true }}
          className="text-center mt-16"
        >
          <div className="inline-flex items-center space-x-4 bg-gradient-to-r from-[#A7E8E8]/10 to-[#7C3AED]/10 border border-[#A7E8E8]/20 rounded-2xl px-8 py-4">
            <div className="w-3 h-3 bg-[#A7E8E8] rounded-full animate-pulse" />
            <span className="text-gray-300">Ready to transform your data?</span>
            <motion.button
              whileHover={{ scale: 1.05 }}
              whileTap={{ scale: 0.95 }}
              className="btn-primary text-sm px-6 py-2"
            >
              Get Started
            </motion.button>
          </div>
        </motion.div>
      </div>
    </section>
  );
};

export default SolutionCards;
