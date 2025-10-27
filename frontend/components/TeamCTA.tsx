"use client";

import { motion } from "framer-motion";
import { ArrowRight, Users, Award, Building2 } from "lucide-react";
import Link from "next/link";

const TeamCTA = () => {
  const companies = [
    "Google", "Microsoft", "Amazon", "Meta", "OpenAI", "Anthropic"
  ];

  const institutions = [
    "Stanford", "MIT", "Berkeley", "CMU", "Oxford", "Cambridge"
  ];

  return (
    <section className="section-padding bg-[#A7E8E8]">
      <div className="container-custom">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
          viewport={{ once: true }}
          className="text-center"
        >
          {/* Main Content */}
          <div className="max-w-4xl mx-auto">
            <motion.div
              initial={{ opacity: 0, scale: 0.9 }}
              whileInView={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.8, delay: 0.2 }}
              viewport={{ once: true }}
              className="mb-12"
            >
              <h2 className="text-4xl md:text-5xl font-bold text-black mb-6">
                Built by a team from top companies and world-class institutions
              </h2>
              <p className="text-xl text-gray-700 leading-relaxed">
                Our team combines decades of experience from leading tech companies and academic institutions, 
                bringing together expertise in AI, machine learning, and financial technology.
              </p>
            </motion.div>

            {/* Company Logos */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.4 }}
              viewport={{ once: true }}
              className="mb-12"
            >
              <div className="flex flex-wrap justify-center items-center gap-8 mb-8">
                <div className="flex items-center space-x-2 text-gray-600">
                  <Building2 className="h-5 w-5" />
                  <span className="text-sm font-semibold">From companies like:</span>
                </div>
                <div className="flex flex-wrap justify-center gap-6">
                  {companies.map((company, index) => (
                    <motion.div
                      key={company}
                      initial={{ opacity: 0, y: 10 }}
                      whileInView={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.3, delay: index * 0.1 }}
                      viewport={{ once: true }}
                      className="px-4 py-2 bg-black/10 rounded-lg text-sm font-semibold text-black hover:bg-black/20 transition-colors duration-300"
                    >
                      {company}
                    </motion.div>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap justify-center items-center gap-8">
                <div className="flex items-center space-x-2 text-gray-600">
                  <Award className="h-5 w-5" />
                  <span className="text-sm font-semibold">And institutions like:</span>
                </div>
                <div className="flex flex-wrap justify-center gap-6">
                  {institutions.map((institution, index) => (
                    <motion.div
                      key={institution}
                      initial={{ opacity: 0, y: 10 }}
                      whileInView={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.3, delay: index * 0.1 }}
                      viewport={{ once: true }}
                      className="px-4 py-2 bg-black/10 rounded-lg text-sm font-semibold text-black hover:bg-black/20 transition-colors duration-300"
                    >
                      {institution}
                    </motion.div>
                  ))}
                </div>
              </div>
            </motion.div>

            {/* Team Stats */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.6 }}
              viewport={{ once: true }}
              className="grid grid-cols-1 md:grid-cols-3 gap-8 mb-12"
            >
              <div className="text-center">
                <div className="text-3xl font-bold text-black mb-2">50+</div>
                <div className="text-sm text-gray-700">Years Combined Experience</div>
              </div>
              <div className="text-center">
                <div className="text-3xl font-bold text-black mb-2">15+</div>
                <div className="text-sm text-gray-700">Research Papers Published</div>
              </div>
              <div className="text-center">
                <div className="text-3xl font-bold text-black mb-2">10+</div>
                <div className="text-sm text-gray-700">Patents Filed</div>
              </div>
            </motion.div>

            {/* CTA Button */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.8 }}
              viewport={{ once: true }}
            >
              <Link href="/contact" className="inline-flex items-center justify-center px-8 py-4 text-lg font-semibold text-[#A7E8E8] bg-black rounded-full shadow-lg hover:shadow-xl transition-all duration-300 hover:scale-105 group">
                <Users className="mr-2 h-5 w-5" />
                Book a Demo
                <ArrowRight className="ml-2 h-5 w-5 group-hover:translate-x-1 transition-transform duration-300" />
              </Link>
            </motion.div>
          </div>

          {/* Background Pattern */}
          <div className="absolute inset-0 overflow-hidden pointer-events-none">
            <motion.div
              animate={{ 
                rotate: [0, 360],
                scale: [1, 1.1, 1]
              }}
              transition={{ 
                duration: 20, 
                repeat: Infinity, 
                ease: "linear" 
              }}
              className="absolute -top-20 -right-20 w-40 h-40 bg-black/5 rounded-full"
            />
            <motion.div
              animate={{ 
                rotate: [360, 0],
                scale: [1, 0.9, 1]
              }}
              transition={{ 
                duration: 15, 
                repeat: Infinity, 
                ease: "linear" 
              }}
              className="absolute -bottom-20 -left-20 w-32 h-32 bg-black/5 rounded-full"
            />
          </div>
        </motion.div>
      </div>
    </section>
  );
};

export default TeamCTA;
