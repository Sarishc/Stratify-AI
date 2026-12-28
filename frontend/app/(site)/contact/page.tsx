import type { Metadata } from "next";
import { PageTitle } from "@/components/site";
import { ContactForm } from "./form";

export const metadata: Metadata = { title: "Contact" };

export default function Contact() {
  return <><PageTitle title="Contact us">For larger volumes, security questions, or help with your account.</PageTitle><div className="mx-auto max-w-6xl px-5 py-10"><ContactForm /></div></>;
}
