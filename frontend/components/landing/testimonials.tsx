"use client";

import { motion } from "framer-motion";
import { Card, CardContent } from "@/components/ui/card";
import { Star } from "lucide-react";

const testimonials = [
  {
    name: "Sarah Johnson",
    role: "CFO",
    company: "TechCorp",
    content: "Stratify AI has revolutionized how we process financial documents. What used to take hours now takes minutes, and the accuracy is incredible.",
    rating: 5,
  },
  {
    name: "Michael Chen",
    role: "Data Analyst",
    company: "FinanceFlow",
    content: "The natural language query feature is a game-changer. I can ask complex questions about our financial data and get instant, accurate answers.",
    rating: 5,
  },
  {
    name: "Emily Rodriguez",
    role: "Operations Manager",
    company: "GrowthCo",
    content: "The AI chat assistant has been incredibly helpful. It's like having a financial expert available 24/7 to answer questions about our data.",
    rating: 5,
  },
  {
    name: "David Kim",
    role: "CTO",
    company: "InnovateLabs",
    content: "The ETL integrations work seamlessly with our existing infrastructure. We were up and running in just a few hours.",
    rating: 5,
  },
  {
    name: "Lisa Wang",
    role: "VP Finance",
    company: "ScaleUp",
    content: "The security features give us peace of mind when handling sensitive financial data. The audit trails are comprehensive and easy to follow.",
    rating: 5,
  },
  {
    name: "James Wilson",
    role: "Head of Analytics",
    company: "DataDriven",
    content: "The analytics dashboard provides insights we never had before. It's helped us identify trends and make better business decisions.",
    rating: 5,
  },
];

export default function Testimonials() {
  return (
    <section className="py-20 bg-gray-50 dark:bg-gray-900">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center mb-16">
          <motion.h2
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="text-3xl md:text-4xl font-bold text-gray-900 dark:text-white mb-4"
          >
            What Our Customers Say
          </motion.h2>
          <motion.p
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.1 }}
            className="text-xl text-gray-600 dark:text-gray-400 max-w-3xl mx-auto"
          >
            Join thousands of companies that trust Stratify AI to transform their financial data processing.
          </motion.p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
          {testimonials.map((testimonial, index) => (
            <motion.div
              key={testimonial.name}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: index * 0.1 }}
            >
              <Card className="h-full">
                <CardContent className="p-6">
                  <div className="flex items-center mb-4">
                    {[...Array(testimonial.rating)].map((_, i) => (
                      <Star key={i} className="h-5 w-5 text-yellow-400 fill-current" />
                    ))}
                  </div>
                  <p className="text-gray-700 dark:text-gray-300 mb-4 italic">
                    "{testimonial.content}"
                  </p>
                  <div>
                    <p className="font-semibold text-gray-900 dark:text-white">
                      {testimonial.name}
                    </p>
                    <p className="text-sm text-gray-600 dark:text-gray-400">
                      {testimonial.role} at {testimonial.company}
                    </p>
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}
