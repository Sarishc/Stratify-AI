"use client";

import PricingCard from "@/components/PricingCard";
import ScrollReveal from "@/components/ScrollReveal";
import { Check, Zap, ArrowRight, Play, Star } from "lucide-react";
import Link from "next/link";

const plans = [
  {
    name: "Starter",
    price: "$99",
    period: "/month",
    description: "Perfect for small teams getting started",
    features: [
      "Up to 1,000 documents/month",
      "Basic AI extraction",
      "Email support",
      "Standard templates",
      "Basic analytics",
      "API access",
      "Data export (CSV, JSON)",
    ],
    cta: "Start Free Trial",
    href: "/auth/signup?plan=starter",
    popular: false,
  },
  {
    name: "Professional",
    price: "$299",
    period: "/month",
    description: "Ideal for growing businesses",
    features: [
      "Up to 10,000 documents/month",
      "Advanced AI extraction",
      "Priority support",
      "Custom templates",
      "Advanced analytics",
      "Full API access",
      "ETL integrations",
      "Team collaboration",
      "Custom branding",
    ],
    cta: "Start Free Trial",
    href: "/auth/signup?plan=professional",
    popular: true,
  },
  {
    name: "Enterprise",
    price: "Custom",
    period: "",
    description: "For large organizations with complex needs",
    features: [
      "Unlimited documents",
      "Premium AI models",
      "24/7 dedicated support",
      "Custom integrations",
      "Advanced security",
      "SLA guarantees",
      "On-premise deployment",
      "White-label solution",
      "Custom training",
    ],
    cta: "Contact Sales",
    href: "/contact",
    popular: false,
  },
];

const faqs = [
  {
    question: "What's included in the free trial?",
    answer: "The free trial includes full access to all Professional plan features for 14 days. No credit card required to get started."
  },
  {
    question: "Can I change plans anytime?",
    answer: "Yes, you can upgrade or downgrade your plan at any time. Changes take effect immediately, and we'll prorate any billing differences."
  },
  {
    question: "What happens if I exceed my document limit?",
    answer: "We'll notify you when you're approaching your limit. You can upgrade your plan or purchase additional document credits as needed."
  },
  {
    question: "Do you offer custom pricing for large organizations?",
    answer: "Yes, we offer custom pricing for enterprise customers with specific requirements. Contact our sales team to discuss your needs."
  },
  {
    question: "What payment methods do you accept?",
    answer: "We accept all major credit cards, ACH transfers, and can arrange invoicing for enterprise customers."
  },
  {
    question: "Is there a setup fee?",
    answer: "No setup fees for any plan. You only pay the monthly subscription fee based on your chosen plan."
  }
];

const testimonials = [
  {
    name: "Sarah Johnson",
    role: "CFO",
    company: "TechCorp",
    content: "The Professional plan has been perfect for our team. The advanced analytics and ETL integrations saved us hours every week.",
    rating: 5,
  },
  {
    name: "Michael Chen",
    role: "Data Analyst",
    company: "FinanceFlow",
    content: "We started with the Starter plan and upgraded to Professional as we grew. The transition was seamless and the ROI was immediate.",
    rating: 5,
  },
  {
    name: "Emily Rodriguez",
    role: "Operations Manager",
    company: "GrowthCo",
    content: "The Enterprise plan gave us everything we needed for compliance and security. The dedicated support team is fantastic.",
    rating: 5,
  },
];

export default function PricingPage() {
  return (
    <div className="min-h-screen pt-16">
      {/* Hero Section */}
      <section className="section-padding">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center max-w-4xl mx-auto">
              <h1 className="text-5xl md:text-6xl font-bold mb-6">
                Simple, Transparent <span className="gradient-text">Pricing</span>
              </h1>
              <p className="text-xl text-gray-400 mb-8 leading-relaxed">
                Choose the plan that fits your needs. All plans include a 14-day free trial with no credit card required.
              </p>
              <div className="flex items-center justify-center space-x-4 text-sm text-gray-500">
                <div className="flex items-center space-x-2">
                  <Check className="h-4 w-4 text-green-400" />
                  <span>14-day free trial</span>
                </div>
                <div className="flex items-center space-x-2">
                  <Check className="h-4 w-4 text-green-400" />
                  <span>No setup fees</span>
                </div>
                <div className="flex items-center space-x-2">
                  <Check className="h-4 w-4 text-green-400" />
                  <span>Cancel anytime</span>
                </div>
              </div>
            </div>
          </ScrollReveal>
        </div>
      </section>

      {/* Pricing Cards */}
      <section className="section-padding bg-gray-900/50">
        <div className="container-custom">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8 max-w-6xl mx-auto">
            {plans.map((plan, index) => (
              <PricingCard
                key={plan.name}
                name={plan.name}
                price={plan.price}
                period={plan.period}
                description={plan.description}
                features={plan.features}
                cta={plan.cta}
                href={plan.href}
                popular={plan.popular}
                delay={index * 0.2}
              />
            ))}
          </div>
        </div>
      </section>

      {/* Feature Comparison */}
      <section className="section-padding">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center mb-16">
              <h2 className="text-4xl md:text-5xl font-bold mb-6">
                Feature <span className="gradient-text">Comparison</span>
              </h2>
              <p className="text-xl text-gray-400 max-w-3xl mx-auto">
                Compare features across all plans to find the perfect fit for your needs.
              </p>
            </div>
          </ScrollReveal>

          <div className="overflow-x-auto">
            <table className="w-full max-w-4xl mx-auto">
              <thead>
                <tr className="border-b border-gray-700">
                  <th className="text-left py-4 px-6 text-gray-400 font-medium">Features</th>
                  <th className="text-center py-4 px-6 text-gray-400 font-medium">Starter</th>
                  <th className="text-center py-4 px-6 text-gray-400 font-medium">Professional</th>
                  <th className="text-center py-4 px-6 text-gray-400 font-medium">Enterprise</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {[
                  { feature: "Documents per month", starter: "1,000", professional: "10,000", enterprise: "Unlimited" },
                  { feature: "AI extraction accuracy", starter: "Basic", professional: "Advanced", enterprise: "Premium" },
                  { feature: "Support", starter: "Email", professional: "Priority", enterprise: "24/7 Dedicated" },
                  { feature: "API access", starter: "Basic", professional: "Full", enterprise: "Full + Custom" },
                  { feature: "ETL integrations", starter: "❌", professional: "✅", enterprise: "✅ + Custom" },
                  { feature: "Team collaboration", starter: "❌", professional: "✅", enterprise: "✅ + Advanced" },
                  { feature: "Custom templates", starter: "❌", professional: "✅", enterprise: "✅ + Unlimited" },
                  { feature: "Advanced analytics", starter: "❌", professional: "✅", enterprise: "✅ + Custom" },
                  { feature: "On-premise deployment", starter: "❌", professional: "❌", enterprise: "✅" },
                  { feature: "SLA guarantees", starter: "❌", professional: "❌", enterprise: "✅" },
                ].map((row, index) => (
                  <tr key={index} className="hover:bg-gray-800/50 transition-colors">
                    <td className="py-4 px-6 text-white font-medium">{row.feature}</td>
                    <td className="py-4 px-6 text-center text-gray-300">{row.starter}</td>
                    <td className="py-4 px-6 text-center text-gray-300">{row.professional}</td>
                    <td className="py-4 px-6 text-center text-gray-300">{row.enterprise}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Testimonials */}
      <section className="section-padding bg-gray-900/50">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center mb-16">
              <h2 className="text-4xl md:text-5xl font-bold mb-6">
                What Our <span className="gradient-text">Customers Say</span>
              </h2>
              <p className="text-xl text-gray-400 max-w-3xl mx-auto">
                See how companies of all sizes are using Stratify AI to transform their financial data processing.
              </p>
            </div>
          </ScrollReveal>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {testimonials.map((testimonial, index) => (
              <ScrollReveal key={testimonial.name} delay={0.2 + index * 0.1}>
                <div className="glass-card rounded-xl p-6 hover-lift">
                  <div className="flex items-center mb-4">
                    {[...Array(5)].map((_, i) => (
                      <Star key={i} className="h-5 w-5 text-yellow-400 fill-current" />
                    ))}
                  </div>
                  <blockquote className="text-gray-300 mb-4 italic">
                    "{testimonial.content}"
                  </blockquote>
                  <div>
                    <div className="font-semibold text-white">{testimonial.name}</div>
                    <div className="text-sm text-gray-400">{testimonial.role} at {testimonial.company}</div>
                  </div>
                </div>
              </ScrollReveal>
            ))}
          </div>
        </div>
      </section>

      {/* FAQ Section */}
      <section className="section-padding">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center mb-16">
              <h2 className="text-4xl md:text-5xl font-bold mb-6">
                Frequently Asked <span className="gradient-text">Questions</span>
              </h2>
              <p className="text-xl text-gray-400 max-w-3xl mx-auto">
                Everything you need to know about our pricing and plans.
              </p>
            </div>
          </ScrollReveal>

          <div className="max-w-3xl mx-auto space-y-6">
            {faqs.map((faq, index) => (
              <ScrollReveal key={index} delay={0.2 + index * 0.1}>
                <div className="glass-card rounded-xl p-6 hover-lift">
                  <h3 className="text-lg font-semibold text-white mb-3">
                    {faq.question}
                  </h3>
                  <p className="text-gray-400 leading-relaxed">
                    {faq.answer}
                  </p>
                </div>
              </ScrollReveal>
            ))}
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="section-padding bg-gradient-to-r from-violet-600/20 via-purple-600/20 to-indigo-600/20">
        <div className="container-custom">
          <ScrollReveal delay={0.2}>
            <div className="text-center max-w-4xl mx-auto">
              <h2 className="text-4xl md:text-5xl font-bold mb-6">
                Ready to Get <span className="gradient-text">Started?</span>
              </h2>
              <p className="text-xl text-gray-400 mb-8">
                Join thousands of companies already using Stratify AI to transform their financial document processing.
              </p>
              <div className="flex flex-col sm:flex-row gap-4 justify-center">
                <Link href="/auth/signup" className="btn-primary group">
                  Start Free Trial
                  <ArrowRight className="ml-2 h-5 w-5 group-hover:translate-x-1 transition-transform" />
                </Link>
                <button className="btn-secondary group">
                  <Play className="mr-2 h-5 w-5 group-hover:scale-110 transition-transform" />
                  Schedule Demo
                </button>
              </div>
              <p className="text-gray-500 text-sm mt-4">
                No credit card required • 14-day free trial • Cancel anytime
              </p>
            </div>
          </ScrollReveal>
        </div>
      </section>
    </div>
  );
}
