import type { Metadata } from "next";
import { RegisterForm } from "./form";
export const metadata: Metadata = { title: "Create an account" };
export default function Page() { return <RegisterForm />; }
