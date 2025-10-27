"use client";

import { motion } from "framer-motion";
import { LucideIcon } from "lucide-react";

interface FeatureCardProps {
  icon: LucideIcon;
  title: string;
  description: string;
  delay?: number;
}

export default function FeatureCard({ icon: Icon, title, description, delay = 0 }: FeatureCardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 50 }}
      whileInView={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay }}
      viewport={{ once: true }}
      whileHover={{ y: -5 }}
      className="group"
    >
      <div className="glass-card rounded-xl p-8 h-full hover-lift">
        <div className="flex flex-col items-center text-center space-y-4">
          <motion.div
            whileHover={{ scale: 1.1, rotate: 5 }}
            transition={{ duration: 0.2 }}
            className="p-4 rounded-xl bg-gradient-to-r from-violet-600/20 to-purple-600/20 group-hover:from-violet-600/30 group-hover:to-purple-600/30 transition-all duration-300"
          >
            <Icon className="h-8 w-8 text-violet-400 group-hover:text-violet-300 transition-colors" />
          </motion.div>
          
          <h3 className="text-xl font-semibold text-white group-hover:text-violet-300 transition-colors">
            {title}
          </h3>
          
          <p className="text-gray-400 group-hover:text-gray-300 transition-colors leading-relaxed">
            {description}
          </p>
        </div>
      </div>
    </motion.div>
  );
}
