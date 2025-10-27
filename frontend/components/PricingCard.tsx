"use client";

import { motion } from "framer-motion";
import { Check, Zap } from "lucide-react";
import Link from "next/link";

interface PricingCardProps {
  name: string;
  price: string;
  period: string;
  description: string;
  features: string[];
  cta: string;
  href: string;
  popular?: boolean;
  delay?: number;
}

export default function PricingCard({
  name,
  price,
  period,
  description,
  features,
  cta,
  href,
  popular = false,
  delay = 0,
}: PricingCardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 50 }}
      whileInView={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay }}
      viewport={{ once: true }}
      whileHover={{ y: -10 }}
      className="relative group"
    >
      <div className={`glass-card rounded-2xl p-8 h-full hover-lift ${
        popular ? "ring-2 ring-violet-500/50" : ""
      }`}>
        {popular && (
          <div className="absolute -top-4 left-1/2 transform -translate-x-1/2">
            <div className="bg-gradient-to-r from-violet-600 to-purple-600 text-white px-4 py-2 rounded-full text-sm font-medium flex items-center space-x-2">
              <Zap className="h-4 w-4" />
              <span>Most Popular</span>
            </div>
          </div>
        )}

        <div className="text-center space-y-6">
          <div>
            <h3 className="text-2xl font-bold text-white mb-2">{name}</h3>
            <div className="flex items-baseline justify-center space-x-2">
              <span className="text-4xl font-bold text-white">{price}</span>
              <span className="text-gray-400">{period}</span>
            </div>
            <p className="text-gray-400 mt-2">{description}</p>
          </div>

          <div className="space-y-4">
            {features.map((feature, index) => (
              <motion.div
                key={index}
                initial={{ opacity: 0, x: -20 }}
                whileInView={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.3, delay: delay + index * 0.1 }}
                viewport={{ once: true }}
                className="flex items-center space-x-3"
              >
                <div className="flex-shrink-0 w-5 h-5 bg-green-500/20 rounded-full flex items-center justify-center">
                  <Check className="h-3 w-3 text-green-400" />
                </div>
                <span className="text-gray-300 text-left">{feature}</span>
              </motion.div>
            ))}
          </div>

          <motion.div
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            className="pt-4"
          >
            <Link
              href={href}
              className={`block w-full text-center font-semibold px-6 py-3 rounded-lg transition-all duration-300 ${
                popular
                  ? "bg-gradient-to-r from-violet-600 to-purple-600 hover:from-violet-700 hover:to-purple-700 text-white"
                  : "bg-transparent border-2 border-violet-600 text-violet-400 hover:bg-violet-600 hover:text-white"
              }`}
            >
              {cta}
            </Link>
          </motion.div>
        </div>
      </div>
    </motion.div>
  );
}
