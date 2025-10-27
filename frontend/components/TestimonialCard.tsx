"use client";

import { motion } from "framer-motion";
import { Star, Quote } from "lucide-react";

interface TestimonialCardProps {
  name: string;
  role: string;
  company: string;
  content: string;
  rating: number;
  delay?: number;
}

export default function TestimonialCard({
  name,
  role,
  company,
  content,
  rating,
  delay = 0,
}: TestimonialCardProps) {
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
        <div className="space-y-6">
          {/* Quote Icon */}
          <div className="flex justify-center">
            <div className="p-3 rounded-full bg-violet-600/20 group-hover:bg-violet-600/30 transition-colors">
              <Quote className="h-6 w-6 text-violet-400" />
            </div>
          </div>

          {/* Rating */}
          <div className="flex justify-center space-x-1">
            {[...Array(5)].map((_, i) => (
              <Star
                key={i}
                className={`h-5 w-5 ${
                  i < rating
                    ? "text-yellow-400 fill-current"
                    : "text-gray-600"
                }`}
              />
            ))}
          </div>

          {/* Content */}
          <blockquote className="text-center text-gray-300 group-hover:text-white transition-colors leading-relaxed">
            "{content}"
          </blockquote>

          {/* Author */}
          <div className="text-center">
            <div className="font-semibold text-white group-hover:text-violet-300 transition-colors">
              {name}
            </div>
            <div className="text-sm text-gray-400">
              {role} at {company}
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
}
