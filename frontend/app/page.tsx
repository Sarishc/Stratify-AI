"use client";

import Navbar from "@/components/Navbar";
import Hero from "@/components/Hero";
import FeaturesAccordion from "@/components/FeaturesAccordion";
import HowWeDoIt from "@/components/HowWeDoIt";
import SolutionCards from "@/components/SolutionCards";
import TeamCTA from "@/components/TeamCTA";
import Footer from "@/components/Footer";

export default function Home() {
  return (
    <div className="min-h-screen bg-[#0B0B0F]">
      <Navbar />
      
      <main>
        {/* Hero Section */}
        <Hero />
        
        {/* Features Section */}
        <FeaturesAccordion />
        
        {/* How We Do It Section */}
        <HowWeDoIt />
        
        {/* Solution Cards Section */}
        <SolutionCards />
        
        {/* Team CTA Section */}
        <TeamCTA />
      </main>
      
      <Footer />
    </div>
  );
}